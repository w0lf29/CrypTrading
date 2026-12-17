"""Campagne parallèle au comptant, avec accès en lecture seule aux actualités."""
import json
import shutil
import signal
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event

import pyarrow.parquet as pq

from . import kraken, monitor
from .__main__ import ERRORS, show_events
from .campaign import watch
from .engine import Settings, encode
from .experiment import experiment
from .ml import ROOT, Model, Options
from .strategy import HOUR, LOOKBACK, indicators
import re

SESSION = "multidevises"
STRATEGY = "croisement"
SEED = Path("/seed/multi")


def universe(folder):
    markets = json.loads((folder / "selection.json").read_text())["markets"]
    codes = {pair: v["code"] for pair, v in markets.items()}
    if not codes or len({p.partition("/")[2] for p in codes}) != 1:
        raise ValueError("Panier vide ou devises mélangées")
    for pair, code in codes.items():
        symbol, _, quote = pair.partition("/")
        if (quote not in ("EUR","USD") or not re.fullmatch("[A-Z0-9]{1,24}",symbol)
                or code not in (symbol+quote, {"BTC":"XBT","DOGE":"XDG"}.get(symbol,symbol)+quote)):
            raise ValueError(f"Code de paire incompatible · {pair}")
    return codes


def prepare(root, seed, now):
    folder = root / SESSION / STRATEGY
    if (folder / "campagne.json").exists():
        return folder, monitor.manifest(folder)
    reference = root / "phase5" / STRATEGY
    end = monitor.manifest(reference)["end"]
    if now >= end or (reference / "arret").exists():
        raise ValueError("Campagne témoin terminée")
    codes = universe(seed)
    Model.load(seed / "model.json")
    if folder.exists() and not (folder / ".preparation").exists():
        raise ValueError("Nom de session déjà utilisé")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".preparation").touch()
    for name in ("risque.toml", "ai.toml"):
        shutil.copyfile(reference / name, folder / name)
    from .feeds import MARKER
    if (reference / MARKER).exists():
        shutil.copyfile(reference / MARKER, folder / MARKER)
    for name in ("model.json", "selection.json", "validation.json"):
        shutil.copyfile(seed / name, folder / name)
    history = folder / "history"
    history.mkdir(exist_ok=True)
    for code in codes.values():
        filename = code + "_60.parquet"
        shutil.copyfile(seed / filename, history / filename)
    plan = dict(start=now, end=end, pairs=codes)
    monitor.write(folder / "campagne.json", encode(plan))
    (folder / ".preparation").unlink()
    return folder, plan


def refresh(folder, codes, hour, done):
    rules = kraken.markets(codes)
    points = {}
    root = folder / "history"
    for pair, code in codes.items():
        if done.is_set():
            break
        try:
            rows = pq.read_table(root / f"{code}_60.parquet").to_pylist()
            if not rows or rows[-1]["timestamp"] != hour - HOUR:
                if done.wait(1.25):
                    break
                rows = kraken.recent(pair, 60, hour, codes)
                kraken.archive(root, pair, 60, rows, codes)
            points[pair] = indicators(rows[-LOOKBACK:], hour)
        except ERRORS as error:
            print(f"{pair} exclue de cette décision · {error}", flush=True)
    if not points and not done.is_set():
        raise ValueError("Aucune bougie exploitable")
    return hour, rules, points


def run_feed(group, folder, codes, pool, done, stop):
    rules = kraken.markets(codes)
    loaded, pending, last_write = None, None, 0
    retry_at = 0
    with closing(kraken.stream(codes=codes)) as stream:
        for quotes in stream:
            if stop():
                return
            now = int(time.time())
            hour = now // HOUR * HOUR
            if pending and pending.done():
                try:
                    loaded, rules, points = pending.result()
                    loaded_at = now
                except ERRORS as exc:
                    print("Actualisation impossible", exc, flush=True)
                    retry_at = now + 30
                pending = None
            if loaded != hour and not pending and now >= retry_at:
                pending = pool.submit(refresh, folder, codes, hour, done)
            # Contrôler chaque franchissement de stop, même entre deux écritures.
            held = [(p, pos["stop"]) for sim in group.sims.values()
                    for p, pos in sim.state["positions"].items()]
            if now == last_write and not any(p in quotes and quotes[p].bid <= limit for p, limit in held):
                continue
            last_write = now
            decide = loaded == hour and group.state["last_hour"] != hour
            if decide:
                fresh = {p for p in points if p in quotes and quotes[p].fresh(now, group.cfg)
                         and p in rules and rules[p].online}
                # Laisser arriver les premiers prix, puis isoler les actifs périmés.
                decide = bool(fresh) and (len(fresh) == len(points) or now - loaded_at >= 30)
                if decide:
                    print(f"Décision · {len(fresh)}/{len(codes)} paires éligibles", flush=True)
            events = group.update(now, quotes, rules, points if decide else {},
                                  hour=hour if decide else None)
            show_events(events)


def follow(group, folder, codes, *, should_stop=None, seconds=None):
    deadline = time.monotonic() + seconds if seconds else None
    done = Event()
    def stopped():
        return (done.is_set() or (deadline is not None and time.monotonic() >= deadline)
                or (should_stop and should_stop()))

    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            while not stopped():
                try:
                    run_feed(group, folder, codes, pool, done, stopped)
                except ERRORS as exc:
                    print("Reconnexion multidevises ·", exc, flush=True)
                    done.wait(5 if deadline is None else min(5, max(0, deadline - time.monotonic())))
        finally:
            done.set()


def run():
    folder, plan = prepare(ROOT, SEED, int(time.time()))
    if time.time() >= monitor.end_time(folder, plan):
        with closing(monitor.open_log(folder)) as db:
            monitor.publish(folder, db, plan, int(time.time()), force=True)
        return
    config = Settings.load(folder / "risque.toml")
    options = Options.load(folder / "ai.toml")
    codes = universe(folder)
    if codes != plan["pairs"]:
        raise ValueError("Univers de la campagne modifié")
    done = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: done.set())
    with experiment(config, options, STRATEGY, session=SESSION, campaign=True,
                    universe=codes) as group, ThreadPoolExecutor(max_workers=2) as pool:
        watcher = pool.submit(watch, folder, plan, config, group.options, done)

        def stop():
            return done.is_set() or watcher.done() or time.time() >= monitor.end_time(folder, plan)

        try:
            while not stop():
                try:
                    run_feed(group, folder, codes, pool, done, stop)
                except ERRORS as exc:
                    print("Reconnexion multidevises ·", exc, flush=True)
                    done.wait(5)
        finally:
            done.set()
            watcher.result()
            with closing(monitor.open_log(folder)) as db:
                monitor.publish(folder, db, plan, int(time.time()), force=True)
    if time.time() < monitor.end_time(folder, plan):
        raise SystemExit(1)


if __name__ == "__main__":
    run()
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    print("Campagne multidevises close", flush=True)
    Event().wait()
