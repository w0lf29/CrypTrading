"""Interface de simulation. Aucun envoi d'ordre à Kraken."""

import argparse
import fcntl
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D, DecimalException
from pathlib import Path
from zoneinfo import ZoneInfo

from websockets.exceptions import WebSocketException

from . import kraken
from .engine import ClockRegression, Market, PAIRS, Quote, Settings, Simulator
from .strategy import STRATEGIES, actionable

HISTORY = Path("data/history")
PARIS = ZoneInfo("Europe/Paris")
ERRORS = (OSError, ValueError, KeyError, WebSocketException, DecimalException)


def local(ts):
    return datetime.fromtimestamp(ts, PARIS).strftime("%d/%m/%Y %H:%M:%S %Z")


def show_events(events):
    for ts, pair, action, reason, qty, price, fee, cash, stop, source in events:
        currency = pair.partition("/")[2]
        trade = (f" · {qty} à {price} {currency} · frais {D(fee):.4f} {currency} · stop {stop} {currency}"
                 if action in ("achat", "vente") else "")
        print(f"{local(ts)}  {pair} {action.upper()} · {reason}{trade} · {source}", flush=True)


def summary(sim):
    s = sim.state
    label = "suspension permanente" if s["halted"] else (
        "pause journalière" if s["daily"] else "actif")
    print(f"SIMULATION · {sim.cfg.profile} · {label} · "
          f"liquidités {s['cash']:.2f} € · valeur {s['equity']:.2f} € · "
          f"résultat {s['equity'] - sim.cfg.capital:+.2f} € · frais {s['fees']:.4f} €")
    if s.get("valued_at") and s["valued_at"] != s["ts"]:
        print("Cotations incomplètes · dernière valorisation", local(s["valued_at"]))
    for pair, pos in s["positions"].items():
        print(f"  {pair} · {pos['qty']} unités · entrée {pos['entry']} € · "
              f"stop {pos['stop']} € · risque initial {pos['risk']:.2f} €")


def replay(sim, path):
    with path.open(encoding="utf-8") as file:
        header = json.loads(next(file), parse_float=D)
        markets = {p: Market(*map(D, spec)) for p, spec in header["markets"].items()}
        for line in file:
            item = json.loads(line, parse_float=D)
            now = item["ts"]
            quotes = {p: Quote(D(q[0]), D(q[1]), item.get("quote_ts", now))
                      for p, q in item["quotes"].items()}
            show_events(sim.update(now, quotes, markets, item.get("orders")))
    summary(sim)


def refresh(auto, hour, rules, strategy, *, features=False):
    if rules is None:
        rules = kraken.markets()
    if features:
        return rules, kraken.hourly_features(HISTORY, hour)
    orders = kraken.hourly_signals(HISTORY, hour, strategy) if auto else {}
    return rules, orders


def live(sim, args, *, should_stop=None):
    print("SIMULATION UNIQUEMENT · Kraken public · Ctrl+C pour arrêter", flush=True)
    manual = {}
    if args.buy or args.sell:
        manual[args.buy or args.sell] = "achat" if args.buy else "vente"
    deadline = time.monotonic() + args.seconds if args.seconds else None
    received = False
    next_print = 0
    retry = 2
    with ThreadPoolExecutor(max_workers=1) as worker:
        while deadline is None or time.monotonic() < deadline:
            if should_stop and should_stop():
                return
            try:
                rules = kraken.markets()
                initial_hour = int(time.time()) // 3600 * 3600
                loaded_hour = None if args.auto else initial_hour
                pending = None
                orders = {}
                attempt_after = 0
                with closing(kraken.stream(deadline)) as feed:
                    for quotes in feed:
                        if should_stop and should_stop():
                            return
                        now = int(time.time())
                        hour = now // 3600 * 3600
                        if pending is not None and pending.done():
                            try:
                                rules, orders = pending.result()
                                loaded_hour = requested_hour
                            except ERRORS as exc:
                                print(f"Actualisation impossible · {exc}", file=sys.stderr)
                                attempt_after = now + 30
                            pending = None
                        if pending is None and loaded_hour != hour and now >= attempt_after:
                            requested_hour = hour
                            pending = worker.submit(refresh, args.auto, hour,
                                                    rules if initial_hour == hour else None,
                                                    args.strategy, features=args.command == "ai-run")
                        ready = all(p in quotes and quotes[p].fresh(now, sim.cfg) for p in PAIRS)
                        if not quotes:
                            continue
                        action = {}
                        signal_hour = None
                        if manual and (ready or (args.sell in quotes
                                       and quotes[args.sell].fresh(now, sim.cfg))):
                            action, manual = manual, {}
                        elif (args.auto and loaded_hour == hour
                              and sim.state["last_hour"] != hour):
                            action, signal_hour = orders, hour
                        source = None
                        if args.command == "run" and signal_hour is not None and args.strategy != "demo":
                            action = actionable(action, sim.state["positions"])
                            source = f"{args.strategy}-v1/{hour}"
                        if should_stop and should_stop():
                            return
                        events = sim.update(now, quotes, rules, action, hour=signal_hour, source=source)
                        show_events(events)
                        if events or (ready and not received) or time.monotonic() >= next_print:
                            print(local(now), " · ".join(
                                f"{p} {quotes[p].bid} / {quotes[p].ask} €"
                                if p in quotes and quotes[p].fresh(now, sim.cfg)
                                else f"{p} indisponible" for p in PAIRS), flush=True)
                            next_print = time.monotonic() + 10
                        if ready:
                            received = True
                            retry = 2
            except ERRORS as exc:
                print(f"Flux interrompu · {exc} · reconnexion dans {retry} s",
                      file=sys.stderr, flush=True)
                delay = min(retry, max(0, deadline - time.monotonic())) if deadline else retry
                while delay > 0:
                    if should_stop and should_stop():
                        return
                    time.sleep(min(delay, 1))
                    delay -= 1
                retry = min(60, retry * 2)
    if (not received and not args.sell) or manual:
        raise ValueError("Aucune cotation complète et fraîche reçue dans le délai")
    if args.auto and sim.state["last_hour"] is None:
        raise ValueError("Aucun signal horaire évalué dans le délai")


def parser():
    cli = argparse.ArgumentParser(prog="python -m cryptrading",
                                  description="CrypTrading · portefeuille fictif en EUR")
    cli.add_argument("--config", type=Path, default=Path("config.toml"))
    cli.add_argument("--db", type=Path, default=Path("data/paper.sqlite3"))
    cli.add_argument("--ai-config", type=Path, default=Path("ai.toml"))
    commands = cli.add_subparsers(dest="command", required=True)
    dashboard = commands.add_parser("dashboard", help="Ouvrir le serveur du tableau de bord local")
    dashboard.add_argument("--port", type=int, default=8765)
    dashboard.add_argument("--container", action="store_true", help="Écoute interne Docker")
    dashboard.add_argument("--tailscale", action="store_true",
                           help="Autoriser aussi les appareils du même compte Tailscale")
    commands.add_parser("history", help="Actualiser les archives Parquet 1 h et 4 h")
    csv = commands.add_parser("import-csv", help="Ajouter un CSV Kraken OHLCVT sans en-tête")
    csv.add_argument("pair", choices=PAIRS)
    csv.add_argument("interval", type=int, choices=[60, 240])
    csv.add_argument("file", type=Path)
    demo = commands.add_parser("replay", help="Rejouer un scénario hors ligne en mémoire")
    demo.add_argument("file", type=Path, nargs="?", default=Path("examples/demo.jsonl"))
    commands.add_parser("status", help="Afficher les derniers événements et le portefeuille")
    run = commands.add_parser("run", help="Suivre les cotations publiques et surveiller les stops")
    run.add_argument("--seconds", type=int, help="Durée maximale souhaitée")
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--auto", action="store_true", help="Activer les signaux horaires fictifs")
    run.add_argument("--strategy", choices=("demo", *STRATEGIES), default="demo")
    mode.add_argument("--buy", choices=PAIRS, help="Simuler un achat au premier cours frais")
    mode.add_argument("--sell", choices=PAIRS, help="Simuler une vente au premier cours frais")
    bt = commands.add_parser("backtest", help="Comparer les stratégies sur les archives horaires")
    bt.add_argument("--plan", type=Path, default=Path("backtest.toml"))
    bt.add_argument("--history", type=Path, default=Path("data/archive"))
    bt.add_argument("--output", type=Path, default=Path("data/backtests"))
    bt.add_argument("--final", action="store_true", help="Inclure la période finale réservée")
    for name, help_text in (("ai-train", "Entraîner le modèle local"),
                            ("ai-backtest", "Comparer les filtres statistiques hors ligne")):
        ai = commands.add_parser(name, help=help_text)
        ai.add_argument("--plan", type=Path, default=Path("backtest.toml"))
    titles = commands.add_parser("ai-news", help="Collecter et classer les titres")
    titles.add_argument("--provider", choices=("ollama", "openai", "openrouter"))
    for name, help_text in (("ai-run", "Comparer cinq portefeuilles fictifs en direct"),
                            ("ai-status", "Afficher le bilan des cinq variantes")):
        ai = commands.add_parser(name, help=help_text)
        ai.add_argument("--strategy", choices=STRATEGIES, default="cassure")
        ai.add_argument("--session", default="suivi", type=session_name)
        if name == "ai-run":
            ai.add_argument("--provider", choices=("ollama", "openai", "openrouter"))
            ai.set_defaults(buy=None, sell=None, auto=True)
            ai.add_argument("--seconds", type=int)
    return cli


def session_name(value):
    if not value or not all(c.isalnum() or c in "_-" for c in value):
        raise argparse.ArgumentTypeError("Nom de session invalide")
    return value


def ai_command(args, config):
    from .backtest import Plan
    from .evaluation import evaluate_ai, train
    from .experiment import experiment, worker
    from .ml import ROOT, Options
    from .news import collect

    provider = getattr(args, "provider", None)
    if args.command in ("ai-run", "ai-status"):
        saved = ROOT / args.session / args.strategy / "ai.toml"
        if saved.is_file():
            args.ai_config = saved
    options = Options.load(args.ai_config, provider)
    if args.command == "ai-train":
        return train(Plan.load(args.plan))
    if args.command == "ai-backtest":
        return evaluate_ai(config, options, Plan.load(args.plan))
    if args.command == "ai-news":
        return collect(ROOT / "news.sqlite3", options)
    status = args.command == "ai-status"
    from . import multi, monitor
    folder = ROOT / args.session / args.strategy
    codes = multi.universe(folder) if (folder / "selection.json").is_file() else None
    with experiment(config, options, args.strategy, status=status, session=args.session, universe=codes) as group:
        if not status:
            def expired():
                return monitor.manual_expired(folder, time.time())
            if expired():
                raise ValueError("Durée écoulée. Modifie la durée avant de relancer le suivi.")
            try:
                with worker(ROOT / "news.sqlite3", group.options):
                    if codes:
                        multi.follow(group, folder, codes, should_stop=expired)
                    else:
                        live(group, args, should_stop=expired)
            except KeyboardInterrupt:
                print("\nSuivi arrêté. Les stops fictifs sont inactifs hors connexion.")
        group.summary()


def main():
    args = parser().parse_args()
    if args.command == "dashboard":
        from .dashboard import serve
        return serve(args.port, args.config, args.ai_config, tailscale=args.tailscale, container=args.container)
    if args.command == "history":
        return kraken.history(HISTORY)
    if args.command == "import-csv":
        count, gaps = kraken.import_csv(HISTORY, args.file, args.pair, args.interval, int(time.time()))
        print(f"{count} bougies · {gaps} périodes manquantes")
        return
    config = Settings.load(args.config)
    if args.command in ("run", "ai-run") and args.seconds is not None and args.seconds <= 0:
        raise ValueError("Durée attendue en secondes positives")
    if args.command.startswith("ai-"):
        return ai_command(args, config)
    if args.command == "backtest":
        from .backtest import run
        return run(config, args)
    if args.command == "run" and args.strategy != "demo" and not args.auto:
        raise ValueError("Une stratégie nécessite --auto")
    if args.command == "replay":
        with closing(sqlite3.connect(":memory:")) as db:
            return replay(Simulator(db, config), args.file)
    if args.command == "status" and not args.db.exists():
        raise ValueError("Aucun portefeuille. Démarrer avec run.")
    args.db.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(args.db)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        sim = Simulator(db, config)
        if args.command == "status":
            rows = db.execute("SELECT * FROM journal ORDER BY id DESC LIMIT 10").fetchall()
            show_events(row[1:] for row in reversed(rows))
            if sim.state["ts"]:
                print("Dernière observation", local(sim.state["ts"]))
        else:
            with args.db.with_suffix(args.db.suffix + ".lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise ValueError("Un suivi utilise déjà ce portefeuille") from None
                try:
                    live(sim, args)
                except KeyboardInterrupt:
                    print("\nSuivi arrêté. Les stops fictifs sont inactifs hors connexion.")
                    sim.state = sim.read()
        summary(sim)


if __name__ == "__main__":
    try:
        main()
    except (*ERRORS, ClockRegression, sqlite3.Error, TypeError, StopIteration) as error:
        sys.exit(f"Erreur · {error}")
