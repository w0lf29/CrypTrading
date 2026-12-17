"""Client Ollama direct partagé par les simulations Docker."""
import http.client
import json
import os
import re
import socket
import sqlite3
import time
from contextlib import closing, contextmanager
from ipaddress import IPv4Address, ip_network
from pathlib import Path

from . import feeds

ROOT = Path("data/ai")
MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b")
LAN = tuple(map(ip_network, ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")))
TAIL = (ip_network("100.64.0.0/10"),)
ERRORS = (ValueError, KeyError, TypeError, OSError, http.client.HTTPException, RecursionError)


def configured():
    return any(os.getenv(k) for k in ("OLLAMA_LAN_IP", "OLLAMA_TAIL_IP", "CRYPTRADING_ROUTER_DIR"))


def addresses(lan, tail):
    if not (lan or tail) or lan and lan == tail:
        raise ValueError("Indique au moins une adresse et deux valeurs distinctes.")
    for value, nets in ((lan, LAN), (tail, TAIL)):
        if not value:
            continue
        try:
            ip = IPv4Address(value)
        except ValueError:
            if (not re.search("[a-zA-Z]",value) or len(value)>253
                    or any(not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?",part)
                           for part in value.removesuffix(".").split("."))):
                raise ValueError("Nom d’hôte incorrect.") from None
        else:
            if not any(ip in net for net in nets):
                raise ValueError("Adresse IPv4 locale ou Tailscale attendue.")
    return [v for v in (lan, tail) if v]


def resolve(host, nets):
    try:
        ip = IPv4Address(host)
    except ValueError:
        ip = IPv4Address(socket.gethostbyname(host))
    if not any(ip in net for net in nets):
        raise ValueError("Adresse hors du réseau autorisé.")
    return str(ip)


@contextmanager
def connect(root):
    root.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(root / "ollama.sqlite3", timeout=3)) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS direct(
              id INTEGER PRIMARY KEY, enabled INTEGER, lan TEXT, tail TEXT, model TEXT,
              seen INTEGER DEFAULT 0, host TEXT DEFAULT '', models TEXT DEFAULT '[]',
              last_ok INTEGER, last_error INTEGER, busy_until INTEGER DEFAULT 0)""")
        if not db.execute("SELECT id FROM direct").fetchone():
            enabled, model = int(bool(os.getenv("OLLAMA_LAN_IP") or os.getenv("OLLAMA_TAIL_IP"))), MODEL
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='ollama_models'").fetchone():
                enabled, model = db.execute("SELECT enabled,selected FROM mac,ollama_models").fetchone()
            with db:
                db.execute("INSERT OR IGNORE INTO direct(id,enabled,lan,tail,model) VALUES(1,?,?,?,?)",
                           (enabled, os.getenv("OLLAMA_LAN_IP",""), os.getenv("OLLAMA_TAIL_IP",""), model))
        yield db


def api(host, body=None):
    if not any(IPv4Address(host) in net for net in LAN + TAIL):
        raise ValueError("Adresse privée attendue")
    with closing(http.client.HTTPConnection(host, 11434, timeout=85 if body else 2)) as conn:
        conn.request("POST" if body else "GET", "/api/chat" if body else "/api/tags",
                     json.dumps(body) if body else None, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Ollama indisponible")
        return json.loads(response.read(1024 * 1024))


def probe(lan, tail, both=False):
    results = {}
    for host in addresses(lan, tail):
        try:
            tags = api(resolve(host, LAN if host == lan else TAIL))["models"]
            results[host] = sorted({m["name"] for m in tags if isinstance(m, dict)
                                    and isinstance(m.get("name"), str) and m["name"]
                                    and not m.get("remote_host") and not m.get("remote_model")
                                    and "cloud" not in m["name"].lower()})
            if not both and results[host]:
                break
        except ERRORS:
            results[host] = None
    return results


def status(root=ROOT):
    if not configured():
        return None
    with connect(root) as db:
        data = dict(db.execute("SELECT * FROM direct").fetchone())
    data["models"] = json.loads(data["models"])
    busy = data.pop("busy_until") > time.time()
    connected = bool(data["host"] and (time.time()-data["seen"] < 65 or busy))
    online = connected and data["model"] in data["models"]
    return dict(data, enabled=bool(data["enabled"]), connected=connected, busy=busy,
                online=online, preferred=online and bool(data["enabled"]))


def refresh(root=ROOT, settings=None):
    before = status(root)
    config = settings or before
    if not settings and (not config["enabled"] or config["busy"]):
        return
    results = probe(config["lan"], config["tail"]) if config["enabled"] else {}
    host = next((h for h, names in results.items() if names), "")
    models = results.get(host) or []
    if settings and config["enabled"] and config["model"] not in models:
        raise ValueError("Modèle indisponible. Teste les adresses et choisis un modèle installé.")
    with connect(root) as db, db:
        cur = db.execute("""UPDATE direct SET enabled=?,lan=?,tail=?,model=?,seen=?,host=?,models=?
            WHERE enabled=? AND lan=? AND tail=? AND model=? AND busy_until<=?""",
            (config["enabled"], config["lan"], config["tail"], config["model"], int(time.time()),
             host, json.dumps(models or before["models"]), before["enabled"], before["lan"],
             before["tail"], before["model"], time.time()))
        if settings and not cur.rowcount:
            raise ValueError("Une analyse ou une modification est en cours. Réessaie dans un instant.")


def ask(items, symbols, root=ROOT):
    if not items or not configured():
        return None
    with connect(root) as db, db:
        cur = db.execute("UPDATE direct SET busy_until=? WHERE enabled AND busy_until<=?",
                         (time.time()+100,time.time()))
        if not cur.rowcount:
            return None
    ok = False
    try:
        cfg = status(root)
        hosts = probe(cfg["lan"], cfg["tail"])
        host = next((h for h, names in hosts.items() if names and cfg["model"] in names), None)
        if not host:
            return None
        ip = resolve(host, LAN if host == cfg["lan"] else TAIL)
        answers = classify(ip, items, symbols, cfg["model"])
        result = [feeds.validate(item, symbols) for item in answers]
        ok = True
        return feeds.Classified(result,cfg["model"])
    except ERRORS:
        return None
    finally:
        field = "last_ok" if ok else "last_error"
        with connect(root) as db, db:
            db.execute(f"UPDATE direct SET busy_until=0,{field}=?", (int(time.time()),))


def classify(host, items, symbols, model):
    if not 1 <= len(items) <= 24 or not all(isinstance(s, str) and len(s) <= 600 for s in items):
        raise ValueError("Lot incorrect")
    feeds.profile(symbols, 0)
    inputs = {str(i): s for i, s in enumerate(items)}
    output = dict(type="object", required=list(inputs), additionalProperties=False,
                  properties=dict.fromkeys(inputs, feeds.schema(symbols)))
    result = api(host, {
        "model": model, "stream": False, "think": False, "keep_alive": "5m",
        "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 2600},
        "format": output,
        "messages": [{"role":"system","content":feeds.prompt(symbols) +
                      "\nClassify each headline independently. Return an object with its exact indices."},
                     {"role":"user","content":json.dumps(inputs, ensure_ascii=False)}]})
    answers = json.loads(result["message"]["content"])
    if not result.get("done") or not isinstance(answers, dict) or answers.keys() != inputs.keys():
        raise ValueError("Lot incomplet")
    return [answers[i] for i in inputs]
