"""Tester puis activer le profil RSS sur les deux campagnes existantes du homelab."""
import argparse
import json
import time
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from cryptrading import feeds, monitor, news
from cryptrading.ml import Options, ROOT
from cryptrading.openrouter_provider import usage

folders = [ROOT / key / "croisement" for key in ("phase5", "multidevises")]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--activate", action="store_true")
activate = parser.parse_args().activate
symbols = [pair.split("/")[0] for pair in monitor.manifest(folders[1])["pairs"]]
profile = feeds.profile(symbols, int(time.time()))
base, multi = [Options.load(folder / "ai.toml") for folder in folders]
if base != multi or base.provider != "openrouter":
    raise ValueError("Options des campagnes incompatibles")
options = replace(base, feeds=tuple(profile["sources"]), symbols=tuple(profile["symbols"]))
path = ROOT / "news.sqlite3"
if not activate:
    news.collect(path, options)
with closing(news.open_db(path)) as db:
    now = int(time.time())
    status = news.filter_state(db, options, now)
    alerts = news.snapshot(db, options, now)
    print("Statut", status, "Appels UTC", usage(db, now))
    for src, ok, recent, relevant in db.execute(
            "SELECT source,healthy,recent,relevant FROM source_checks WHERE model=?", (options.cache_key,)):
        print(feeds.SOURCES[src][0], "OK" if ok else "Erreur", relevant, "/", recent)
    results = db.execute("""SELECT title,assets,tone,impact,hours FROM headlines JOIN assessments USING(id)
                            WHERE model=? AND published>? ORDER BY published DESC""",
                         (options.cache_key, now-options.window)).fetchall()
    for title, assets, tone, impact, hours in results:
        print(title[:105], assets, tone, impact, hours)
    if alerts is None or now - status[0] > options.poll or not results:
        raise ValueError("Collecte et classement récents requis avant activation")
    if activate:
        for folder in folders:
            if (folder / feeds.MARKER).exists():
                raise ValueError("Profil déjà installé")
            for name in monitor.VARIANTS:
                with monitor.read_db(folder / (name + ".sqlite3")) as wallet:
                    state = json.loads(wallet.execute("SELECT state FROM portfolio").fetchone()[0])
                    if state["positions"]:
                        raise ValueError("Position ouverte, différer le redémarrage")
                    print(folder.parent.name, name, state["cash"], state["last_hour"])
        profile["activated"] = int(time.time())
        for folder in folders:
            monitor.write(folder / feeds.MARKER, json.dumps(profile, indent=2))
        print("Activation",profile["activated"])
