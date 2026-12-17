import io
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from cryptrading import kraken
from cryptrading.backtest import (CASH, HOLD, Frame, Plan, evaluate, frames, metrics,
                                   months, simulate)
from cryptrading.engine import PAIRS, Settings
from cryptrading.strategy import HOUR, LOOKBACK, actionable, indicators, rsi14

BTC, ETH = PAIRS
START = 240 * HOUR


def bar(ts, price, low=None):
    return kraken.candle([ts, price, price, low or price, price, 1, 1], 60)


def history():
    return [bar(START - (LOOKBACK - i) * HOUR, 1000+i) for i in range(LOOKBACK)]


def frame(ts, price, low=None, signal=False):
    return Frame(ts, {p: bar(ts, price, low) for p in PAIRS},
                 {BTC: indicators(history(), START)} if signal else {})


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


class BacktestTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Settings.load(Path("tests/prudent.toml"))
        self.plan = Plan.load(Path("backtest.toml"))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def replay(self, data, name="cassure"):
        return simulate(data, self.cfg, self.plan.rules, D(0), name)

    def test_execution_next_open_and_stop_intrabar(self):
        data = [frame(START, 2000, low=1800, signal=True)]
        result = self.replay(data)
        buy, sale = result.events
        self.assertEqual(buy[0], START)
        self.assertEqual(D(buy[5]), D(2002))
        self.assertEqual(sale[3], "stop")
        self.assertLess(D(sale[5]), D(buy[8]))
        self.assertGreater(D(sale[5]), 1800)
        self.assertLess(result.curve[-1], self.cfg.capital)

    def test_gap_below_stop(self):
        data = [frame(START, 2000, signal=True), frame(START + HOUR, 1600)]
        result = self.replay(data)
        self.assertEqual(result.events[1][3], "stop")
        self.assertEqual(D(result.events[1][5]), D("1598.4"))

    def test_liquidation_and_replay(self):
        data = [frame(START, 2000, signal=True), frame(START + HOUR, 2000)]
        result = self.replay(data)
        self.assertEqual(result, self.replay(data))
        self.assertEqual(result.events[-1][-1], "fin-période")
        self.assertEqual(result.curve[-1], D(result.events[-1][7]))
        self.assertEqual(len(result.events), 2)
        stats = metrics(data, result, self.cfg.capital)
        self.assertEqual(stats["round_trips"], 1)
        self.assertLess(stats["net_pct"], 0)
        self.assertLess(stats["drawdown_pct"], 0)
        self.assertEqual(stats["active_pct"], 100)

    def test_benchmarks_and_regimes(self):
        for last, label in ((2200, "hausse"), (2000, "latéral"), (1200, "baisse")):
            data = [frame(START, 2000, low=1500), frame(START + HOUR, last)]
            passive, cash = self.replay(data, HOLD), self.replay(data, CASH)
            self.assertEqual(cash.curve, [self.cfg.capital] * 2)
            self.assertEqual(len([e for e in passive.events if e[2] == "vente"]), 2)
            self.assertTrue(all(e[-1] == "fin-période" for e in passive.events if e[2] == "vente"))
            self.assertEqual(months(data, [cash, passive], self.cfg.capital)[0]["regime"], label)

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

    def test_report_and_chronological_split(self):
        for p in PAIRS:
            kraken.archive(self.root, p, 60, history() + [bar(START + i*HOUR, 1300+i) for i in range(48)])
        end = START + 24*HOUR
        folder = self.root / "etude"
        with redirect_stdout(io.StringIO()):
            evaluate(self.root, folder, START, end, self.plan, self.cfg)
        ElementTree.parse(folder / "courbes.svg")
        self.assertIn("Coûts dégradés", (folder / "rapport.md").read_text())
        self.assertEqual(len((folder / "valeurs.csv").read_text().splitlines()), 25)
        self.assertEqual(len((folder / "bilan.csv").read_text().splitlines()), 9)
        self.assertFalse((self.root / "final").exists())
