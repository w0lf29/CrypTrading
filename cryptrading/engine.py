"""Moteur de simulation sans accès réseau. Tous les prix et soldes sont décimaux."""

import json
import sqlite3
import tomllib
from dataclasses import asdict, dataclass
from datetime import datetime, UTC
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP
from pathlib import Path

PAIRS = {"BTC/EUR": "XBTEUR", "ETH/EUR": "ETHEUR"}
PROFILES = {
    # Budget par achat, exposition, perte du jour, recul depuis le sommet
    "prudent": ("0.25", "20", "1", "5"),
    "modere": ("0.5", "40", "2", "8"),
    "dynamique": ("1", "60", "3", "12"),
}


class ClockRegression(RuntimeError):
    """Un rejeu ancien ne doit pas modifier un portefeuille plus récent."""


@dataclass(frozen=True)
class Settings:
    capital: D
    profile: str
    stop_pct: D
    fee_pct: D
    slippage_pct: D
    max_spread_pct: D
    max_age_seconds: D
    max_eur: D
    asset_pct: D
    trade_pct: D
    total_risk_pct: D
    exposure_pct: D
    daily_pct: D
    drawdown_pct: D

    @classmethod
    def load(cls, path: Path):
        with path.open("rb") as f:
            values = tomllib.load(f, parse_float=D)
        profile = values.pop("profile")
        if not isinstance(profile, str) or profile not in PROFILES:
            raise ValueError(f"Profil inconnu : {profile}")
        trade, exposure, daily, drawdown = map(D, PROFILES[profile])
        limits = values.pop("limits")
        defaults = dict(trade_pct=trade, exposure_pct=exposure, daily_pct=daily,
                        drawdown_pct=drawdown, total_risk_pct=None)
        if limits.keys() - (defaults.keys() | {"max_eur", "asset_pct"}):
            raise ValueError("Limite inconnue")
        if values.keys() & (defaults.keys() | {"max_eur", "asset_pct"}):
            raise ValueError("Placer toutes les limites dans [limits]")
        values.update(defaults | limits)
        if values["total_risk_pct"] is None:
            values["total_risk_pct"] = 2 * D(str(values["trade_pct"]))
        for key, value in values.items():
            if type(value) not in (int, D) or not D(value).is_finite():
                raise ValueError(f"Nombre attendu pour {key}")
            if value < 0 or (value == 0 and key not in {"fee_pct", "slippage_pct"}):
                raise ValueError(f"Valeur invalide pour {key}")
            if key.endswith("_pct") and value > 100:
                raise ValueError(f"Pourcentage invalide pour {key}")
            values[key] = D(value)
        if max(values[k] for k in ("fee_pct", "slippage_pct", "stop_pct")) >= 100:
            raise ValueError("Frais, glissement et stop doivent être inférieurs à 100 %")
        return cls(profile=profile, **values)


@dataclass(frozen=True)
class Market:
    min_qty: D
    min_cost: D
    step: D
    tick: D
    online: bool = True

    def __post_init__(self):
        if not all(v.is_finite() and v > 0 for v in
                   (self.min_qty, self.min_cost, self.step, self.tick)):
            raise ValueError("Contraintes de marché incorrectes")


@dataclass(frozen=True)
class Quote:
    bid: D
    ask: D
    timestamp: int

    def fresh(self, now, settings):
        return (self.bid.is_finite() and self.ask.is_finite()
                and 0 < self.bid <= self.ask
                and -2 <= now - self.timestamp <= settings.max_age_seconds)


def multiple(value, unit, rounding=ROUND_DOWN):
    return (value / unit).to_integral_value(rounding=rounding) * unit


def encode(value):
    return json.dumps(value, default=str, sort_keys=True, ensure_ascii=False)


SCHEMA = """
CREATE TABLE IF NOT EXISTS portfolio (
    id INTEGER PRIMARY KEY CHECK(id=1), settings TEXT NOT NULL, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY, ts INTEGER, pair TEXT, action TEXT, reason TEXT,
    qty TEXT, price TEXT, fee TEXT, cash TEXT, stop TEXT, source TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
    hour INTEGER PRIMARY KEY, ts INTEGER, source TEXT, equity TEXT, detail TEXT
);
"""


class Simulator:
    """Une transaction SQLite par observation. L'état et le journal changent ensemble."""

    def __init__(self, db: sqlite3.Connection, settings: Settings, *, track_days=False, universe=None):
        self.universe = universe
        self.db = db
        self.cfg = settings
        self.fee = settings.fee_pct / 100
        self.slip = settings.slippage_pct / 100
        initial = dict(cash=settings.capital, peak=settings.capital,
                       equity=settings.capital, day_start=settings.capital,
                       day=None, daily=False, halted=False, positions={},
                       last_hour=None, ts=0, valued_at=0, fees=D(0))
        db.executescript(SCHEMA)
        self.track_days = track_days
        if track_days:
            db.execute("""CREATE TABLE IF NOT EXISTS daily_marks (
                day TEXT PRIMARY KEY, ts INTEGER, opening TEXT, equity TEXT,
                peak TEXT, drawdown TEXT, overall_drawdown TEXT, positions INTEGER)""")
        with db:
            db.execute("INSERT OR IGNORE INTO portfolio VALUES (1, ?, ?)",
                       (encode(asdict(settings)), encode(initial)))
        self.state = self.read()

    def read(self):
        config, raw = self.db.execute("SELECT settings, state FROM portfolio").fetchone()
        if config != encode(asdict(self.cfg)):
            raise ValueError("Configuration différente du portefeuille. Utiliser un autre --db.")
        state = json.loads(raw)
        for key in ("cash", "peak", "equity", "day_start", "fees"):
            state[key] = D(state[key])
        for pos in state["positions"].values():
            for key, value in pos.items():
                pos[key] = D(value)
        return state

    def log(self, pair, action, reason, qty=0, price=0, fee=0, stop=0):
        row = (self.state["ts"], pair, action, reason, str(qty), str(price),
               str(fee), str(self.state["cash"]), str(stop), self.source)
        self.db.execute("INSERT INTO journal VALUES (NULL,?,?,?,?,?,?,?,?,?,?)", row)
        self.events.append(row)

    def update(self, now, quotes, markets, orders=None, *, hour=None, source=None, audit=None):
        """Les signaux automatiques portent le début UTC de l'heure de décision."""
        self.events = []
        self.source = source or ("manuel" if hour is None else f"bougie-v1/{hour}")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            s = self.state = self.read()
            if now < s["ts"]:
                raise ClockRegression("Observation antérieure au dernier état du portefeuille")
            s["ts"] = now
            day = datetime.fromtimestamp(now, UTC).date().isoformat()
            if day != s["day"]:
                s.update(day=day, day_start=s["equity"], daily=False)
            pairs = self.universe or PAIRS
            fresh = {p: q for p, q in quotes.items()
                     if p in pairs and q.fresh(now, self.cfg)}
            tradable = {p for p in fresh if p in markets and markets[p].online}
            ready = bool(tradable) if self.universe else pairs.keys() <= tradable
            orders = dict(orders or {})
            if hour is not None:
                if hour != now // 3600 * 3600 or hour == s["last_hour"] or not ready:
                    orders.clear()
                    audit = None
                else:
                    s["last_hour"] = hour
            for pair, side in orders.items():
                if pair not in pairs or side not in ("achat", "vente"):
                    raise ValueError("Ordre fictif inconnu")
            # Les sorties restent prioritaires, même si l'autre paire est absente.
            for pair in pairs:
                pos = s["positions"].get(pair)
                requested = orders.get(pair) == "vente"
                if pair not in fresh or pair not in markets or not markets[pair].online:
                    if requested:
                        self.log(pair, "refus", "cotation indisponible")
                    continue
                stopped = pos and fresh[pair].bid <= pos["stop"]
                if pos and (stopped or requested):
                    self.sell(pair, fresh[pair], markets[pair], bool(stopped))
                    orders.pop(pair, None)
                elif requested:
                    self.log(pair, "refus", "aucune position")
            self.mark(fresh)
            # Pour les paniers, les signaux ont déjà été classés par marge nette.
            for pair in (orders if self.universe else pairs):
                if orders.get(pair) != "achat":
                    continue
                if not ready or pair not in tradable or not s["positions"].keys() <= tradable:
                    self.log(pair, "refus", "marché incomplet, fermé ou périmé")
                    continue
                self.buy(pair, fresh, markets[pair])
                self.mark(fresh)
            if hour is not None and audit is not None:
                self.db.execute("INSERT INTO decisions VALUES (?,?,?,?,?)",
                                (hour, now, self.source, str(s["equity"]), encode(audit)))
            changed = self.db.execute("UPDATE portfolio SET state=:raw WHERE state<>:raw",
                                      {"raw": encode(s)}).rowcount
            if changed and self.track_days and s["valued_at"] == now:
                self.mark_day()
        return self.events

    def mark_day(self):
        # Le bilan et la décision sont validés dans la même transaction, y compris à minuit.
        s = self.state
        row = self.db.execute("SELECT peak,drawdown,overall_drawdown FROM daily_marks WHERE day=?",
                              (s["day"],)).fetchone()
        peak, worst, overall = map(D, row) if row else (s["day_start"], D(0), D(0))
        value = s["equity"]
        peak = max(peak, value)
        worst = min(worst, (value / peak - 1) * 100) if peak else worst
        overall = min(overall, (value / s["peak"] - 1) * 100)
        self.db.execute("""INSERT OR REPLACE INTO daily_marks VALUES (?,?,?,?,?,?,?,?)""",
                        (s["day"], s["ts"], str(s["day_start"]), str(value), str(peak),
                         str(worst), str(overall), len(s["positions"])))

    def mark(self, quotes):
        s, c = self.state, self.cfg
        if not s["positions"].keys() <= quotes.keys():
            return  # conserver la dernière valorisation complète
        s["valued_at"] = s["ts"]
        s["equity"] = s["cash"] + sum(pos["qty"] * quotes[p].bid
                                      for p, pos in s["positions"].items())
        s["peak"] = max(s["peak"], s["equity"])
        if not s["daily"] and s["equity"] <= s["day_start"] * (1 - c.daily_pct / 100):
            s["daily"] = True
            self.log("", "pause", "perte journalière")
        if not s["halted"] and s["equity"] <= s["peak"] * (1 - c.drawdown_pct / 100):
            s["halted"] = True
            self.log("", "pause", "baisse depuis le sommet")

    def buy(self, pair, quotes, market):
        s, c, q = self.state, self.cfg, quotes[pair]
        if s["daily"] or s["halted"]:
            return self.log(pair, "refus", "achats suspendus")
        if pair in s["positions"]:
            return self.log(pair, "refus", "position déjà ouverte")
        if (q.ask - q.bid) * 100 > q.bid * c.max_spread_pct:
            return self.log(pair, "refus", "écart achat-vente excessif")

        price = multiple(q.ask * (1 + self.slip), market.tick, ROUND_UP)
        stop = multiple(price * (1 - c.stop_pct / 100), market.tick)
        exit_price = multiple(stop * (1 - self.slip), market.tick)
        if exit_price <= 0 or stop >= q.bid:
            return self.log(pair, "refus", "stop incompatible avec la cotation")
        cost = price * (1 + self.fee)
        loss = cost - exit_price * (1 - self.fee)
        exposure = sum(pos["qty"] * quotes[p].bid for p, pos in s["positions"].items())
        at_risk = sum(pos["risk"] for pos in s["positions"].values())
        equity = s["equity"]
        budget = min(equity * c.trade_pct / 100, equity * c.total_risk_pct / 100 - at_risk)
        available = min(s["cash"], equity * c.asset_pct / 100,
                        min(c.max_eur, equity * c.exposure_pct / 100) - exposure)
        qty = multiple(min(budget / loss, available / cost), market.step)
        if qty < market.min_qty or qty * exit_price < market.min_cost:
            return self.log(pair, "refus", "budget ou minimum de marché incompatible")
        fee = qty * price * self.fee
        s["cash"] -= qty * price + fee
        s["fees"] += fee
        s["positions"][pair] = dict(qty=qty, entry=price, stop=stop, risk=qty * loss)
        self.log(pair, "achat", "signal", qty, price, fee, stop)

    def sell(self, pair, quote, market, stopped):
        s = self.state
        pos = s["positions"].pop(pair)
        qty = pos["qty"]
        price = multiple(quote.bid * (1 - self.slip), market.tick)
        fee = qty * price * self.fee
        s["cash"] += qty * price - fee
        s["fees"] += fee
        self.log(pair, "vente", "stop" if stopped else "signal", qty, price, fee, pos["stop"])
