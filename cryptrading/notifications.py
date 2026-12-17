"""Optional outgoing simulation alerts. Destinations stay on the server."""
import asyncio
import json
import sqlite3
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from fastapi import HTTPException
from pydantic import BaseModel

from .experiment import VARIANTS
from .monitor import read_db, write

LOCK = Lock()
CHANNELS = ("telegram", "discord", "ntfy", "gotify")


class Preferences(BaseModel):
    channel: Literal["", "telegram", "discord", "ntfy", "gotify"] = ""
    trades: bool = True
    incidents: bool = True
    reports: bool = True


def targets(root):
    path = root / "destinations.json"
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text())
    return {k: raw[k] for k in CHANNELS if isinstance(raw.get(k), dict)}


def state(root):
    path = root / "notifications.json"
    return json.loads(path.read_text()) if path.exists() else {}


def settings(root):
    saved = state(root)
    return dict(options=list(targets(root)), error=saved.get("error", False),
                **saved.get("preferences", Preferences().model_dump()))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def send(channel, target, message):
    headers = {"Content-Type": "application/json"}
    if channel == "telegram":
        url = f"https://api.telegram.org/bot{target['token']}/sendMessage"
        body = dict(chat_id=target["chat_id"], text=message)
    else:
        url = target["url"]
        if urlsplit(url).scheme != "https":
            raise ValueError("HTTPS required")
        if channel == "discord":
            if urlsplit(url).hostname != "discord.com":
                raise ValueError("Discord URL required")
            body = dict(content=message, allowed_mentions={"parse": []})
        elif channel == "gotify":
            headers["X-Gotify-Key"] = target["token"]
            body = dict(title="CrypTrading", message=message)
        else:
            headers["Content-Type"] = "text/plain; charset=utf-8"
            if target.get("token"):
                headers["Authorization"] = "Bearer " + target["token"]
            body = message
    payload = (body if isinstance(body, str) else json.dumps(body)).encode()
    request = Request(url, data=payload, headers=headers)
    with build_opener(NoRedirect).open(request, timeout=5):
        pass


def streams(control, prefs):
    for key, folder in control.sessions().items():
        if (folder / "archive").exists():
            continue
        name = control.display_name(folder) or key
        if prefs.trades:
            for variant in VARIANTS:
                yield (folder / f"{variant}.sqlite3", name + " · " + variant,
                       "journal", "action || ' ' || pair || ' · ' || qty || ' @ ' || price",
                       "action IN ('achat','vente')")
        path = folder / "surveillance.sqlite3"
        if path.exists():
            if prefs.incidents:
                yield path, name, "events", "detail", "1"
            if prefs.reports:
                yield path, name, "reports", "'Bilan disponible · ' || day", "closed=1"


def scan(control, prefs, cursors, initialize=False):
    for path, name, table, column, where in streams(control, prefs):
        key = str(path.relative_to(control.root)) + ":" + table
        with read_db(path) as db:
            if initialize:
                cursors[key] = db.execute(f"SELECT coalesce(max(rowid),0) FROM {table}").fetchone()[0]
                continue
            rows = db.execute(f"SELECT rowid,{column} FROM {table} WHERE rowid>? AND {where} "
                              "ORDER BY rowid LIMIT 20", (cursors.get(key, 0),)).fetchall()
        for number, detail in rows:
            yield key, number, f"CrypTrading · Simulation · {name} · {detail}"[:1800]


def configure(control, prefs):
    with LOCK:
        root = control.root
        cursors = {}
        if prefs.channel:
            if prefs.channel not in targets(root):
                raise HTTPException(409, "Destination indisponible")
            list(scan(control, prefs, cursors, initialize=True))
        root.mkdir(parents=True, exist_ok=True)
        write(root / "notifications.json", json.dumps(dict(preferences=prefs.model_dump(), cursors=cursors)))
        return settings(root)


def poll(control):
    with LOCK:
        root = control.root
        saved = state(root)
        prefs = Preferences(**saved.get("preferences", {}))
        if not prefs.channel:
            return
        path = root / "notifications.json"
        try:
            target = targets(root)[prefs.channel]
            for key, number, message in scan(control, prefs, saved["cursors"]):
                send(prefs.channel, target, message)
                saved["cursors"][key] = number
                write(path, json.dumps(saved))
                break
            failed = False
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error):
            failed = True
        if saved.get("error", False) != failed:
            saved["error"] = failed
            write(path, json.dumps(saved))


async def run(control):
    while True:
        try:
            await asyncio.to_thread(poll, control)
        except (OSError, ValueError, sqlite3.Error):
            pass
        await asyncio.sleep(10)
