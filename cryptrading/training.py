"""Préparation des séries BTC/EUR et ETH/EUR pour le modèle à 24 heures."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

from .engine import PAIRS
from .ml import ROOT, Model
from .strategy import HOUR, LOOKBACK, indicators
from .timeutils import iso, stamp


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
            raise ValueError(f"Bornes absentes pour {pair}, vérifier la couverture des archives")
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


def train():
    start = stamp(date(2022, 1, 1))
    cutoff = stamp(date(2026, 1, 1))
    data = frames(Path("data/archive"), start, cutoff)
    model = Model.fit(data, cutoff)
    model.save(ROOT / "model.json")
    print(f"{model.version} · {model.count} observations · {iso(model.cutoff)} exclu")
