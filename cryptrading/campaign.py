"""Campagne de simulation avec échéance modifiable."""

import argparse
import json
import shutil
import signal
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event

from . import feeds, monitor, openrouter_provider
from .__main__ import live, local, parser
from .engine import Settings, encode
from .experiment import experiment, worker
from .ml import ROOT, Model, Options

SESSION = "phase5"
STRATEGY = "croisement"
FOLDER = ROOT / SESSION / STRATEGY


def prepare(root, start):
    folder = root / SESSION / STRATEGY
    if (folder / "campagne.json").exists():
        return monitor.manifest(folder)
    if folder.exists() or folder.parent.is_symlink():
        raise ValueError(f"Dossier déjà utilisé · {folder}")
    cfg = Settings.load(Path("config.toml"))
    opts = Options.load(Path("ai.toml"))
    Model.load(root / "model.json")
    folder.mkdir(parents=True)
    for src, name in [(Path("config.toml"), "risque.toml"), (Path("ai.toml"), "ai.toml"),
                      (root / "model.json", "model.json")]:
        shutil.copyfile(src, folder / name)
    if (root / feeds.MARKER).exists() and opts.provider == "openrouter":
        shutil.copyfile(root / feeds.MARKER, folder / feeds.MARKER)
    with experiment(cfg, opts, STRATEGY, root=root, session=SESSION, campaign=True):
        pass
    plan = dict(start=start, end=start + 30 * monitor.DAY)
    monitor.write(folder / "campagne.json", encode(plan))
    return plan


def watch(folder, plan, config, options, done):
    with closing(monitor.open_log(folder)) as db:
        while not done.is_set():
            now = int(time.time())
            if now >= monitor.end_time(folder, plan):
                return
            try:
                fresh, healthy, issues = monitor.inspect(folder, now, config, options, plan["start"])
            except (sqlite3.Error, OSError, ValueError) as exc:
                fresh, healthy, issues = False, False, [f"Contrôle impossible · {exc}"]
            monitor.record(db, plan, now, fresh, healthy, issues)
            monitor.publish(folder, db, plan, now)
            done.wait(max(1, monitor.INTERVAL - time.time() % monitor.INTERVAL))


def supervise():
    plan = monitor.manifest(FOLDER)
    if int(time.time()) >= monitor.end_time(FOLDER, plan):
        if (FOLDER / "bilans" / "final.md").is_file():
            return
        with closing(monitor.open_log(FOLDER)) as db:
            monitor.publish(FOLDER, db, plan, int(time.time()), force=True)
        return
    config = Settings.load(FOLDER / "risque.toml")
    options = Options.load(FOLDER / "ai.toml")
    args = parser().parse_args(["ai-run", "--strategy", STRATEGY, "--session", SESSION])
    done = Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    with experiment(config, options, STRATEGY, session=SESSION, campaign=True) as group, \
            ThreadPoolExecutor(max_workers=1) as pool:
        watcher = pool.submit(watch, FOLDER, plan, config, group.options, done)

        def should_stop():
            return (done.is_set() or watcher.done() or time.time() >= monitor.end_time(FOLDER, plan))

        try:
            with worker(ROOT / "news.sqlite3", group.options):
                try:
                    live(group, args, should_stop=should_stop)
                finally:
                    done.set()
        finally:
            done.set()
            watcher.result()
            with closing(monitor.open_log(FOLDER)) as db:
                monitor.publish(FOLDER, db, plan, int(time.time()), force=True)
    if time.time() < monitor.end_time(FOLDER, plan):
        raise SystemExit("Interruption avant échéance, reprise au redémarrage du service.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("run", "status", "stop"))
    action = cli.parse_args().action
    if action == "run":
        if not (FOLDER / "campagne.json").exists() and not openrouter_provider.api_key():
            raise ValueError("Configurer OpenRouter avant le premier démarrage")
        prepare(ROOT, int(time.time()))
        supervise()
        print("Campagne terminée · conteneur en attente d’arrêt", flush=True)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        signal.signal(signal.SIGINT, signal.default_int_handler)
        Event().wait()
    else:
        info = monitor.status(FOLDER, int(time.time()))
        if not info:
            raise ValueError("Aucune campagne installée")
        if action == "stop":
            monitor.request_stop(FOLDER)
            print("Arrêt définitif demandé.")
        else:
            print(info["state"], "·", local(info["start"]), "→", local(info["until"]))
            print("Dernier contrôle ·", local(info["checked"]) if info["checked"] else "en attente")
            print(json.dumps(info["issues"], ensure_ascii=False))
            print("Bilans ·", FOLDER / "bilans")


if __name__ == "__main__":
    main()
