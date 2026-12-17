"""Lots de titres publics. Quota partagé via la base des actualités."""
import http.client
import json
import os
import re
import time
import tempfile
from threading import Lock
from functools import lru_cache
from contextlib import closing
from pathlib import Path

from .kraken import TLS

ROUTER = "openrouter/free"
SETTINGS_LOCK = Lock()
DAILY_LIMIT = 50
DAY = 86400
BURST = 5
WAITING = "Titres en attente du prochain lot OpenRouter"
PAID_EXHAUSTED = "Plafond quotidien des appels payants atteint"
EXHAUSTED = "Quota local OpenRouter atteint · reprise après minuit UTC"


def free_model(model):
    return model == ROUTER or bool(re.fullmatch(r"[~\w.-]+/[\w.-]+:free", model, re.ASCII))


def docker_key():
    path = os.getenv("OPENROUTER_API_KEY_FILE")
    try:
        key = (Path(path).read_text() if path else os.getenv("OPENROUTER_API_KEY", "")).strip()
    except (OSError, UnicodeError):
        return ""
    return key if key.isascii() and key.isprintable() and " " not in key else ""


def settings_path():
    root = os.getenv("CRYPTRADING_ROUTER_DIR")
    return Path(root) / "settings.json" if root else None


def settings():
    path = settings_path()
    if path:
        try:
            return json.loads(path.read_text())
        except FileNotFoundError:
            pass
    return {}


def api_key():
    return settings().get("key") or docker_key()


def public_settings(default):
    cfg = settings()
    return dict(model=cfg.get("model",default), paid=cfg.get("paid",False), paid_limit=cfg.get("paid_limit",50),
                override=bool(cfg.get("key")), writable=bool(settings_path()))


def get_data(path, key=""):
    try:
        with closing(http.client.HTTPSConnection("openrouter.ai", timeout=10, context=TLS)) as conn:
            conn.request("GET", "/api/v1/"+path, headers={"Authorization":"Bearer "+key} if key else {})
            response=conn.getresponse()
            if response.status!=200:
                raise RuntimeError(response.status)
            return json.loads(response.read(10*1024*1024))["data"]
    except RuntimeError as err:
        raise ValueError(f"OpenRouter · HTTP {err.args[0]}") from None
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError):
        raise ValueError("OpenRouter indisponible.") from None


@lru_cache(maxsize=2)
def catalog(period):
    entries=get_data("models")
    models=[]
    for entry in entries:
        name=entry.get("id","")
        if not re.fullmatch(r"[~\w.-]+/[\w.:-]+",name,re.ASCII) or name.startswith("openrouter/"):
            continue
        if "structured_outputs" not in entry.get("supported_parameters",[]) or "text" not in entry.get("architecture",{}).get("output_modalities",[]):
            continue
        prices=entry.get("pricing",{})
        models.append(dict(id=name,free=free_model(name),input=prices.get("prompt"),output=prices.get("completion")))
    return sorted(models,key=lambda m:(not m["free"],m["id"]))


def models():
    return catalog(int(time.time())//900)


def save(model, key, reset, paid, default=ROUTER, paid_limit=None):
    with SETTINGS_LOCK:
        _save(model, key, reset, paid, default, paid_limit)


def _save(model, key, reset, paid, default, paid_limit):
    path=settings_path()
    if not path:
        raise ValueError("Configuration serveur indisponible.")
    old=settings()
    if reset and key:
        raise ValueError("Choisis une seule source de clé.")
    if not free_model(model) and not paid:
        raise ValueError("Confirme la facturation du modèle choisi.")
    if model not in (ROUTER,old.get("model",default)) and not any(m["id"]==model for m in models()):
        raise ValueError("Modèle absent du catalogue compatible.")
    value="" if reset else key or old.get("key","")
    if key or reset:
        candidate=value or docker_key()
        if not candidate or not candidate.isascii() or not candidate.isprintable() or " " in candidate:
            raise ValueError("Clé invalide ou absente.")
        if not isinstance(get_data("key",candidate),dict):
            raise ValueError("Impossible de vérifier la clé.")
    if paid_limit is None or free_model(model):
        paid_limit=old.get("paid_limit",50)
    if type(paid_limit) is not int or not 1 <= paid_limit <= 100000:
        raise ValueError("Le plafond payant doit être un entier de 1 à 100 000 appels par jour.")
    payload=dict(key=value,model=model,paid=not free_model(model),paid_limit=paid_limit)
    with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,delete_on_close=False) as tmp:
        json.dump(payload,tmp)
        tmp.flush()
        os.replace(tmp.name,path)


def request(model, titles, instructions, schema):
    key = api_key()
    cfg = settings()
    if not key or not (free_model(model) or (cfg.get("paid") and model == cfg.get("model"))):
        raise ValueError("Clé OpenRouter absente ou modèle non gratuit")
    items = {str(i): title for i, title in enumerate(titles)}
    output = dict(type="object", additionalProperties=False, required=list(items),
                  properties=dict.fromkeys(items, schema))
    body = dict(model=model, stream=False, max_tokens=4096,
                provider={"require_parameters": True},
                messages=[dict(role="system", content=instructions +
                               "\nApply independently to each indexed headline. Keep every index."),
                          dict(role="user", content=json.dumps(items))],
                response_format=dict(type="json_schema", json_schema=dict(
                    name="headlines", strict=True, schema=output)))
    try:
        with closing(http.client.HTTPSConnection("openrouter.ai", timeout=45, context=TLS)) as conn:
            conn.request("POST", "/api/v1/chat/completions", json.dumps(body),
                         {"Content-Type": "application/json", "Authorization": "Bearer " + key})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"OpenRouter · HTTP {response.status}")
            data = json.loads(response.read(1024 * 1024))
        choice, = data["choices"]
        if choice["finish_reason"] != "stop":
            raise ValueError("Réponse OpenRouter incomplète")
        result = json.loads(choice["message"]["content"])
        if not isinstance(result, dict) or result.keys() != items.keys():
            raise ValueError("Indices OpenRouter invalides")
        return [result[i] for i in items]
    except (OSError, http.client.HTTPException, TypeError, KeyError, json.JSONDecodeError,
            UnicodeError, RecursionError):
        raise ValueError("OpenRouter indisponible ou réponse illisible") from None


def usage(db, now, paid=False):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='router_calls'").fetchone():
        return 0
    if not any(row[1]=="model" for row in db.execute("PRAGMA table_info(router_calls)")):
        return 0 if paid else db.execute("SELECT COUNT(*) FROM router_calls WHERE sent>=?",(now-now%DAY,)).fetchone()[0]
    return sum(count for name,count in db.execute(
        "SELECT model,COUNT(*) FROM router_calls WHERE sent>=? GROUP BY model",
        (now - now % DAY,)) if (bool(name) and not free_model(name)) == paid)


def next_slot(now, used):
    """Crédit initial de cinq tentatives et report des créneaux inutilisés en journée."""
    midnight = now - now % DAY
    if used >= DAILY_LIMIT:
        return midnight + DAY
    available_at = midnight + (used + 1 - BURST) * DAY // DAILY_LIMIT
    return max(now, available_at)


def classify(db, options, titles, instructions, schema, validate):
    # collect() détient le verrou interprocessus de la base pendant toute la collecte.
    if not api_key():
        raise ValueError("Clé OpenRouter absente ou illisible")
    if not titles:
        return []
    db.execute("""CREATE TABLE IF NOT EXISTS router_calls(
        sent INTEGER, session_key TEXT, model TEXT, success INTEGER DEFAULT 0)""")
    now = int(time.time())
    cfg=settings()
    chosen=cfg.get("model",options.model)
    paid=not free_model(chosen)
    used = usage(db, now)
    if not paid and next_slot(now, used) > now:
        raise ValueError(EXHAUSTED if used >= DAILY_LIMIT else WAITING)
    # Si le secours vient de fonctionner, éviter de payer en quota un échec
    # du modèle principal à chaque collecte. Réessayer le principal après 2 h.
    recent = db.execute("""SELECT model,success FROM router_calls
                           WHERE session_key=? AND sent>? ORDER BY rowid DESC""",
                        (options.cache_key, now - 7200)).fetchall()
    models = dict.fromkeys((chosen, ROUTER))
    primary = next((ok for name, ok in recent if name == chosen), None)
    if not paid and primary == 0 and recent[0] == (ROUTER, 1):
        models = [ROUTER]
    for model in models:
        now = int(time.time())
        billable=not free_model(model)
        limit=cfg.get("paid_limit",50) if billable else DAILY_LIMIT
        count=usage(db,now,billable)
        if billable and count >= limit:
            raise ValueError(PAID_EXHAUSTED)
        if count >= limit:
            raise ValueError(EXHAUSTED)
        with db:
            row = db.execute("INSERT INTO router_calls(sent,session_key,model) VALUES(?,?,?)",
                             (now, options.cache_key, model)).lastrowid
        print(f"OpenRouter · {model} · appel {count+1}/{limit} UTC", flush=True)
        try:
            results = [validate(item) for item in request(model, titles, instructions, schema)]
        except ValueError as exc:
            if model == ROUTER or str(exc).endswith(("HTTP 401", "HTTP 402", "HTTP 403", "HTTP 429")):
                raise
            continue
        with db:
            db.execute("UPDATE router_calls SET success=1 WHERE rowid=?", (row,))
        from .feeds import Classified
        return Classified(results,model)
