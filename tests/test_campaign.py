"""Campagnes isolées dans un volume temporaire."""

import io
import json
import os
import unittest
from contextlib import closing, redirect_stdout
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import campaign, monitor
from tests.markets import MARKETS
from cryptrading.timeutils import iso
from cryptrading.engine import PAIRS, Quote, Settings
from cryptrading.experiment import experiment
from cryptrading.ml import Options
from tests.test_ai import model, T, UP


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "ai"
        model().save(self.root / "model.json")
        self.start = (T // monitor.DAY + 1) * monitor.DAY - 60
        self.plan = campaign.prepare(self.root, self.start)
        self.folder = self.root / campaign.SESSION / campaign.STRATEGY
        self.db = self.enterContext(closing(monitor.open_log(self.folder)))
        self.cfg = Settings.load(self.folder / "risque.toml")
        self.options = Options.load(self.folder / "ai.toml")
        self.rules = MARKETS
        self.enterContext(redirect_stdout(io.StringIO()))

    def run_group(self, enabled=True):
        return experiment(self.cfg, self.options, campaign.STRATEGY, root=self.root,
                          session=campaign.SESSION, campaign=enabled)

    def test_running_worker_uses_adjusted_end_for_final_report(self):
        new_end = self.start + 3600
        monitor.write(self.folder/"campagne.json",json.dumps(self.plan | {"end":new_end}))
        monitor.publish(self.folder,self.db,self.plan,new_end-1)
        self.assertNotIn("final",monitor.status(self.folder,new_end-1)["reports"])
        monitor.publish(self.folder,self.db,self.plan,new_end)
        info = monitor.status(self.folder,new_end)
        self.assertTrue(info["finished"])
        self.assertIn("final",info["reports"])
        self.assertEqual(info["until"],new_end)

    def test_isolated_restart(self):
        self.assertEqual(self.plan["end"] - self.start, 30*86400)
        self.assertEqual(campaign.prepare(self.root, self.start+3600), self.plan)
        (self.root / "model.json").write_text("modele remplace")
        with self.assertRaises(ValueError), self.run_group(False):
            pass
        for _ in range(2):
            with self.run_group() as group:
                with self.assertRaises(ValueError), self.run_group():
                    pass
                prices = dict.fromkeys(PAIRS, Quote(D(2000), D(2001), self.start))
                group.update(self.start, prices, self.rules, dict.fromkeys(PAIRS, UP),
                             hour=self.start // 3600 * 3600)
                for sim in group.sims.values():
                    self.assertEqual(sim.db.execute("SELECT COUNT(*) FROM decisions").fetchone()[0], 1)

    def test_cold_stale_news_and_price(self):
        def inspect(ts):
            return monitor.inspect(self.folder, ts, self.cfg, self.options, self.start)
        self.assertEqual(inspect(self.start)[:2], (False, False))
        with self.run_group() as group:
            group.update(self.start, dict.fromkeys(PAIRS, Quote(D(2000), D(2001), self.start)),
                         self.rules, {})
            self.assertEqual(inspect(self.start)[:2], (True, False))
            self.assertFalse(inspect(self.start+31)[0])
            self.assertIn("Décision horaire", " ".join(inspect(self.start+245)[2]))

    def test_incidents_and_recovery(self):
        for delay, issues in [(0, ["panne"]), (15, ["panne"]), (95, [])]:
            monitor.record(self.db, self.plan, self.start+delay, not issues, True, issues)
        self.assertEqual(self.db.execute("SELECT count(*) FROM events").fetchone()[0], 3)
        monitor.publish(self.folder, self.db, self.plan, self.start+95)
        state = monitor.status(self.folder, self.start+95)
        self.assertEqual(state["state"], "En cours")
        self.assertEqual(monitor.status(self.folder, self.start+161)["state"], "Supervision interrompue")
        self.assertEqual(len(state["reports"]), 2)
        self.assertIn("Interruption", state["events"][1][1])
        self.assertIn("2/4", self.daily(self.start))

    def daily(self, ts):
        return (self.folder / "bilans" / (iso(ts)[:10]+".md")).read_text()

    def test_midnight_and_early_stop(self):
        with self.run_group() as group:
            sim = group.sims["référence"]
            for dt, bid in [(0, 2000), (10, 2100), (20, 2000), (70, 1800)]:
                quotes = dict.fromkeys(PAIRS, Quote(D(bid), D(bid+1), self.start+dt))
                sim.update(self.start+dt, quotes, self.rules, {"BTC/EUR": "achat"} if dt == 0 else {})
            rows = sim.db.execute("SELECT equity,opening,drawdown FROM daily_marks ORDER BY day").fetchall()
            self.assertEqual(rows[1][1], rows[0][0])
            self.assertLess(D(rows[0][2]), 0)
            self.assertLess(D(rows[1][2]), 0)
        monitor.request_stop(self.folder)
        stop = self.start+70
        os.utime(self.folder / "arret", (stop, stop))
        monitor.request_stop(self.folder)
        monitor.publish(self.folder, self.db, self.plan, stop+5, force=True)
        info = monitor.status(self.folder, stop+5)
        self.assertEqual((info["state"], info["until"]), ("Arrêtée", stop))
        self.assertIn("final", info["reports"])
        self.assertNotIn("provisoire", self.daily(self.start))
        self.assertIn("23:59:20", self.daily(self.start))
        self.assertIn("00:00:10", self.daily(self.start+70))

    def test_midnight_closes_partial_report(self):
        monitor.publish(self.folder, self.db, self.plan, self.start+59)
        self.assertIn("provisoire", self.daily(self.start))
        monitor.publish(self.folder, self.db, self.plan, self.start+60)
        self.assertNotIn("provisoire", self.daily(self.start))
        self.assertIn("provisoire", self.daily(self.start+60))

    def test_wake_after_deadline_no_trade(self):
        with patch.object(campaign, "FOLDER", self.folder), patch.object(campaign, "live") as live:
            campaign.supervise()
            live.assert_not_called()
        info = monitor.status(self.folder, self.plan["end"]+100)
        self.assertEqual(info["state"], "Terminée")
        self.assertEqual(len(info["reports"]), 32)  # premier et dernier jours partiels + final
        self.assertIn("| référence | —", self.daily(self.start))
        self.assertIn("tranches sans contrôle", self.daily(self.start))

    def test_campaign_uses_shared_profile(self):
        from cryptrading import feeds
        root = self.root / "isolated"
        model().save(root / "model.json")
        profile = feeds.profile(list(feeds.NAMES)[:24], self.start)
        monitor.write(root / feeds.MARKER, json.dumps(profile))
        campaign.prepare(root, self.start)
        folder = root / campaign.SESSION / campaign.STRATEGY
        self.assertEqual(list(feeds.effective(self.options, folder).symbols), profile["symbols"])
