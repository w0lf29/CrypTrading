"""Per-session snapshots. Only archives signed by this installation are accepted."""
import asyncio
import csv
import hashlib
import hmac
import io
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import feeds, monitor
from .auth import private_write
from .experiment import VARIANTS
from .strategy import STRATEGIES

LOCK = RLock()
LIMIT = 256 * 1024**2
FILES = ("ai.toml", "risque.toml", "model.json", "selection.json", "validation.json",
         "duree.json", "commandes.jsonl", "campagne.json", "etat.json", "pause", feeds.MARKER)


class Schedule(BaseModel):
    enabled: bool
    keep: int = Field(ge=1, le=30, strict=True)


def directory(control):
    folder = control.data / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def policy(control):
    file = directory(control) / "policy.json"
    return json.loads(file.read_text()) if file.exists() else dict(enabled=True, keep=7)


def signature(control, path, length):
    key = control.data / "backup.key"
    if not key.exists():
        private_write(key, secrets.token_hex(32))
    digest = hmac.new(key.read_bytes(), digestmod="sha256")
    with path.open("rb") as stream:
        while length > 0:
            chunk = stream.read(min(length, 1024**2))
            if not chunk:
                raise ValueError
            digest.update(chunk)
            length -= len(chunk)
    return digest.digest()


def prefix(key):
    return hashlib.sha256(key.encode()).hexdigest()[:20] + "-"


def files(control, key):
    return sorted(directory(control).glob(prefix(key)+"*.zip"), reverse=True)


def snapshot(control, key):
    with LOCK, TemporaryDirectory(dir=directory(control)) as tmp:
        folder = control.selected(key)
        stamp = int(time.time())
        archive = Path(tmp) / "session.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=3) as z:
            z.writestr("snapshot.json", json.dumps(dict(version=1, strategy=folder.name,
                       name=control.display_name(folder), created=stamp,
                       end=monitor.end_time(folder, monitor.manifest(folder))
                       if (folder/"campagne.json").exists() else None)))
            paths = [folder / f for f in FILES]
            paths.extend((folder/"history").glob("*.parquet"))
            paths.extend((folder/"bilans").glob("*.md"))
            for path in paths:
                if path.is_file() and not path.is_symlink() and not path.parent.is_symlink():
                    z.write(path, path.relative_to(folder).as_posix())
            names = list(VARIANTS)
            if (folder/"surveillance.sqlite3").is_file():
                names.append("surveillance")
            for name in names:
                db = folder / (name+".sqlite3")
                target = Path(tmp) / db.name
                with monitor.read_db(db) as source, closing(sqlite3.connect(target)) as dest:
                    source.backup(dest)
                z.write(target, db.name)
        if archive.stat().st_size + 32 > LIMIT:
            raise HTTPException(413, "Archive trop volumineuse.")
        mac = signature(control, archive, archive.stat().st_size)
        with archive.open("ab") as stream:
            stream.write(mac)
        output = directory(control) / (prefix(key)+str(time.time_ns())+".zip")
        archive.replace(output)
        for old in files(control,key)[policy(control)["keep"]:]:
            old.unlink()
        return output


def restore(control, path):
    with LOCK, control.guard:
        size = path.stat().st_size
        with path.open("rb") as stream:
            if not 32 < size <= LIMIT:
                raise ValueError
            stream.seek(-32, 2)
            if not hmac.compare_digest(stream.read(), signature(control,path,size-32)):
                raise ValueError
        control.root.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=control.root, prefix=".restore-") as tmp, ZipFile(path) as z:
            info = json.loads(z.read("snapshot.json"))
            strategy = info["strategy"]
            if info["version"] != 1 or strategy not in STRATEGIES:
                raise ValueError
            folder = Path(tmp) / strategy
            folder.mkdir()
            for item in z.namelist():
                if item == "snapshot.json":
                    continue
                if Path(item).is_absolute() or ".." in Path(item).parts:
                    raise ValueError
                z.extract(item, folder)
            for name in VARIANTS:
                with monitor.read_db(folder/(name+".sqlite3")) as db:
                    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise ValueError
                    db.execute("SELECT state FROM portfolio").fetchone()[0]
            tag = secrets.token_hex(6)
            key = "restore_"+tag+"/"+strategy
            monitor.write(folder/"nom.txt", info["name"][:48] + " · " + tag)
            if info["end"] is not None:
                marker = folder/"arret"
                marker.touch()
                import os
                end = min(info["created"],info["end"])
                os.utime(marker,(end,end))
            (folder/"pause").touch()
            dest = control.root / key
            dest.parent.mkdir()
            folder.rename(dest)
            return {"key":key}


def daily(control):
    settings = policy(control)
    if not settings["enabled"]:
        return
    for key, folder in control.sessions().items():
        if (folder/"archive").exists():
            continue
        previous = files(control,key)
        if not previous or time.time()-previous[0].stat().st_mtime >= 86400:
            snapshot(control,key)


async def run(control):
    while True:
        try:
            await asyncio.to_thread(daily,control)
        except (OSError, sqlite3.Error, HTTPException, ValueError):
            import logging
            logging.exception("Session backup failed")
        await asyncio.sleep(900)


def transactions(folder):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["portfolio","timestamp_utc","pair","action","reason","quantity","price","fee","cash","stop","source"])
    yield "\ufeff"+stream.getvalue()
    for name in VARIANTS:
        with monitor.read_db(folder/(name+".sqlite3")) as db:
            for row in db.execute("SELECT ts,pair,action,reason,qty,price,fee,cash,stop,source "
                                  "FROM journal WHERE action IN ('achat','vente') ORDER BY id"):
                stream.seek(0)
                stream.truncate()
                writer.writerow([name,time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(row[0])),*row[1:]])
                yield stream.getvalue()


def install(app, control):
    @app.get("/api/transactions")
    def csv_export(key: str):
        return StreamingResponse(transactions(control.selected(key)), media_type="text/csv",
            headers={"Content-Disposition":"attachment; filename=transactions.csv"})

    @app.get("/api/backups")
    def listing(key: str=""):
        if key:
            control.selected(key)
        return dict(**policy(control), items=[dict(id=f.name, ts=int(f.stat().st_mtime),
                    size=f.stat().st_size) for f in files(control,key)] if key else [])

    @app.post("/api/backups/policy")
    def schedule(req: Schedule):
        with LOCK:
            private_write(directory(control)/"policy.json",req.model_dump_json())
        return {"ok":True}

    @app.post("/api/backups")
    def create(key: str):
        return {"id":snapshot(control,key).name}

    def find(key, name):
        control.selected(key)
        for path in files(control,key):
            if path.name == name and not path.is_symlink():
                return path
        raise HTTPException(404)

    @app.get("/api/backups/download")
    def download(key: str, name: str):
        return FileResponse(find(key,name), filename=name)

    @app.post("/api/backups/restore")
    async def recover(request: Request, key: str="", name: str=""):
        try:
            if name:
                return await asyncio.to_thread(restore, control, find(key,name))
            with TemporaryDirectory(dir=directory(control)) as tmp:
                path = Path(tmp)/"upload"
                with path.open("wb") as stream:
                    async for chunk in request.stream():
                        if stream.tell()+len(chunk)>LIMIT:
                            raise HTTPException(413)
                        stream.write(chunk)
                return await asyncio.to_thread(restore,control,path)
        except (OSError, ValueError, BadZipFile, KeyError, sqlite3.Error):
            raise HTTPException(422,"Archive invalide ou provenant d’une autre instance.") from None
