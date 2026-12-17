"""Campagne de simulation avec échéance modifiable."""

import argparse
import json
import os
import plistlib
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Event

from . import monitor, openrouter_provider
from .__main__ import live, local, parser
from .engine import Settings, encode
from .experiment import experiment, worker
from .ml import ROOT, Model, Options

SESSION = "phase5"
STRATEGY = "croisement"
FOLDER = ROOT / SESSION / STRATEGY
LABEL = "local.cryptrading.phase5"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
DOMAIN = f"gui/{os.getuid()}"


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


@contextmanager
def awake_on_ac():
    # L'assertion disparaît aussi si le processus principal est tué.
    if sys.platform != "darwin":
        yield
        return
    process = subprocess.Popen(["/usr/bin/caffeinate", "-s", "-w", str(os.getpid())])
    try:
        yield
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait()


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
            awake_on_ac(), ThreadPoolExecutor(max_workers=1) as pool:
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
        raise SystemExit("Interruption avant échéance, reprise prévue par launchd.")


def job():
    base = Path.cwd()
    return dict(Label=LABEL, WorkingDirectory=str(base),
                ProgramArguments=[sys.executable, "-u", "-m", "cryptrading.campaign", "supervise"],
                EnvironmentVariables={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
                RunAtLoad=True, KeepAlive={"SuccessfulExit": False}, ThrottleInterval=60,
                ExitTimeOut=115, ProcessType="Background",
                StandardOutPath=str(base / FOLDER / "suivi.log"),
                StandardErrorPath=str(base / FOLDER / "erreurs.log"))


def loaded():
    return subprocess.run(["/bin/launchctl", "print", f"{DOMAIN}/{LABEL}"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def manage(install):
    if sys.platform != "darwin" or Path.cwd() != Path(__file__).resolve().parents[1]:
        raise ValueError("Exécuter depuis le projet sur macOS.")
    if PLIST.is_symlink() or (PLIST.exists() and plistlib.loads(PLIST.read_bytes()) != job()):
        raise ValueError(f"Service différent déjà présent · {PLIST}")
    if not PLIST.exists() and loaded():
        raise ValueError("Identifiant launchd déjà utilisé.")
    if install:
        plan = prepare(ROOT, int(time.time()))
        if time.time() >= monitor.end_time(FOLDER, plan):
            raise ValueError("Campagne déjà close. Son échéance reste inchangée.")
        PLIST.parent.mkdir(exist_ok=True, parents=True)
        if not PLIST.exists():
            with PLIST.open("xb") as file:
                plistlib.dump(job(), file)
        if not loaded():
            subprocess.run(["/bin/launchctl", "bootstrap", DOMAIN, str(PLIST)], check=True)
        print("Simulation · fin prévue le", local(plan["end"]))
    elif PLIST.exists():
        if (FOLDER / "campagne.json").exists():
            monitor.request_stop(FOLDER)
        if loaded():
            subprocess.run(["/bin/launchctl", "bootout", f"{DOMAIN}/{LABEL}"], check=True)
        PLIST.unlink()
        if (FOLDER / "campagne.json").exists():
            supervise()
        print("Démarrage automatique retiré. Historiques conservés.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("install", "run", "homelab", "supervise", "status", "stop", "uninstall"))
    action = cli.parse_args().action
    if action in ("install", "uninstall"):
        manage(action == "install")
    elif action in ("run", "homelab"):
        if action == "homelab":
            config = FOLDER / "ai.toml" if (FOLDER / "campagne.json").exists() else Path("ai.toml")
            if Options.load(config).provider != "openrouter":
                raise ValueError("Le homelab nécessite une campagne OpenRouter indépendante")
            if not (FOLDER / "campagne.json").exists() and not openrouter_provider.api_key():
                raise ValueError("Configurer le secret OpenRouter avant le premier démarrage")
        prepare(ROOT, int(time.time()))
        supervise()
        if action == "homelab":
            # Éviter les relances de Docker après clôture avec restart: unless-stopped.
            print("Campagne terminée · conteneur en attente d’arrêt", flush=True)
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            signal.signal(signal.SIGINT, signal.default_int_handler)
            Event().wait()
    elif action == "supervise":
        supervise()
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
