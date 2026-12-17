"""Cinq portefeuilles fictifs, un même flux. Aucune inférence LLM sur le fil des cours."""

import fcntl
import json
import sqlite3
import time
from contextlib import ExitStack, closing, contextmanager
from dataclasses import asdict
from hashlib import sha256
from threading import Event, Thread

from . import feeds, news
from .engine import PAIRS, Simulator, encode
from .timeutils import iso
from .ml import ROOT, Model, decide
from .strategy import actionable

VARIANTS = ("référence", "direction", "coûts", "actualités", "complet")


def closed_trades(events):
    entries = {}
    trades = {}
    for ts, pair, side, _, qty, price, fee, *_ in events:
        amount = float(qty) * float(price)
        if side == "achat":
            entries[pair] = ts, amount + float(fee)
        elif side == "vente":
            start, paid = entries.pop(pair)
            trades[start, pair] = amount - float(fee) - paid
    return trades


def filter_orders(variant, signals, positions, scores, alerts):
    orders = actionable(signals, positions)
    audit = {}
    for pair in scores:
        action = orders.get(pair)
        reason = ""
        if action == "achat":
            if variant in ("actualités", "complet"):
                reason = news.veto(alerts, pair)
            if not reason and not scores[pair].accepts(variant):
                reason = "probabilité" if variant == "direction" else "marge après coûts"
            if reason:
                del orders[pair]
        score = scores[pair]
        audit[pair] = dict(signal=signals.get(pair), proposed=action, blocked=reason,
                           probability=score.probability, edge_pct=score.edge_pct,
                           cost_pass=score.allow, forwarded=orders.get(pair))
    return orders, audit


class Experiment:
    def __init__(self, sims, feed_db, options, strategy, model, folder=None):
        self.sims = sims
        self.feed_db = feed_db
        self.options = options
        self.strategy = strategy
        self.model = model
        self.cfg = sims["référence"].cfg
        self.folder = folder
        self.last_quote = 0
        self.universe = getattr(sims['référence'], 'universe', None)

    @property
    def state(self):
        # Après une interruption au milieu d'une décision, seules les bases en retard rejouent.
        hours = [sim.state["last_hour"] for sim in self.sims.values()]
        return {"last_hour": min(hours) if None not in hours else None}

    def update(self, now, quotes, rules, points, *, hour=None, source=None):
        if self.folder and now - self.last_quote >= 3:
            self.last_quote = now
            try:
                tmp = self.folder / "quotes.tmp"
                tmp.write_text(encode({p: asdict(q) for p, q in quotes.items()}))
                tmp.replace(self.folder / "quotes.json")
            except OSError as error:
                print(f"Affichage des cotations indisponible · {error}", flush=True)
        pairs = self.universe or PAIRS
        eligible = [p for p in pairs if p in points and p in quotes and quotes[p].fresh(now, self.cfg)
                    and p in rules and rules[p].online] if hour is not None else []
        ready = (hour is not None and hour >= self.model.cutoff and bool(eligible)
                 and (bool(self.universe) or len(eligible) == len(pairs)))
        if ready:
            scores = {p: decide(self.model, p, points[p], hour, quotes[p], self.cfg,
                                self.options.margin) for p in eligible}
            if self.universe:
                eligible.sort(key=lambda p: (-scores[p].edge_pct, p))
            signals = {p: points[p].signal(self.strategy) for p in eligible}
            try:
                alerts = news.snapshot(self.feed_db, self.options, now, universe=self.universe)
            except (sqlite3.Error, ValueError, TypeError):
                alerts = None
            print(f"IA · {self.strategy} · " + " · ".join(
                f"{p} {signals[p] or 'attente'} P(hausse) {s.probability:.1%} "
                f"marge {s.edge_pct:+.2f} %" for p, s in scores.items()), flush=True)
            print("Actualités · " + ("indisponibles" if alerts is None
                                    else f"{len(alerts)} titres négatifs récents"), flush=True)
        events = []
        paused = ready and self.folder and (self.folder / "pause").exists()
        for name, sim in self.sims.items():
            orders, audit = {}, None
            if ready and sim.state["last_hour"] != hour:
                orders, audit = filter_orders(name, signals, sim.state["positions"], scores, alerts)
                for pair, row in audit.items():
                    row["ml"] = self.model.version
                    if name in ("actualités","complet"):
                        row["alerts"] = None if alerts is None else [
                            k for k, assets in alerts.items() if "MARKET" in assets or pair.split("/")[0] in assets]
                if self.universe:
                    for p in self.universe.keys() - scores.keys():
                        audit[p] = dict(signal=None, proposed=None, blocked="", forwarded=None,
                                        probability=None, edge_pct=None, cost_pass=False,
                                        unavailable=True)
                if paused:
                    for pair, side in list(orders.items()):
                        if side == "achat":
                            del orders[pair]
                            audit[pair].update(blocked="pause manuelle", forwarded=None)
            events.extend(sim.update(now, quotes, rules, orders, hour=hour if ready else None,
                                     source=f"{self.strategy}/{name}", audit=audit))
        return events

    def summary(self):
        gains = {}
        ref = self.sims["référence"].db
        entries = [r[1:] for r in ref.execute("SELECT * FROM journal ORDER BY id")]
        for (ts, pair), profit in closed_trades(entries).items():
            gains[ts // 3600 * 3600, pair] = profit
        print("SIMULATION · " + self.strategy + " · " + self.cfg.profile)
        if self.state["last_hour"] is not None:
            print("Dernière heure évaluée ·", iso(self.state["last_hour"]))
        for name, sim in self.sims.items():
            s = sim.read()
            n = sim.db.execute("SELECT COUNT(*) FROM journal WHERE action='vente'").fetchone()[0]
            peak, worst = self.cfg.capital, 0
            blocked, missing = [], []
            for hour, equity, detail in sim.db.execute(
                    "SELECT hour,equity,detail FROM decisions ORDER BY hour"):
                value = float(equity)
                peak = max(float(peak), value)
                worst = min(worst, (value / peak - 1) * 100)
                for pair, row in json.loads(detail).items():
                    if row["blocked"]:
                        blocked.append(row["blocked"])
                        if (hour, pair) in gains:
                            missing.append(gains[hour, pair])
            net = (s["equity"] / self.cfg.capital - 1) * 100
            currency = next(iter(self.universe or PAIRS)).split("/")[1]
            print(f"{name:12} · {s['equity']:.2f} {currency} ({net:+.2f} %) · frais {s['fees']:.2f} {currency} · "
                  f"recul horaire {worst:.2f} % · {n} ventes · {len(blocked)} achats bloqués · "
                  f"{sum(x>0 for x in missing)} gains manqués / {sum(x<0 for x in missing)} pertes évitées")
        health = news.snapshot(self.feed_db, self.options, int(time.time()))
        print("Filtre actualités · " + ("indisponible" if health is None else "à jour"))


@contextmanager
def experiment(config, options, strategy, *, status=False, root=ROOT, session="suivi", campaign=False, universe=None):
    folder = root / session / strategy
    reserved = (folder / "campagne.json").exists()
    if reserved and not (campaign or status):
        raise ValueError("Session réservée au suivi automatique")
    model = Model.load((folder if reserved or campaign or universe else root) / "model.json")
    if status and not all((folder / f"{n}.sqlite3").exists() for n in VARIANTS):
        raise ValueError("Aucune comparaison lancée pour cette stratégie")
    folder.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        if not status:
            lock = stack.enter_context((folder / "suivi.lock").open("a"))
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Comparaison déjà active") from None
        identity = [asdict(model), options.identity(), strategy]
        if universe:
            identity.append(universe)
        fingerprint = sha256(encode(identity).encode()).hexdigest()
        if not status and not (folder / "ai.toml").exists() and not (folder / "référence.sqlite3").exists():
            options.save(folder / "ai.toml")
        sims = {}
        for name in VARIANTS:
            db = stack.enter_context(closing(sqlite3.connect(folder / f"{name}.sqlite3")))
            db.execute("PRAGMA journal_mode=WAL")
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS experiment (id INTEGER PRIMARY KEY, key TEXT)")
                db.execute("INSERT OR IGNORE INTO experiment VALUES (1,?)", (fingerprint,))
                if db.execute("SELECT key FROM experiment WHERE id=1").fetchone()[0] != fingerprint:
                    raise ValueError("Modèle ou options modifiés. Choisir une autre --session.")
            sims[name] = Simulator(db, config, track_days=campaign, universe=universe)
        feed_path = root / "news.sqlite3"
        if universe and not feed_path.exists() and not status:
            with closing(news.open_db(feed_path)):
                pass
        feed_db = stack.enter_context(closing(
            sqlite3.connect(feed_path.resolve().as_uri() + "?mode=ro", uri=True)
            if universe else news.open_db(feed_path)))
        # Le profil de collecte daté est indépendant des paramètres d'origine des portefeuilles.
        effective = feeds.effective(options, folder)
        yield Experiment(sims, feed_db, effective, strategy, model, folder)


@contextmanager
def worker(path, options):
    stop = Event()

    def loop():
        while not stop.is_set():
            try:
                news.collect(path, options, stop)
            except (*news.ERRORS, sqlite3.Error) as error:
                print(f"Actualités · {error}", flush=True)
            stop.wait(options.poll)

    thread = Thread(target=loop, name="actualites")
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
