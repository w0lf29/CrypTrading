"""Tableau de bord local. Les seules commandes pilotent des simulations ai-run."""

import asyncio
from ipaddress import ip_address, ip_network
import fcntl
import json
import os
import secrets
import re
import unicodedata
import shutil
import signal
import tempfile
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from threading import RLock, Thread
from typing import Literal
from urllib.parse import urlsplit

import pyarrow.parquet as pq
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import auth, backups, freqtrade, notifications, insights, sources as registry, bridge, feeds, multi, monitor, news, openai_provider, openrouter_provider
from . import universe as baskets
from .monitor import read_db
from .engine import PAIRS, PROFILES, Settings, encode
from .experiment import VARIANTS, experiment
from .ml import Options
from .report_language import english_report
from .strategy import STRATEGIES
from .tailnet import Tailnet

VERSION = "0.10.0"
STATIC = Path(__file__).with_name("static")
Strategy = Literal["cassure", "croisement"]
PROXY_CLIENT_NETWORKS = tuple(map(ip_network, (
    "192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8", "100.64.0.0/10", "fc00::/7",
)))


def private_proxy_client(headers):
    # NPM remplace X-Real-IP par l'adresse du client. Ne le lire que pour ce pair.
    values = headers.getlist("x-real-ip")
    if len(values) != 1:
        return False
    try:
        address = ip_address(values[0])
    except ValueError:
        return False
    return any(address in network for network in PROXY_CLIENT_NETWORKS)


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    profile: Literal["prudent", "modere", "dynamique"]
    capital: float = Field(gt=0, le=1e9)
    max_eur: float = Field(gt=0, le=1e9)
    stop_pct: float = Field(gt=0, lt=100)
    trade_pct: float = Field(gt=0, le=100)
    total_risk_pct: float = Field(gt=0, le=100)
    asset_pct: float = Field(gt=0, le=100)
    exposure_pct: float = Field(gt=0, le=100)
    daily_pct: float = Field(gt=0, le=100)
    drawdown_pct: float = Field(gt=0, le=100)


class Addresses(BaseModel):
    lan: str = Field(max_length=253)
    tail: str = Field(max_length=253)


class Preference(Addresses):
    enabled: bool
    model: str = Field(min_length=1, max_length=512)


class SessionName(BaseModel):
    name: str = Field(min_length=1, max_length=64)

    @field_validator("name")
    @classmethod
    def clean(cls, value):
        name = " ".join(unicodedata.normalize("NFC", value).split())
        if not name or not name.isprintable() or "/" in name or chr(92) in name:
            raise ValueError("Nom de session invalide.")
        return name


class RenameSession(SessionName):
    key: str


class Duration(BaseModel):
    key: str
    hours: int | None = Field(gt=0, le=87600, strict=True)
    previous_end: int | None


class NewSession(SessionName):
    hours: int | None = Field(default=None, gt=0, le=87600, strict=True)
    mode: Literal["duo", "multi"] = "duo"
    currency: Literal["EUR","USD"] = "EUR"
    symbols: list[str] | None = Field(default=None,min_length=1,max_length=24)
    strategy: Strategy
    risk: Limits
    provider: Literal["ollama", "openai", "openrouter"] | None = None


class SourceEdit(BaseModel):
    channel: Literal["rss","telegram","x"]
    action: Literal["add","update","delete"]
    url: str = Field(min_length=1,max_length=512)
    name: str = Field(default="",max_length=60)
    enabled: bool = False
    weight: Literal[1,2,3] = 1


class Command(BaseModel):
    key: str
    action: Literal["start", "stop", "pause", "resume", "archive", "restore"]


def portfolio(path, name):
    with read_db(path) as db:
        cfg, raw = db.execute("SELECT settings,state FROM portfolio").fetchone()
        decisions = [dict(row) for row in db.execute(
            "SELECT * FROM decisions ORDER BY hour DESC LIMIT 168")]
        for d in decisions:
            d["detail"] = json.loads(d["detail"])
        curve = [tuple(row) for row in db.execute(
            "SELECT ts,equity FROM decisions ORDER BY hour DESC LIMIT 2160")][::-1]
        history = [dict(row) for row in db.execute("SELECT * FROM journal ORDER BY id DESC LIMIT 200")]
        trades = db.execute("SELECT COUNT(*) FROM journal WHERE action='vente'").fetchone()[0]
    return dict(name=name, settings=json.loads(cfg), **json.loads(raw), decisions=decisions,
                curve=curve, history=history, trades=trades)


def active(folder):
    lock = folder / "suivi.lock"
    if not lock.exists():
        return False
    with lock.open("r") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


@lru_cache(maxsize=48)
def candles(path, modified):
    table = pq.read_table(path, columns=["timestamp", "open", "high", "low", "close", "volume"])
    return [[row["timestamp"] + 3600, *[float(row[k]) for k in ("open", "high", "low", "close", "volume")]]
            for row in table.slice(max(0, len(table)-721)).to_pylist()]


class Control:
    def __init__(self, data, config, ai_config):
        self.data = data
        self.admin = auth.Admin(data)
        self.root = data / "ai"
        self.config = config
        self.ai_config = ai_config
        self.options = Options.load(ai_config)
        self.providers = {}
        for provider in ("ollama", "openai", "openrouter"):
            try:
                self.providers[provider] = Options.load(ai_config, provider)
            except ValueError:
                continue
        self.token = secrets.token_urlsafe(32)
        self.guard = RLock()
        self.processes = {}
        self.jobs = {}
        self.failed_resume = set()

    def sessions(self):
        found = {}
        for folder in self.root.glob("*/*"):
            if (folder.name in STRATEGIES and folder.is_dir() and not folder.is_symlink()
                    and not folder.parent.is_symlink()
                    and all(c.isalnum() or c in "_-" for c in folder.parent.name)
                    and all((folder / f"{n}.sqlite3").is_file() for n in VARIANTS)):
                found[f"{folder.parent.name}/{folder.name}"] = folder
        return found

    @staticmethod
    def display_name(folder):
        path = folder / "nom.txt"
        if path.is_file() and not path.is_symlink():
            return path.read_text(encoding="utf-8").strip()
        if (folder / "campagne.json").exists():
            plan = monitor.manifest(folder)
            days = (plan["end"]-plan["start"])/monitor.DAY
            if days.is_integer():
                return f"Campagne {int(days)} " + ("jours" if days > 1 else "jour")
            if plan.get("duration_updated"):
                return f"Campagne {int(days*24)} h"
            return "Campagne 30 jours"
        name = folder.parent.name
        return name.removeprefix("multi_") if (folder / "selection.json").exists() else name

    @staticmethod
    def mode(folder):
        selection=folder/"selection.json"
        return json.loads(selection.read_text()).get("mode","multi") if selection.is_file() else "duo"

    def unique_name(self, name, many, strategy, exclude=None):
        for other in self.sessions().values():
            if (other != exclude and other.name == strategy and (self.mode(other)=="multi") == many
                    and self.display_name(other).casefold() == name.casefold()):
                raise HTTPException(409, "Ce nom existe déjà pour ce mode et cette stratégie.")

    def rename(self, req):
        folder = self.selected(req.key)
        self.unique_name(req.name, self.mode(folder)=="multi", folder.name, folder)
        monitor.write(folder / "nom.txt", req.name)
        self.record(folder, "rename")
        return {"name": req.name}

    def selected(self, key):
        folder = self.sessions().get(key)
        if folder is None:
            raise HTTPException(404, "Session inconnue.")
        return folder

    def running(self, key):
        process = self.processes.get(key)
        return key if process and process.poll() is None else None

    def headlines(self, options, universe=None):
        path = self.root / "news.sqlite3"
        if not path.exists():
            return dict(items=[], checked=None, healthy=False, alerts={})
        with read_db(path) as db:
            sources = []
            enabled = registry.active(db,options)
            if options.symbols:
                items = [dict(row) for row in db.execute("""
                    SELECT h.*,a.impact,a.hours FROM headlines h JOIN assessments a USING(id)
                    WHERE h.model=? AND h.classified IS NOT NULL ORDER BY published DESC LIMIT 80""",
                    (options.cache_key,))]
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='classifiers'").fetchone():
                    for item in items:
                        source = db.execute("SELECT provider FROM classifiers WHERE id=?", (item["id"],)).fetchone()
                        item["classifier"] = source[0] if source else "OpenRouter"
                sources = [dict(row, name=enabled[row["source"]]["name"],
                                kind=enabled[row["source"]]["kind"]) for row in db.execute(
                    "SELECT * FROM source_checks WHERE model=? ORDER BY source", (options.cache_key,))
                    if row["source"] in enabled]
            else:
                items = [dict(row) for row in db.execute(
                    "SELECT * FROM headlines WHERE classified IS NOT NULL ORDER BY published DESC LIMIT 80")]
            for item in items:
                item["assets"] = json.loads(item["assets"])
                if options.symbols:
                    entry = enabled.get(item["source"],{})
                    item["publisher"] = entry.get("name",urlsplit(item["source"]).hostname)
                    item["kind"] = entry.get("kind","Archive")
                if universe and not options.symbols and item["model"] == options.cache_key:
                    from .universe import enrich
                    item["assets"], item["tone"] = enrich(item["title"], item["assets"], item["tone"], universe)
                item["current"] = item["source"] in enabled and item["model"] == options.cache_key
            now = int(time.time())
            checked, status = news.filter_state(db, options, now)
            pending = sum(source in enabled for (source,) in db.execute(
                """SELECT source FROM headlines WHERE model=? AND classified IS NULL
                   AND published>? AND published<=?""", (options.cache_key, now-options.window, now)))
            alerts = news.snapshot(db, options, now, universe=universe)
            quota = None
            retry_at = None
            paid_calls = None
            if options.provider == "openrouter" and openrouter_provider.settings().get("paid"):
                paid_calls = openrouter_provider.usage(db,now,True)
                if status in ("quota","waiting"):
                    status="pending"
                    retry_at=checked+options.poll
            elif options.provider == "openrouter":
                quota = dict(used=openrouter_provider.usage(db, now),
                             limit=openrouter_provider.DAILY_LIMIT)
                if status in ("waiting", "quota"):
                    slot = openrouter_provider.next_slot(now, quota["used"])
                    polls = max(1, (slot - checked + options.poll - 1) // options.poll)
                    retry_at = checked + polls * options.poll
                    if options.symbols and (bridge.status(self.root) or {}).get("preferred"):
                        retry_at = checked + options.poll
        return dict(items=items, sources=sources, symbols=options.symbols, quota=quota, paid_calls=paid_calls,
                    checked=checked, status=status, pending=pending,
                    retry_at=retry_at, healthy=alerts is not None, alerts=alerts or {})

    def state(self, key):
        folders = self.sessions()
        archived = sorted(k for k,f in folders.items() if (f/"archive").exists())
        sessions = sorted(folders.keys() - set(archived), key=lambda k: (not active(folders[k]),
                          -(folders[k] / "référence.sqlite3").stat().st_mtime))
        if not key or key in archived:
            key = sessions[0] if sessions else ""
            if key == "multidevises/croisement" and "phase5/croisement" in sessions:
                key = "phase5/croisement"
        folder = self.selected(key) if key else None
        portfolios = [portfolio(folder / f"{name}.sqlite3", name) for name in VARIANTS] if folder else []
        config = portfolios[0]["settings"] if portfolios else json.loads(encode(asdict(Settings.load(self.config))))
        now = int(time.time())
        campaign = monitor.status(folder, now)
        modes = {k:self.mode(v) for k,v in folders.items()}
        baskets_by_key = {k: list(multi.universe(v) if (v/"selection.json").exists() else PAIRS) for k,v in folders.items()}
        mode = modes.get(key, "duo")
        universe = multi.universe(folder) if folder and (folder/"selection.json").exists() else None
        options = Options.load(folder / "ai.toml") if folder and (folder / "ai.toml").is_file() else self.options
        options = feeds.effective(options, folder or self.root)
        running = self.running(key)
        quotes = {}
        if folder and (folder / "quotes.json").exists():
            quotes = json.loads((folder / "quotes.json").read_text())
        error = "Reprise impossible. Vérifie les réglages et relance le suivi." if key in self.failed_resume else None
        if key in self.processes and self.processes[key].poll() not in (0, None):
            error = "Le suivi s’est arrêté. Consulter le fichier suivi.log de la session."
        timing = None
        if folder:
            if campaign:
                timing = dict(start=campaign["start"], end=campaign["end"],
                              seconds=campaign["end"]-campaign["start"], expired=campaign["finished"])
            else:
                timing = monitor.manual_schedule(folder)
                end = monitor.manual_end(folder)
                timing.update(end=end,expired=end is not None and now>=end)
        return dict(version=VERSION, freqtrade=freqtrade.status(), archived=archived, timing=timing, key=key, sessions=sessions, mode=mode, modes=modes,
                    names={k:self.display_name(v) for k,v in folders.items()},
                    baskets=baskets_by_key,currency=next(iter(universe or PAIRS)).split("/")[1],
                    multi_available=modes.get("multidevises/croisement") == "multi",
                    relay=bridge.status(self.root) if options.symbols else None, token=self.token, settings=config, profiles=PROFILES,
                    portfolios=portfolios, news=self.headlines(options, universe), pairs=list(universe or PAIRS), margin=options.margin,
                    model=options.model, provider=options.provider, default_provider=self.options.provider,
                    providers={k: v.model for k,v in self.providers.items()},
                    router=openrouter_provider.public_settings(options.model) if options.provider=="openrouter" else None,
                    openrouter_configured=bool(openrouter_provider.api_key()),
                    openai_configured=bool(openai_provider.api_key()), quotes=quotes, error=error, campaign=campaign,
                    active=bool(folder and (active(folder) or key == running)), managed=running,
                    paused=bool(folder and (folder / "pause").exists()), now=now)

    def schedule(self,req):
        symbols=req.symbols or (["BTC","ETH"] if req.mode=="duo" else [])
        if (not symbols or len(set(symbols))!=len(symbols)
                or any(not re.fullmatch("[A-Z0-9]{1,24}",x) for x in symbols)
                or (req.mode=="duo" and symbols!=["BTC","ETH"])):
            raise HTTPException(422,"Choisis des cryptos distinctes et compatibles avec le mode.")
        self.unique_name(req.name,req.mode=="multi",req.strategy)
        if any("progress" in j for j in self.jobs.values()):
            raise HTTPException(409,"Une préparation est déjà en cours.")
        identifier=secrets.token_hex(16)
        if len(self.jobs)>=20:
            self.jobs.pop(next(iter(self.jobs)))
        def progress(message):
            self.jobs[identifier]={"progress":message}
        def prepare():
            try:
                self.root.mkdir(exist_ok=True,parents=True)
                with tempfile.TemporaryDirectory(dir=self.root,prefix=".markets-") as tmp:
                    baskets.prepare_selection(Path(tmp),req.currency,symbols,req.mode,progress)
                    with self.guard:
                        result=self.create(req,Path(tmp))
            except HTTPException as exc:
                result={"error":exc.detail}
            except ValueError as exc:
                result={"error":str(exc)}
            except Exception:
                result={"error":"Préparation impossible. Vérifie les marchés Kraken et les données disponibles."}
            self.jobs[identifier]=result
        progress("Vérification des marchés Kraken")
        Thread(target=prepare,daemon=True).start()
        return {"job":identifier}

    def create(self, req, prepared=None):
        many = req.mode == "multi"
        self.unique_name(req.name, many, req.strategy)
        name = ("multi_" if many else "") + req.name
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",name) or (self.root / name / req.strategy).exists():
            name = "session_" + secrets.token_hex(10)
        folder = self.root / name / req.strategy
        seed = self.root / ("multidevises" if many else "phase5") / "croisement"
        if not prepared and many and not (seed / "selection.json").is_file():
            raise HTTPException(409, "Sélection multicrypto absente du serveur.")
        if folder.parent.is_symlink() or folder.exists():
            raise HTTPException(409, "Cette session existe déjà. Choisir un autre nom.")
        if not prepared and not ((seed if many else self.root) / "model.json").exists():
            raise HTTPException(409, "Entraîner le modèle avec ai-train avant de créer une session.")
        options = self.providers.get(req.provider or self.options.provider)
        if not options:
            raise HTTPException(422, "Fournisseur non configuré dans ai.toml.")
        if options.provider == "openrouter" and not openrouter_provider.api_key():
            raise HTTPException(409, "Clé OpenRouter absente sur le serveur.")
        if options.provider == "openai" and not openai_provider.api_key():
            raise HTTPException(409, "Configurer la clé OpenAI sur le serveur avant de créer cette session.")
        cfg = asdict(Settings.load(self.config)) | req.risk.model_dump()
        section = ("max_eur", "asset_pct", "trade_pct", "total_risk_pct",
                   "exposure_pct", "daily_pct", "drawdown_pct")
        text = [f"{k} = {json.dumps(v) if k == 'profile' else v}" for k, v in cfg.items() if k not in section]
        text += ["", "[limits]", *(f"{k} = {cfg[k]}" for k in section)]
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.root, prefix=".creation-") as tmp:
            stage = Path(tmp) / req.strategy
            stage.mkdir()
            (stage / "nom.txt").write_text(req.name, encoding="utf-8")
            monitor.write(stage / "duree.json", encode(dict(start=None, seconds=req.hours*3600 if req.hours else None)))
            path = stage / "risque.toml"
            path.write_text("\n".join(text) + "\n")
            settings = Settings.load(path)
            codes = None
            if prepared:
                codes = multi.universe(prepared)
                for file in ("model.json","selection.json","validation.json"):
                    shutil.copyfile(prepared/file,stage/file)
                (stage/"history").mkdir()
                for code in codes.values():
                    filename=code+"_60.parquet"
                    shutil.copyfile(prepared/filename,stage/"history"/filename)
            elif many:
                codes = multi.universe(seed)
                for file in ("model.json", "selection.json"):
                    shutil.copyfile(seed / file, stage / file)
                (stage / "history").mkdir()
                for code in codes.values():
                    file = f"history/{code}_60.parquet"
                    shutil.copyfile(seed / file, stage / file)
            if options.provider == "openrouter" and (seed / feeds.MARKER).exists():
                shutil.copyfile(seed / feeds.MARKER, stage / feeds.MARKER)
            elif options.provider == "openrouter" and (self.root / feeds.MARKER).exists():
                shutil.copyfile(self.root / feeds.MARKER, stage / feeds.MARKER)
            with experiment(settings, options, req.strategy, root=self.root,
                            session=stage.parent.name, universe=codes):
                pass
            stage.rename(folder)
        self.record(folder, "create")
        return {"key": f"{name}/{req.strategy}"}

    @staticmethod
    def record(folder, action, **details):
        with (folder / "commandes.jsonl").open("a") as log:
            log.write(encode(dict(ts=int(time.time()), action=action, **details)) + "\n")

    def duration(self, req):
        folder = self.selected(req.key)
        now = int(time.time())
        automatic = (folder/"campagne.json").exists()
        plan = monitor.manifest(folder) if automatic else monitor.manual_schedule(folder)
        previous = plan["end"] if automatic else monitor.manual_end(folder)
        if previous != req.previous_end:
            raise HTTPException(409,"Échéance modifiée. Actualise la session.")
        if automatic and (now >= previous or (folder/"arret").exists()):
            raise HTTPException(409,"Cette campagne est terminée.")
        if automatic and req.hours is None:
            raise HTTPException(422,"Une campagne automatique doit avoir une échéance.")
        seconds = req.hours*3600 if req.hours else None
        end = plan["start"] + seconds if plan["start"] is not None and seconds else None
        if end is not None and end <= now:
            raise HTTPException(422,"Choisis une durée dont la fin est encore à venir.")
        if automatic:
            monitor.write(folder/"campagne.json",encode(plan | {"end":end,"duration_updated":now}))
        else:
            monitor.write(folder/"duree.json",encode(plan | {"seconds":seconds}))
        self.record(folder,"duration",previous_end=previous,end=end,hours=req.hours)
        return {"ok":True}

    def recover(self):
        for key, folder in self.sessions().items():
            marker = folder / "reprise"
            if not marker.exists() or (folder/"campagne.json").exists():
                continue
            try:
                if (folder/"archive").exists() or monitor.manual_expired(folder, time.time()):
                    marker.unlink(missing_ok=True)
                elif not active(folder):
                    self.command(Command(key=key, action="start"))
            except (HTTPException, OSError, ValueError, sqlite3.Error):
                self.failed_resume.add(key)

    def command(self, req):
        folder = self.selected(req.key)
        campaign = monitor.status(folder, int(time.time()))
        archived = folder / "archive"
        marker = folder / "reprise"
        if req.action in ("archive", "restore"):
            if req.action == "archive":
                if self.running(req.key) or active(folder) or (campaign and not campaign["finished"]):
                    raise HTTPException(409, "Arrête le suivi avant d’archiver cette session.")
                marker.unlink(missing_ok=True)
                archived.touch()
            else:
                archived.unlink(missing_ok=True)
            self.record(folder, req.action)
            return {"ok": True}
        if archived.exists():
            raise HTTPException(409, "Restaure cette session avant de la modifier.")
        if campaign and (req.action == "start" or campaign["finished"]):
            raise HTTPException(409, "Cette campagne ne peut pas être redémarrée manuellement.")
        if req.action == "start":
            if self.running(req.key) or active(folder):
                raise HTTPException(409, "Un suivi est déjà actif.")
            config = folder / "risque.toml"
            ai = folder / "ai.toml"
            if not ai.exists():
                ai = self.ai_config
            provider = Options.load(ai).provider
            if provider == "openrouter" and not openrouter_provider.api_key():
                raise HTTPException(409, "Clé OpenRouter absente sur le serveur.")
            if provider == "openai" and not openai_provider.api_key():
                raise HTTPException(409, "Clé OpenAI absente sur le serveur.")
            cmd = [sys.executable, "-u", "-m", "cryptrading", "--config",
                   str(config if config.is_file() else self.config), "--ai-config", str(ai),
                   "ai-run", "--session", folder.parent.name, "--strategy", folder.name]
            if monitor.manual_expired(folder, time.time()):
                raise HTTPException(409,"Durée écoulée. Prolonge la session avant de la relancer.")
            initial = monitor.manual_schedule(folder)
            with (folder / "suivi.log").open("a") as log:
                if initial["start"] is None:
                    monitor.write(folder/"duree.json",encode(initial | {"start":int(time.time())}))
                try:
                    marker.touch()
                    self.processes[req.key] = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log,
                                                    stderr=subprocess.STDOUT, start_new_session=True)
                except OSError:
                    marker.unlink(missing_ok=True)
                    monitor.write(folder/"duree.json",encode(initial))
                    raise
            self.failed_resume.discard(req.key)
        elif req.action == "stop" and campaign:
            monitor.request_stop(folder)
        elif req.action == "stop":
            if self.running(req.key) != req.key:
                raise HTTPException(409, "Seul le suivi démarré ici peut être arrêté.")
            marker.unlink(missing_ok=True)
            self.processes[req.key].send_signal(signal.SIGINT)
        elif req.action == "pause":
            (folder / "pause").touch()
        else:
            (folder / "pause").unlink(missing_ok=True)
        self.record(folder, req.action)
        return {"ok": True}


def make_app(control, port, tailnet=None, *, container=False):
    @asynccontextmanager
    async def lifetime(app):
        async def monitor_ollama():
            while True:
                with suppress(OSError, ValueError, sqlite3.Error):
                    await asyncio.to_thread(bridge.refresh, control.root)
                await asyncio.sleep(25)
        task = asyncio.create_task(monitor_ollama()) if bridge.configured() else None
        await asyncio.to_thread(control.recover)
        worker = asyncio.create_task(notifications.run(control))
        snapshots = asyncio.create_task(backups.run(control))
        yield
        snapshots.cancel()
        with suppress(asyncio.CancelledError):
            await snapshots
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        with control.guard:
            for process in control.processes.values():
                if process.poll() is not None:
                    continue
                process.send_signal(signal.SIGINT)
                try:
                    process.wait(timeout=110)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifetime)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    proxy = os.getenv("CRYPTRADING_PROXY_IP") if container else None
    origin = os.getenv("CRYPTRADING_PROXY_ORIGIN") if container else None
    gateway = os.getenv("CRYPTRADING_DOCKER_GATEWAY") if container else None
    if proxy or origin or gateway:
        if not (proxy and origin and gateway):
            raise ValueError("Adresse du proxy, origine et passerelle Docker requises")
        public = urlsplit(origin)
        if (public.scheme not in ("https", "http") or not public.hostname
                or origin != f"{public.scheme}://{public.hostname}"
                or public.hostname in ("localhost", "127.0.0.1")
                or not ip_address(proxy).is_private or not ip_address(gateway).is_private
                or proxy == gateway):
            raise ValueError("Configuration du proxy invalide")

    @app.middleware("http")
    async def check_access(request: Request, call_next):
        host = request.headers.get("host", "").lower()
        client = request.client.host if request.client else None
        allowed = client == "127.0.0.1" and host in hosts
        expected_origin = f"http://{host}"
        if proxy:
            # Uvicorn garde l'adresse du pair TCP (proxy_headers=False).
            if client == proxy:
                allowed = (host == public.hostname and private_proxy_client(request.headers)
                           and request.headers.get("x-forwarded-proto") == public.scheme)
                expected_origin = origin
            elif client == gateway:
                allowed = host in hosts
        elif container and client and host in hosts:
            allowed = ip_address(client).is_private
        if tailnet and host in tailnet.hosts:
            allowed = await asyncio.to_thread(tailnet.allows, client)
        path = request.url.path
        login = path == "/api/auth" and request.method == "POST"
        if allowed and request.method == "POST":
            allowed = (request.headers.get("origin") == expected_origin and
                       (login or request.headers.get("x-ct-token") == control.token))
        if not allowed:
            return JSONResponse({"detail": "Accès refusé."}, status_code=403)
        request.state.secure = expected_origin.startswith("https://")
        if (path not in ("/", "/favicon.ico", "/health", "/api/auth")
                and not path.startswith("/static/") and not control.admin.valid(request.cookies.get(auth.COOKIE))):
            return JSONResponse({"detail": "Connexion requise."}, status_code=401,
                                headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'; object-src 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/api/auth")
    def access(request: Request):
        return dict(setup=not control.admin.file.exists(),
                    authenticated=control.admin.valid(request.cookies.get(auth.COOKIE)))

    @app.post("/api/auth")
    async def login(request: Request):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError
            token = await asyncio.to_thread(control.admin.login, body)
        except (ValueError, UnicodeError):
            raise HTTPException(422, "Invalid request") from None
        response = JSONResponse({"ok": True})
        response.set_cookie(auth.COOKIE, token, max_age=auth.TTL, httponly=True,
                            secure=request.state.secure, samesite="strict")
        return response

    @app.post("/api/logout")
    def logout(request: Request):
        with control.admin.lock:
            control.admin.sessions.pop(request.cookies.get(auth.COOKIE), None)
        response = JSONResponse({"ok": True})
        response.delete_cookie(auth.COOKIE)
        return response

    backups.install(app, control)

    @app.get("/favicon.ico")
    def favicon():
        return FileResponse(STATIC / "favicon.ico", media_type="image/x-icon")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/openrouter/models")
    def router_models():
        try:
            return openrouter_provider.models()
        except ValueError as exc:
            raise HTTPException(503,str(exc)) from exc

    @app.post("/api/openrouter")
    async def router_config(request: Request):
        # La clé ne doit jamais être incluse dans un détail de validation HTTP.
        if not openrouter_provider.settings_path() or control.options.provider!="openrouter":
            raise HTTPException(409,"OpenRouter non configuré.")
        try:
            data=await request.json()
            model=data["model"]
            key=data.get("key","").strip()
            if not isinstance(model,str) or len(model)>200 or len(key)>512:
                raise TypeError
        except (ValueError,TypeError,KeyError,AttributeError):
            raise HTTPException(422,"Configuration OpenRouter invalide.") from None
        try:
            await asyncio.to_thread(openrouter_provider.save, model, key, data.get("reset") is True,
                                    data.get("paid") is True,control.options.model,data.get("paid_limit"))
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        except OSError:
            raise HTTPException(503,"Écriture des paramètres impossible.") from None
        return {"ok":True}

    @app.post("/api/ollama/test")
    def test_connection(req: Addresses):
        if not bridge.configured():
            raise HTTPException(409, "Ollama non configuré.")
        try:
            return bridge.probe(req.lan, req.tail, both=True)
        except ValueError as exc:
            raise HTTPException(422, "Vérifie les noms ou adresses du réseau local et de Tailscale.") from exc

    @app.post("/api/ollama")
    def preference(req: Preference):
        if not bridge.configured():
            raise HTTPException(409, "Ollama non configuré.")
        try:
            bridge.addresses(req.lan, req.tail)
            bridge.refresh(control.root, req.model_dump())
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"ok": True}

    @app.get("/api/compare")
    def compare(keys: str, hours: int=720):
        if not 1<=hours<=720 or len(keys.split(","))>4:
            raise HTTPException(422,"Choisis jusqu’à quatre sessions et trente jours.")
        return insights.compare(control,keys.split(","),hours)

    @app.get("/api/decision")
    def decision(key: str,name: str,pair: str,hour: int):
        return insights.decision(control,key,name,pair,hour)

    @app.get("/api/alerts")
    def alerts(key: str):
        return insights.alerts(control,key)

    @app.get("/api/sources")
    def source_list():
        with read_db(control.root / "news.sqlite3") as db:
            return dict(items=list(registry.inventory(db).values()), x=bool(registry.token()))

    @app.post("/api/sources")
    def source_change(req: SourceEdit):
        from contextlib import closing
        with control.guard, closing(news.open_db(control.root / "news.sqlite3")) as db:
            try:
                registry.save(db,req)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
        return {"ok":True}

    @app.get("/api/state")
    def state(key: str = ""):
        with control.guard:
            return control.state(key)

    @app.get("/api/report")
    def report(key: str, name: str, lang: Literal["fr", "en"] = "fr"):
        folder = control.selected(key)
        campaign = monitor.status(folder, int(time.time()))
        path = folder / "bilans" / f"{name}.md"
        if (not campaign or name not in campaign["reports"] or path.is_symlink()
                or path.parent.is_symlink() or not path.is_file()):
            raise HTTPException(404, "Bilan introuvable.")
        headers = {"Content-Language": lang}
        if lang == "en":
            return PlainTextResponse(english_report(path.read_text(encoding="utf-8")), headers=headers)
        return FileResponse(path, media_type="text/plain", headers=headers)

    @app.get("/api/market")
    def market(key: str = ""):
        result = {}
        codes, history = PAIRS, control.data / "history"
        if key:
            folder = control.selected(key)
            if (folder / "selection.json").exists():
                from .multi import universe
                codes, history = universe(folder), folder / "history"
        for pair, code in codes.items():
            path = history / f"{code}_60.parquet"
            result[pair] = candles(path, path.stat().st_mtime_ns) if path.exists() else []
        return result

    @app.post("/api/sessions/duration")
    def duration(req: Duration):
        with control.guard:
            return control.duration(req)

    @app.post("/api/sessions/rename")
    def rename(req: RenameSession):
        with control.guard:
            return control.rename(req)

    @app.get("/api/markets")
    def markets():
        try:
            return {k:sorted(v) for k,v in catalog(int(time.time())//900).items()}
        except (ValueError, KeyError, OSError):
            raise HTTPException(503,"Catalogue Kraken indisponible.") from None

    @lru_cache(maxsize=1)
    def catalog(period):
        return baskets.spot_catalog()

    @app.get("/api/preparation/{identifier}")
    def preparation(identifier: str):
        return control.jobs.get(identifier,{"error":"Préparation expirée, vérifie les sessions."})

    @app.post("/api/sessions")
    def create(req: NewSession):
        with control.guard:
            if req.currency=="USD" or req.symbols is not None:
                return control.schedule(req)
            return control.create(req)

    @app.get("/api/impact")
    def impact(key: str):
        return insights.impact(control.selected(key))

    @app.get("/api/notifications")
    def preferences():
        return notifications.settings(control.root)

    @app.post("/api/notifications")
    async def configure(request: Request):
        # Never echo credential fields in FastAPI validation responses.
        try:
            body = await request.json()
            prefs = notifications.Preferences.model_validate(body)
            return await asyncio.to_thread(notifications.configure, control, prefs,
                                           body.get("destination"), body.get("remove", ""))
        except (ValueError, TypeError):
            raise HTTPException(422, "Vérifie les identifiants et l’adresse de destination.") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "Enregistrement impossible.") from None

    @app.post("/api/command")
    def command(req: Command):
        with control.guard:
            return control.command(req)

    app.mount("/static", StaticFiles(directory=STATIC))
    return app


def serve(port, config, ai_config, *, tailscale=False, container=False):
    if not 1024 <= port <= 65535:
        raise ValueError("Port local attendu entre 1024 et 65535")
    control = Control(Path("data"), config, ai_config)
    if container and (tailscale or not Path("/.dockerenv").exists()):
        raise ValueError("Le mode conteneur exige Docker et exclut le mode Tailscale.")
    if not tailscale:
        return uvicorn.run(make_app(control, port, container=container),
                           host="0.0.0.0" if container else "127.0.0.1", port=port,
                           access_log=False, proxy_headers=False)

    tailnet = Tailnet(port)
    # Un seul serveur conserve la propriété des suivis lancés depuis les deux accès.
    server = uvicorn.Server(uvicorn.Config(make_app(control, port, tailnet),
                                          access_log=False, proxy_headers=False))
    with socket.create_server(("127.0.0.1", port)) as local, \
            socket.create_server((tailnet.ip, port)) as private, suppress(KeyboardInterrupt):
        print(f"Accès Tailscale · http://{tailnet.ip}:{port}/", flush=True)
        server.run(sockets=[local, private])
