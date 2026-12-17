"""Offline checks for the optional dry-run integration."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import freqtrade


class BotTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = folder / "status.json"
        self.enterContext(patch.object(freqtrade, "REPORT", self.path))
        self.enterContext(patch("cryptrading.freqtrade.time.time", return_value=3610))
        self.data = dict(dry_run=True, updated=3600, version="test", initial=1000, cash=950,
                         realized=2, positions=[dict(pair="BTC/EUR", stake=50, price=50000, since=3500)],
                         markets={"BTC/EUR": dict(close=51000, hour=3600, signal="vente")},
                         closed=[dict(pair="ETH/EUR", ts=3000, profit=2)], private="hidden")

    def read(self, **overrides):
        self.path.write_text(json.dumps(self.data | overrides))
        return freqtrade.status()

    def test_config(self):
        cfg = json.loads(Path("integrations/freqtrade/config.json").read_text())
        self.assertIs(cfg["dry_run"], True)
        self.assertEqual(cfg["exchange"]["name"], "kraken")
        self.assertEqual(tuple(cfg["exchange"]["pair_whitelist"]), freqtrade.PAIRS)
        self.assertFalse({"key", "secret"} & cfg["exchange"].keys())
        self.assertEqual((cfg["trading_mode"],cfg["timeframe"]), ("spot","1h"))

    def test_missing_stale_and_rejected_reports(self):
        self.assertIsNone(freqtrade.status())
        self.assertFalse(self.read(updated=3500)["fresh"])
        self.assertEqual(self.read(dry_run=False), {"error":True})
        self.assertEqual(self.read(cash=float("nan")), {"error":True})
        self.path.write_text("{")
        self.assertEqual(freqtrade.status(), {"error":True})

    def test_current_markets_and_positions(self):
        report = self.read()
        self.assertTrue(report["fresh"])
        self.assertEqual(report["markets"][0]["signal"], "vente")
        self.assertEqual(report["markets"][1]["signal"], "unavailable")
        self.assertEqual(report["positions"][0]["stake"], 50)
        self.assertEqual(report["closed"][0]["profit"], 2)
        self.assertNotIn("private", report)
        self.data["markets"]["BTC/EUR"]["hour"] = 0
        self.assertEqual(self.read()["markets"][0]["signal"], "unavailable")
