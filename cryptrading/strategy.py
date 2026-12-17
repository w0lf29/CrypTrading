"""Signaux horaires partagés par le rejeu historique et la simulation en direct."""

from dataclasses import dataclass
from decimal import Decimal as D

HOUR = 3600
LOOKBACK = 203  # 50 clôtures 4 h et jusqu'à trois heures de la période en cours
STRATEGIES = ("cassure", "croisement")


def mean(values):
    return sum(values) / len(values)


def rsi14(closes):
    """RSI de Cutler, moyennes simples des 14 dernières variations."""
    changes = [b - a for a, b in zip(closes[-15:-1], closes[-14:])]
    movement = sum(map(abs, changes))
    return 100 * sum(x for x in changes if x > 0) / movement if movement else D(50)


@dataclass(frozen=True)
class Indicators:
    close: D
    fast4: D
    slow4: D
    ceiling: D
    floor: D
    fast: D
    slow: D
    crossed: bool
    rsi: D

    def signal(self, name):
        if name not in STRATEGIES:
            raise ValueError(f"Stratégie inconnue · {name}")
        if self.fast4 <= self.slow4:
            return "vente"
        if name == "cassure":
            if self.close > self.ceiling:
                return "achat"
            if self.close < self.floor:
                return "vente"
        else:
            if self.fast <= self.slow:
                return "vente"
            if self.crossed and self.rsi > 50:
                return "achat"
        return None


def indicators(history, hour):
    """Fenêtre ordonnée, sans trou, terminée à hour exclu. Aucune bougie future."""
    if (hour % HOUR or len(history) != LOOKBACK or
            any(r["timestamp"] != hour - (LOOKBACK - i) * HOUR
                for i, r in enumerate(history))):
        raise ValueError("203 heures consécutives clôturées sont nécessaires")
    # Les bougies 4 h UTC clôturées utilisent la dernière clôture horaire du bloc.
    last = LOOKBACK - 1 - (hour // HOUR) % 4
    four = [history[last - i * 4]["close"] for i in range(50)]
    closes = [bar["close"] for bar in history[-37:]]
    fast, slow = mean(closes[-12:]), mean(closes[-36:])
    return Indicators(
        closes[-1], mean(four[:20]), mean(four),
        max(bar["high"] for bar in history[-49:-1]),
        min(bar["low"] for bar in history[-25:-1]),
        fast, slow, fast > slow and mean(closes[-13:-1]) <= mean(closes[:-1]),
        rsi14(closes),
    )


def actionable(signals, positions):
    """Acheter si la paire est libre et vendre uniquement les actifs détenus."""
    return {p: side for p, side in signals.items()
            if (side == "achat" and p not in positions) or (side == "vente" and p in positions)}
