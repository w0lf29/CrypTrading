"""Rejeu chronologique de deux marchés. Chaque simulation possède sa propre base en mémoire."""

import csv
import json
import sqlite3
import tomllib
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal as D

import pyarrow.parquet as pq

from .engine import Market, PAIRS, Quote, Simulator
from .report import report
from .strategy import HOUR, LOOKBACK, STRATEGIES, actionable, indicators

DAY = 24 * HOUR
HOLD = "conservation"
CASH = "euros"


def stamp(day):
    if type(day) is not date:
        raise ValueError("Dates TOML attendues au format AAAA-MM-JJ")
    return (day - date(1970, 1, 1)).days * DAY


def iso(ts):
    return datetime.fromtimestamp(ts, UTC).isoformat()


@dataclass(frozen=True)
class Plan:
    start: int
    split: int
    end: int
    spread: D
    stress: D
    rules: dict

    @classmethod
    def load(cls, path):
        with path.open("rb") as file:
            cfg = tomllib.load(file, parse_float=D)
        start, split, end = (stamp(cfg[k]) for k in ("start", "split", "end"))
        spread, stress = D(cfg["spread_pct"]), D(cfg["stress_factor"])
        if not start < split < end or end > int(datetime.now(UTC).timestamp()):
            raise ValueError("Périodes non chronologiques ou non clôturées")
        if not (spread.is_finite() and stress.is_finite() and stress > 1
                and 0 <= spread * stress < 100):
            raise ValueError("Écart ou multiplicateur de coûts invalide")
        rules = {}
        for pair in PAIRS:
            qty, cost, step, tick = cfg["markets"][pair]
            rules[pair] = Market(D(qty), D(cost), D(step), D(tick))
        return cls(start, split, end, spread, stress, rules)


@dataclass(frozen=True)
class Frame:
    ts: int
    bars: dict
    features: dict


def frames(root, start, end):
    """Lire uniquement la période demandée et les heures de préchauffage."""
    series = {}
    for pair, code in PAIRS.items():
        path = root / f"{code}_60.parquet"
        if not path.exists():
            raise ValueError(f"{path} absent. Lancer python -m scripts.kraken_archive")
        data = pq.read_table(path, columns=["timestamp", "open", "high", "low", "close"],
                             filters=[("timestamp", ">=", start - LOOKBACK * HOUR),
                                      ("timestamp", "<", end)])
        bars = {}
        for row in data.to_pylist():
            t = row["timestamp"]
            if (t % HOUR or t in bars or not 0 < row["low"] <= min(row["open"], row["close"])
                    <= max(row["open"], row["close"]) <= row["high"]):
                raise ValueError(f"Bougie incorrecte ou doublon · {pair} · {iso(t)}")
            bars[t] = row
        if start not in bars or end - HOUR not in bars:
            raise ValueError(f"Bornes absentes pour {pair}, vérifier backtest.toml")
        series[pair] = bars

    history = {p: [] for p in PAIRS}
    result = []
    missing = 0
    for ts in range(start - LOOKBACK * HOUR, end, HOUR):
        bars = {p: s[ts] for p, s in series.items() if ts in s}
        if ts >= start:
            missing = missing + 1 if len(bars) != len(PAIRS) else 0
            if missing > 6:
                raise ValueError(f"Interruption de plus de six heures · {iso(ts)}")
            ready = all(len(h) == LOOKBACK for h in history.values())
            if ts == start and not ready:
                raise ValueError("Historique insuffisant avant le début de la période")
            features = {p: indicators(h, ts) for p, h in history.items()} if ready else {}
            result.append(Frame(ts, bars, features))
        # La bougie de ts ne participe qu'aux décisions des heures suivantes.
        for pair, window in history.items():
            if pair not in bars:
                window.clear()
            else:
                window.append(bars[pair])
                if len(window) > LOOKBACK:
                    window.pop(0)
    return result


def quotes(frame, field, spread):
    half = spread / 200
    ts = frame.ts if field == "open" else frame.ts + HOUR - 1
    return {p: Quote(bar[field] * (1 - half), bar[field] * (1 + half), ts)
            for p, bar in frame.bars.items()}


def intrabar(sim, frame, rules, spread):
    """Si le plus bas franchit le stop, le seuil est le bid avant glissement.

    Une ouverture sous le seuil a déjà entraîné une vente au prix d'ouverture.
    L'instant effectif intra-horaire est inconnu, on comptabilise en fin de barre.
    """
    touched = {}
    for p, pos in sim.state["positions"].items():
        if p in frame.bars and frame.bars[p]["low"] * (1 - spread / 200) <= pos["stop"]:
            touched[p] = Quote(pos["stop"], pos["stop"], frame.ts + HOUR - 1)
    if touched:
        sim.update(frame.ts + HOUR - 1, touched, rules, source="stop-intrahoraire")


@dataclass
class Result:
    name: str
    curve: list
    weights: list
    events: list


def simulate(data, settings, rules, spread, name, *, entry_filter=None):
    """Achat-conservation et stratégies partagent les mêmes coûts et tailles initiales."""
    if name == CASH:
        return Result(name, [settings.capital] * len(data), [D(0)] * len(data), [])
    if name not in (HOLD, *STRATEGIES):
        raise ValueError(f"Stratégie inconnue · {name}")
    curve, weights = [], []
    with closing(sqlite3.connect(":memory:")) as db:
        sim = Simulator(db, settings)
        for i, frame in enumerate(data):
            opening = quotes(frame, "open", spread)
            closing_quotes = quotes(frame, "close", spread)
            if name == HOLD:
                if i == 0:
                    sim.update(frame.ts, opening, rules, {p: "achat" for p in PAIRS},
                               source=HOLD)
                    if len(sim.state["positions"]) != len(PAIRS):
                        raise ValueError("Capital ou limites incompatibles avec le panier témoin")
            else:
                signals = {p: f.signal(name) for p, f in frame.features.items()}
                orders = actionable(signals, sim.state["positions"])
                if entry_filter and len(opening) == len(PAIRS):
                    orders = {p: side for p, side in orders.items()
                              if side != "achat" or entry_filter(frame, p, opening[p])}
                if orders or sim.state["positions"] or frame.ts % DAY == 0:
                    sim.update(frame.ts, opening, rules, orders, hour=frame.ts,
                               source=f"{name}-v1")

            s = sim.state
            positions = s["positions"]
            if positions.keys() <= opening.keys():
                invested = sum((pos["qty"] * opening[p].bid for p, pos in positions.items()), D(0))
                weights.append(invested / (s["cash"] + invested))
            else:
                weights.append(weights[-1])
            if name != HOLD:
                intrabar(sim, frame, rules, spread)
            if i == len(data) - 1 and sim.state["positions"]:
                sim.update(frame.ts + HOUR - 1, closing_quotes, rules,
                           dict.fromkeys(sim.state["positions"], "vente"), source="fin-période")
            elif name != HOLD and sim.state["positions"]:
                sim.update(frame.ts + HOUR - 1, closing_quotes, rules, source="clôture")
            s = sim.state
            if name == HOLD and s["positions"]:
                if s["positions"].keys() <= closing_quotes.keys():
                    value = s["cash"] + sum(pos["qty"] * closing_quotes[p].bid
                                            for p, pos in s["positions"].items())
                else:
                    value = curve[-1]
            else:
                value = s["equity"]
            curve.append(value)
        events = []
        for row in db.execute("SELECT * FROM journal ORDER BY id"):
            event = row[1:]
            if event[-1] == "fin-période" and event[2] == "vente":
                # La liquidation forcée du témoin n'est jamais un déclenchement de stop.
                event = (*event[:3], "liquidation", *event[4:])
            events.append(event)
    return Result(name, curve, weights, events)


def pct(value, base):
    return (value / base - 1) * 100


def metrics(data, result, capital):
    peak, worst_drawdown, day_open = capital, D(0), capital
    days = []
    for frame, value in zip(data, result.curve, strict=True):
        peak = max(value, peak)
        worst_drawdown = min(worst_drawdown, pct(value, peak))
        if (frame.ts + HOUR) % DAY == 0 or frame is data[-1]:
            days.append(pct(value, day_open))
            day_open = value
    return dict(strategy=result.name, final_eur=result.curve[-1],
                net_pct=pct(result.curve[-1], capital), drawdown_pct=worst_drawdown,
                worst_day_pct=min(days), exposure_pct=100 * sum(result.weights) / len(data),
                active_pct=D(100) * sum(w > 0 for w in result.weights) / len(data),
                fees_eur=sum((D(e[6]) for e in result.events), D(0)),
                round_trips=sum(e[2] == "vente" for e in result.events),
                stops=sum(e[3] == "stop" and e[-1] != "fin-période" for e in result.events),
                halt_utc=next((iso(e[0]) for e in result.events if e[3] == "baisse depuis le sommet"), ""),
                pauses=sum(e[2] == "pause" for e in result.events),
                refusals=sum(e[2] == "refus" for e in result.events))


def months(data, results, capital):
    """Classification a posteriori des mois, strictement séparée des décisions."""
    previous = {r.name: capital for r in results}
    rows = []
    start = 0
    for i, frame in enumerate(data):
        if i + 1 < len(data) and iso(frame.ts)[:7] == iso(frame.ts + HOUR)[:7]:
            continue
        complete = [f for f in data[start:i+1] if len(f.bars) == len(PAIRS)]
        if not complete:
            raise ValueError("Mois sans cotation complète")
        market = sum(pct(complete[-1].bars[p]["close"], complete[0].bars[p]["open"])
                     for p in PAIRS) / len(PAIRS)
        label = "hausse" if market > 5 else ("baisse" if market < -5 else "latéral")
        row = dict(month=iso(frame.ts)[:7], regime=label, market_pct=market)
        for r in results:
            row[r.name] = pct(r.curve[i], previous[r.name])
            previous[r.name] = r.curve[i]
        rows.append(row)
        start = i + 1
    return rows


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evaluate(root, folder, start, end, plan, config):
    data = frames(root, start, end)
    folder.mkdir(exist_ok=True, parents=True)
    stats, journal, monthly, curves = [], [], [], {}
    for scenario, factor in [("normal", D(1)), ("dégradé", plan.stress)]:
        cfg = replace(config, slippage_pct=config.slippage_pct * factor)
        if cfg.slippage_pct >= 100:
            raise ValueError("Glissement dégradé excessif")
        results = [simulate(data, cfg, plan.rules, plan.spread * factor, name)
                   for name in (CASH, HOLD, *STRATEGIES)]
        for result in results:
            row = dict(scenario=scenario, **metrics(data, result, config.capital))
            stats.append(row)
            curves[scenario + "_" + result.name] = result.curve
            for event in result.events:
                ts, pair, side, why, qty, price, fee, cash, stop, source = event
                journal.append(dict(scenario=scenario, strategy=result.name, time=iso(ts),
                                    pair=pair, action=side, reason=why, qty=qty, price=price,
                                    fee=fee, cash=cash, stop=stop, source=source))
            print(f"{scenario:9} {result.name:13} {row['net_pct']:+7.2f} % · "
                  f"recul {row['drawdown_pct']:.2f} % · {row['round_trips']} allers-retours")
        monthly.extend(dict(scenario=scenario, **m) for m in months(data, results, config.capital))
    write_csv(folder / "bilan.csv", stats)
    write_csv(folder / "journal.csv", journal)
    write_csv(folder / "mois.csv", monthly)
    with (folder / "valeurs.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["close_utc", *curves])
        for i, frame in enumerate(data):
            writer.writerow([iso(frame.ts + HOUR), *(f"{v[i]:.6f}" for v in curves.values())])
    missing = sum(len(f.bars) < len(PAIRS) for f in data)
    blocked = sum(not f.features or len(f.bars) < len(PAIRS) for f in data)
    metadata = dict(start=iso(start), end_exclusive=iso(end), missing_hours=missing,
                    blocked_hours=blocked, config=asdict(config), plan=asdict(plan))
    (folder / "parametres.json").write_text(json.dumps(metadata, default=str, indent=2))
    report(folder, metadata, stats, monthly, curves)
    print(f"Rapport · {folder / 'rapport.md'}")


def run(config, args):
    plan = Plan.load(args.plan)
    periods = [("etude", plan.start, plan.split)]
    if args.final:
        periods.append(("final", plan.split, plan.end))
    for label, start, end in periods:
        print(f"\n{label.upper()} · {iso(start)[:10]} au {iso(end)[:10]} exclu", flush=True)
        evaluate(args.history, args.output / label, start, end, plan, config)
