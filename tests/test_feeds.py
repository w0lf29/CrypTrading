import json
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import feeds, news, monitor
from cryptrading.ml import Options
from cryptrading.dashboard import Control
from tests.test_ai import T


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.folder = self.path / "ai/phase5/croisement"
        self.folder.mkdir(parents=True)
        self.db = self.enterContext(closing(news.open_db(self.path / "ai/news.sqlite3")))
        self.base = Options.load(Path("ai.homelab.toml"))
        self.symbols = "BTC ETH SOL XRP ZEC HYPE LTC NEAR AVAX LINK SUI TAO ENA TRX ALGO ADA ICP AAVE BCH PEPE UNI DOGE XLM BNB".split()
        (self.folder / feeds.MARKER).write_text(json.dumps(feeds.profile(self.symbols, T)))
        self.options = feeds.effective(self.base, self.folder)
        self.enterContext(patch("time.time", return_value=T))
        self.fetch = self.enterContext(patch('cryptrading.news.fetch', return_value=[]))
        self.call = self.enterContext(patch("cryptrading.openrouter_provider.classify"))
        self.call.return_value = [(["SOL"], "negative", "high", 1)]

    def test_isolated_cache_schema_and_attribution(self):
        self.assertNotEqual(self.base.cache_key, self.options.cache_key)
        self.assertEqual(self.base, feeds.effective(self.base, self.path))
        self.assertEqual(len(self.options.feeds), 7)
        self.assertEqual(len(feeds.schema(self.symbols)["properties"]["assets"]["items"]["enum"]),25)
        self.assertIn("SOL=Solana", feeds.prompt(self.symbols))
        self.assertFalse(feeds.note(self.folder, T))
        self.assertIn("rss24-v1", feeds.note(self.folder, T+1)[0])
        base = dict(assets=["SUI"], tone="negative", impact="high", hours=3)
        self.assertEqual(feeds.validate(base,self.symbols),(["SUI"],"negative","high",3))
        for bad in (dict(assets=["USD"]),dict(hours=True),dict(hours=24),dict(impact="unknown")):
            with self.assertRaises(ValueError):
                feeds.validate(base | bad,self.symbols)

    def test_prefilter_duplicates_and_expiry(self):
        self.fetch.side_effect = lambda url: [(T,"Solana outage!", "https://x/a"),
            (T, "SOLANA outage.", "https://x/b"), (T,"AI lab announces a new model","https://x/c")] if "decrypt" in url or "coindesk" in url else []
        self.assertTrue(news.poll(self.db, self.options))
        self.assertEqual(self.call.call_args.args[2],["Decrypt | Solana outage!"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM headlines").fetchone()[0],1)
        self.assertIsNone(news.snapshot(self.db, self.base, T))
        alerts = news.snapshot(self.db,self.options,T)
        self.assertTrue(news.veto(alerts,"SOL/EUR"))
        self.assertFalse(news.veto(alerts,"BTC/EUR"))
        with self.db:
            self.db.execute("UPDATE headlines SET published=?", (T-3600,))
        self.assertEqual(news.snapshot(self.db,self.options,T),{})
        state = Control(self.path, Path("config.toml"), Path("ai.homelab.toml")).headlines(self.options)
        self.assertEqual(state["items"][0]["impact"],"high")
        self.assertEqual(len(state["sources"]),7)

    def test_funding_only_and_error(self):
        self.fetch.side_effect = lambda url: [(T,"Solana funding maintenance","https://x/a")] if "status.kraken" in url else []
        self.call.return_value = [(["MARKET"],"negative","high",6)]
        self.assertTrue(news.poll(self.db,self.options))
        self.assertEqual(news.snapshot(self.db,self.options,T),{})
        self.call.return_value = []
        self.fetch.side_effect = TimeoutError()
        self.assertFalse(news.poll(self.db,self.options))
        self.assertIsNone(news.snapshot(self.db,self.options,T))

    def test_local_model_ignores_full_quota_and_drains_batches(self):
        from cryptrading import openrouter_provider as router
        self.db.execute("CREATE TABLE router_calls(sent INTEGER)")
        self.db.executemany("INSERT INTO router_calls VALUES(?)", [(T,)] * 50)
        self.fetch.side_effect = lambda url: [(T,f"Solana outage {i}", "https://x/a")
                                             for i in range(28)] if "decrypt" in url else []
        with patch("cryptrading.bridge.ask", side_effect=lambda items, symbols:
                   [(["SOL"], "negative", "high", 3)] * len(items)) as local_model:
            self.assertTrue(news.poll(self.db, self.options))
            self.assertEqual(local_model.call_count, 2)
        self.call.assert_not_called()
        self.assertEqual(router.usage(self.db, T), 50)

    def test_watch_weight_and_strength(self):
        from cryptrading import sources
        from cryptrading.dashboard import SourceEdit
        url="https://t.me/s/example"
        req=SourceEdit(action="add",channel="telegram",url=url,enabled=True,weight=1)
        sources.save(self.db,req)
        with patch("cryptrading.sources.fetch",return_value=[(T,"Solana outage","https://t.me/example/1")]):
            self.assertTrue(news.poll(self.db,self.options))
            self.assertEqual(news.snapshot(self.db,self.options,T),{})
        sources.save(self.db,req.model_copy(update={"action":"update","weight":3}))
        with patch("cryptrading.sources.fetch",return_value=[(T,"SOL trading halted","https://t.me/example/2")]):
            self.assertTrue(news.poll(self.db,self.options))
            self.assertEqual(self.db.execute("SELECT max(hours) FROM assessments").fetchone()[0],2)
            self.assertTrue(news.snapshot(self.db,self.options,T))
