import io
import sqlite3
import unittest
from contextlib import closing, redirect_stdout
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptrading.__main__ import replay
from cryptrading.engine import ClockRegression, Market, Quote, Settings, Simulator

BTC, ETH = "BTC/EUR", "ETH/EUR"
MARKETS = {
    BTC: Market(D(".00006"), D(".45"), D("1e-8"), D(".1")),
    ETH: Market(D(".002"), D(".45"), D("1e-8"), D(".01")),
}
BUY = {BTC: "achat"}


def quotes(ts, bid=80000):
    return {BTC: Quote(D(bid), D(bid + 10), ts), ETH: Quote(D(3000), D(3001), ts)}


class SimulatorTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Settings.load(Path("tests/prudent.toml"))
        self.sim = self.create()

    def create(self, **kwargs):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        return Simulator(db, replace(self.cfg, **kwargs))

    def test_round_trip(self):
        buy, = self.sim.update(0, quotes(0), MARKETS, BUY)
        qty, entry, fee = map(D, buy[4:7])
        self.assertEqual(entry, D("80090.1"))
        self.assertEqual(fee, qty * entry * D(".004"))
        self.assertEqual(self.sim.state["cash"], D(1000) - qty * entry - fee)
        pos = self.sim.state["positions"][BTC]
        self.assertLessEqual(pos["risk"], D("2.50"))
        self.assertGreater(pos["risk"], D("2.49"))
        sell, = self.sim.update(1, quotes(1), MARKETS, {BTC: "vente"})
        self.assertEqual(D(sell[5]), D("79920"))
        self.assertEqual(self.sim.state["cash"], D(1000) - qty * (entry - D(sell[5]))
                         - fee - D(sell[6]))
        self.assertEqual(self.sim.state["positions"], {})

    def test_missing_stale_crossed_and_future(self):
        for invalid in ({}, {BTC: quotes(60)[BTC]}, quotes(29), quotes(63),
                        quotes(60) | {BTC: Quote(D(2), D(1), 60)}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.sim.update(60, invalid, MARKETS, BUY)[0][2], "refus")
                self.assertEqual(self.sim.state["cash"], 1000)

    def test_spread_offline_minimums(self):
        for rules, data in [
            (MARKETS, quotes(1, 1000)),
            (MARKETS | {BTC: replace(MARKETS[BTC], online=False)}, quotes(1)),
            (MARKETS | {BTC: replace(MARKETS[BTC], min_qty=D(1))}, quotes(1)),
            (MARKETS | {BTC: replace(MARKETS[BTC], min_cost=D(100))}, quotes(1)),
        ]:
            self.assertEqual(self.sim.update(1, data, rules, BUY)[0][2], "refus")
        self.assertEqual(self.sim.state["positions"], {})

    def test_exposure_caps_and_risk(self):
        for limits in (dict(max_eur=D(20)), dict(exposure_pct=D(2)),
                       dict(asset_pct=D(2))):
            sim = self.create(**limits)
            sim.update(0, quotes(0), MARKETS, BUY)
            self.assertTrue(D(980) <= sim.state["cash"] < D("980.01"))
        sim = self.create(total_risk_pct=D(".25"))
        events = sim.update(0, quotes(0), MARKETS, {BTC: "achat", ETH: "achat"})
        self.assertEqual([e[2] for e in events], ["achat", "refus"])

    def test_stop_with_missing_other_pair_and_gap(self):
        self.sim.update(0, quotes(0), MARKETS, BUY)
        events = self.sim.update(1, {BTC: quotes(1, 70000)[BTC]}, MARKETS, BUY)
        self.assertEqual(events[0][3], "stop")
        self.assertEqual(D(events[0][5]), D(69930))
        self.assertLess(self.sim.state["cash"], D("997.50"))
        self.assertFalse(self.sim.state["positions"])

    def test_missing_quote_does_not_trigger_false_loss(self):
        self.sim.update(1, quotes(1), MARKETS, BUY)
        self.sim.update(42, quotes(1, 40000), MARKETS)
        self.assertIn(BTC, self.sim.state["positions"])
        self.assertEqual(self.sim.state["valued_at"], 1)
        self.assertFalse(self.sim.state["daily"])

    def test_daily_pause_recovery_and_exits(self):
        sim = self.create(daily_pct=D("0.01"))
        sim.update(1, quotes(1), MARKETS, BUY)
        self.assertTrue(sim.state["daily"])
        self.assertEqual(sim.update(2, quotes(2), MARKETS, {BTC: "vente"})[0][2], "vente")
        self.assertEqual(sim.update(86399, quotes(86399), MARKETS, BUY)[0][2], "refus")
        self.assertEqual(sim.update(86400, quotes(86400), MARKETS, BUY)[0][2], "achat")

    def test_drawdown_survives_restart_and_midnight(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "test.sqlite"
            cfg = replace(self.cfg, drawdown_pct=D(".1"))
            with closing(sqlite3.connect(path)) as db:
                sim = Simulator(db, cfg)
                sim.update(0, quotes(0), MARKETS, BUY)
                sim.update(1, quotes(1, 70000), MARKETS)
            with closing(sqlite3.connect(path)) as db:
                sim = Simulator(db, cfg)
                events = sim.update(86400, quotes(86400), MARKETS, BUY)
                self.assertTrue(sim.state["halted"])
                self.assertEqual(events[0][3], "achats suspendus")
                with self.assertRaises(ValueError):
                    Simulator(db, self.cfg)

    def test_hourly_deduplication(self):
        self.sim.update(3600, {}, MARKETS, BUY, hour=3600)
        self.assertIsNone(self.sim.state["last_hour"])
        self.sim.update(3601, quotes(3601), MARKETS, BUY, hour=3600)
        resumed = Simulator(self.sim.db, self.cfg)
        self.assertEqual(resumed.update(3610, quotes(3610), MARKETS, BUY, hour=3600), [])
        self.assertIn(BTC, resumed.state["positions"])
        self.assertEqual(resumed.db.execute("SELECT COUNT(*) FROM journal").fetchone()[0], 1)
        with self.assertRaises(ClockRegression):
            resumed.update(3609, quotes(3609), MARKETS)

    def test_replay_deterministic(self):
        def run():
            sim = self.create()
            with redirect_stdout(io.StringIO()):
                replay(sim, Path("examples/demo.jsonl"))
            return sim.read(), sim.db.execute("SELECT * FROM journal").fetchall()
        first = run()
        self.assertEqual(first, run())
        self.assertEqual([event[3] for event in first[1]],
                         ["achat", "achat", "refus", "vente", "vente"])

    def test_reject_invalid_configuration(self):
        with TemporaryDirectory() as root:
            cfg = Path(root) / "bad.toml"
            text = Path("tests/prudent.toml").read_text()
            for change in ("trade_pct = -1", "extra = 10", "trade_pct = nan"):
                cfg.write_text(text + change)
                with self.assertRaises(ValueError):
                    Settings.load(cfg)
