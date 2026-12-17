import json
import unittest
from unittest.mock import patch
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptrading import multi, news, universe, campaign
from cryptrading.engine import Market, Quote, Settings
from cryptrading.experiment import experiment
from cryptrading.ml import Options
from tests.test_ai import T, model, UP

CODES = {"BTC/EUR": "XBTEUR", "ETH/EUR": "ETHEUR", "SOL/EUR": "SOLEUR"}
RULES = dict.fromkeys(CODES, Market(D(".001"), D("1"), D(".001"), D(".01")))


class BasketTests(unittest.TestCase):
    def test_follow_stops_at_cli_deadline(self):
        with patch.object(multi.time, "monotonic", side_effect=[100, 100, 101]), \
                patch.object(multi, "run_feed") as feed:
            multi.follow(None, None, CODES, seconds=1)
        feed.assert_called_once()

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "ai"
        self.cfg = Settings.load(Path("config.toml"))
        self.opts = Options.load(Path("ai.toml"))
        model().save(self.root / "model.json")
        self.reference = campaign.prepare(self.root, T)
        seed = self.root / "seed"
        model().save(seed / "model.json")
        (seed / "selection.json").write_text(json.dumps({"markets": {
            pair: {"code": code} for pair, code in CODES.items()}}))
        (seed / "validation.json").write_text("{}")
        for code in CODES.values():
            (seed / (code + "_60.parquet")).touch()
        self.folder, self.plan = multi.prepare(self.root, seed, T + 1)

    def group(self):
        return experiment(self.cfg, self.opts, "croisement", root=self.root,
                          session=multi.SESSION, universe=CODES, campaign=True)

    def test_isolation_pause_resume_and_freshness(self):
        self.assertEqual(self.plan["end"], self.reference["end"])
        self.assertEqual(self.plan, multi.prepare(self.root, None, T + 100)[1])
        self.assertEqual(multi.universe(self.folder), CODES)
        with closing(news.open_db(self.root / "news.sqlite3")) as db, db:
            db.execute("INSERT INTO polls VALUES (NULL,?,?,?,?,?)",
                       (T, self.opts.cache_key, json.dumps(self.opts.feeds), 1, "OK"))
        with self.group() as group:
            (self.folder / "pause").touch()
            group.update(T+1, {"SOL/EUR": Quote(D(100), D(100), T)}, RULES,
                         dict.fromkeys(CODES, UP), hour=T)
            self.assertEqual(len(group.sims), 5)
            for sim in group.sims.values():
                self.assertFalse(sim.state["positions"])
                detail = json.loads(sim.db.execute("SELECT detail FROM decisions").fetchone()[0])
                self.assertTrue(detail["BTC/EUR"]["unavailable"])
                self.assertEqual(detail["SOL/EUR"]["blocked"], "pause manuelle")
        with self.group() as group:
            self.assertEqual(group.state["last_hour"], T)
        with experiment(self.cfg, self.opts, "croisement", root=self.root,
                        session="phase5", campaign=True) as original:
            self.assertIsNone(original.state["last_hour"])
            self.assertFalse((original.folder / "pause").exists())

    def test_ranking_and_priority_stops(self):
        with self.group() as group:
            prices = {"BTC/EUR": Quote(D(100), D("100.15"), T),
                      "SOL/EUR": Quote(D(100), D(100), T)}
            group.update(T+1, prices, RULES, dict.fromkeys(CODES, UP), hour=T)
            sim = group.sims["référence"]
            self.assertEqual(sim.events[0][1:3], ("SOL/EUR", "achat"))
            self.assertFalse(group.sims["actualités"].state["positions"])
            self.assertLessEqual(1000 - sim.state["cash"], 200)
            later = T + 3600
            group.update(later, {"ETH/EUR": Quote(D(100), D(100), later)}, RULES,
                         dict.fromkeys(CODES, UP), hour=later)
            self.assertNotIn("ETH/EUR", sim.state["positions"])
            group.update(later+1, {"SOL/EUR": Quote(D(90), D(90), later)}, RULES, {})
            self.assertEqual(sim.events[0][1:3], ("SOL/EUR", "vente"))

    def test_local_news_without_mutating_feed(self):
        with closing(news.open_db(self.root / "news.sqlite3")) as db, db:
            db.execute("INSERT INTO polls VALUES (NULL,?,?,?,?,?)",
                       (T, self.opts.cache_key, json.dumps(self.opts.feeds), 1, "OK"))
            db.execute("INSERT INTO headlines VALUES (?,?,?,?,?,?,?,?,?,?)",
                       ("123", self.opts.feeds[0], "Solana outage", "https://example.org",
                        T, T, T, self.opts.cache_key, "[]", "neutral"))
            self.assertEqual(news.snapshot(db, self.opts, T, universe=CODES), {"123":["SOL"]})
            self.assertEqual(news.snapshot(db, self.opts, T), {})

    def test_selection(self):
        specs = {k:dict(status="online", wsname=k+"/EUR", altname=k+"EUR")
                 for k in ("XBT", "USDT", "XDG", "SOL", "BNB")}
        tick = dict(b=[100], a=[100.1], l=[99,99], h=[102,102], v=[0,2000], p=[0,100])
        prices = dict.fromkeys(specs, tick)
        prices["SOL"] = tick | {"a":[101]}
        prices["BNB"] = tick | {"v":[0,1]}
        self.assertEqual(list(universe.candidates(specs, prices, .3)), ["BTC/EUR","DOGE/EUR"])
