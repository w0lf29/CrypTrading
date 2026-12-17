import unittest
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import kraken
from cryptrading.training import frames
from cryptrading.engine import PAIRS
from cryptrading.strategy import HOUR, LOOKBACK, actionable, indicators, rsi14

BTC, ETH = PAIRS
START = 240 * HOUR


def bar(ts, price, low=None):
    return kraken.candle([ts, price, price, low or price, price, 1, 1], 60)


def history():
    return [bar(START - (LOOKBACK - i) * HOUR, 1000+i) for i in range(LOOKBACK)]


class StrategyTests(unittest.TestCase):
    def test_completed_4h_only(self):
        rows = history()[1:] + [bar(START, 99999)]
        now = indicators(rows, START + HOUR)
        earlier = indicators(history(), START)
        self.assertEqual(now.fast4, earlier.fast4)
        self.assertEqual(now.slow4, earlier.slow4)
        self.assertEqual(earlier.ceiling, 1201)
        self.assertEqual(earlier.signal("cassure"), "achat")
        self.assertEqual(earlier.signal("croisement"), None)
        self.assertEqual(replace(earlier, close=D(1)).signal("cassure"), "vente")

    def test_crossover_and_rsi(self):
        rows = history()
        for i in range(1, 13):
            rows[-i] = bar(START - i * HOUR, 1150)
        rows[-1] = bar(START - HOUR, 1550)
        point = indicators(rows, START)
        self.assertEqual(point.signal("croisement"), "achat")
        self.assertEqual(replace(point, rsi=D(50)).signal("croisement"), None)
        self.assertEqual(replace(point, fast4=D(1)).signal("croisement"), "vente")
        self.assertEqual(rsi14([D(100)] * 15), 50)
        self.assertEqual(rsi14(list(map(D, range(15)))), 100)
        self.assertEqual(rsi14(list(map(D, range(15, 0, -1)))), 0)

    def test_gap_and_future_rejected(self):
        for rows in [history()[:-1], history()[1:] + [bar(START, 2000)],
                     history()[:10] + history()[11:] + [bar(START, 1000)]]:
            with self.assertRaises(ValueError):
                indicators(rows, START)

    def test_actions_and_live_parity(self):
        with TemporaryDirectory() as root, patch("cryptrading.kraken.recent", return_value=history()):
            orders = kraken.hourly_signals(Path(root), START, "cassure")
        self.assertEqual(orders[BTC], indicators(history(), START).signal("cassure"))
        self.assertEqual(actionable(orders, {BTC: {}}), {ETH: "achat"})
        self.assertEqual(actionable({BTC: "vente"}, {}), {})


class TrainingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_gap_recovery_and_data_isolation(self):
        for p in PAIRS:
            kraken.archive(self.root, p, 60, history() + [
                bar(START + i*HOUR, 1300) for i in range(210) if i != 2])
        data = frames(self.root, START, START + 210*HOUR)
        self.assertFalse(data[3].features)
        self.assertFalse(data[205].features)
        self.assertTrue(data[206].features)
        kraken.archive(self.root, BTC, 60, [bar(START + HOUR, 90000)])
        updated = frames(self.root, START, START + 2*HOUR)
        self.assertEqual(data[1].features, updated[1].features)
        self.assertEqual(data[:1], frames(self.root, START, START + HOUR))

    def test_long_interruption_rejected(self):
        for p in PAIRS:
            kraken.archive(self.root, p, 60, history() + [bar(START, 1200), bar(START + 9*HOUR, 1400)])
        with self.assertRaisesRegex(ValueError, "Interruption"):
            frames(self.root, START, START + 10*HOUR)
