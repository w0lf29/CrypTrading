import json
import os
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import news, openrouter_provider as router
from cryptrading.ml import Options
from tests.test_ai import T


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        self.opts = Options.load(Path("ai.homelab.toml"))
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.enterContext(closing(news.open_db(self.tmp / "news.db")))
        self.enterContext(patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=True))
        self.now = self.enterContext(patch("time.time", return_value=T))
        self.feed = self.enterContext(patch("cryptrading.news.fetch", return_value=[
            (T-1, "Headline one", "https://example.net/a"),
            (T-2, "Headline two", "https://example.net/b")]))
        self.conn = self.enterContext(patch("http.client.HTTPSConnection")).return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.results = {"1": dict(assets=[], tone="neutral"),
                        "0": dict(assets=["BTC"], tone="negative")}
        self.reply()

    def reply(self):
        choice = dict(finish_reason="stop", message=dict(content=json.dumps(self.results)))
        self.response.read.return_value = json.dumps(dict(choices=[choice])).encode()

    def poll(self):
        return news.poll(self.db, self.opts)

    def test_batch_and_cache(self):
        self.assertTrue(self.poll())
        self.assertTrue(self.poll())
        self.assertEqual(self.conn.request.call_count, 1)
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual(path, "/api/v1/chat/completions")
        self.assertNotIn("test-key", body)
        self.assertEqual(headers["Authorization"], "Bearer test-key")
        data = json.loads(body)
        self.assertEqual(data["model"], self.opts.model)
        self.assertEqual(json.loads(data["messages"][1]["content"]),
                         {"0": "Headline one", "1": "Headline two"})
        alerts = news.snapshot(self.db, self.opts, T)
        self.assertTrue(news.veto(alerts, "BTC/EUR"))
        self.assertFalse(news.veto(alerts, "ETH/EUR"))
        self.feed.return_value = [(T, "Third", "https://example.net/c")]
        self.now.return_value += self.opts.poll
        self.results.pop("1")
        self.reply()
        self.assertTrue(self.poll())
        self.assertEqual(self.conn.request.call_count, 2)

    def test_pacing_and_recovery(self):
        midnight = T - T % router.DAY
        self.now.return_value = midnight
        self.results.pop("1")
        self.reply()
        for i in range(router.BURST + 1):
            self.feed.return_value = [(midnight, str(i), "https://example.net/a")]
            self.assertEqual(self.poll(), i < router.BURST)
        self.assertEqual(self.conn.request.call_count, router.BURST)
        self.assertEqual(news.filter_state(self.db, self.opts, midnight)[1], "waiting")
        self.assertIsNone(news.snapshot(self.db, self.opts, midnight))
        slot = router.next_slot(midnight, router.BURST)
        self.assertGreater(slot, midnight)
        self.now.return_value = slot
        self.assertTrue(self.poll())
        self.assertEqual(news.filter_state(self.db, self.opts, slot)[1], "ready")
        self.assertEqual(news.filter_state(self.db, self.opts, slot + self.opts.stale)[1], "stale")

    def test_prefer_recent_successful_fallback_then_retry_primary(self):
        self.response.status = 503
        self.assertFalse(self.poll())
        self.assertEqual(news.filter_state(self.db, self.opts, T)[1], "error")
        self.db.execute("UPDATE router_calls SET success=1 WHERE model=?", (router.ROUTER,))
        self.response.status = 200
        for elapsed, model in ((600, router.ROUTER), (1200, router.ROUTER), (7201, self.opts.model)):
            self.now.return_value = T + elapsed
            self.feed.return_value = [(T, f"Item {i}/{elapsed}", "https://example.net/a") for i in range(2)]
            self.db.execute("UPDATE headlines SET classified=?,assets='[]',tone='neutral'", (T,))
            self.assertTrue(self.poll())
            self.assertEqual(json.loads(self.conn.request.call_args.args[2])["model"], model)

    def test_fallback_only_free_and_no_partial_write(self):
        self.results.pop("1")
        self.reply()
        self.assertFalse(self.poll())
        self.assertEqual([json.loads(call.args[2])["model"] for call in
                          self.conn.request.call_args_list], [self.opts.model, "openrouter/free"])
        self.assertEqual(self.db.execute("SELECT COUNT(classified) FROM headlines").fetchone()[0], 0)
        self.assertIsNone(news.snapshot(self.db, self.opts, T))

    def test_quota_and_reset(self):
        self.response.status = 429
        self.assertFalse(self.poll())
        self.assertEqual(news.filter_state(self.db, self.opts, T)[1], "limited")
        self.assertEqual(self.conn.request.call_count, 1)
        self.now.return_value = T - T % 86400 + 86399
        self.feed.return_value = [(self.now.return_value-1, "New", "https://example.net/d")]
        with self.db:
            self.db.executemany("INSERT INTO router_calls(sent) VALUES (?)", [(T,)] * 49)
        self.assertFalse(self.poll())
        self.assertEqual(self.conn.request.call_count, 1)
        self.assertEqual(news.filter_state(self.db, self.opts, self.now.return_value)[1], "quota")
        self.now.return_value += 1
        self.assertFalse(self.poll())
        self.assertEqual(self.conn.request.call_count, 2)

    def test_secret_and_free_only(self):
        path = self.tmp / "ai.toml"
        self.opts.save(path)
        self.assertEqual(Options.load(path), self.opts)
        path.write_text(path.read_text().replace(":free", ""))
        with self.assertRaises(ValueError):
            Options.load(path)
        with self.assertRaises(ValueError):
            router.request("openai/paid", ["X"], news.SYSTEM, news.SCHEMA)
        secret = self.tmp / "secret"
        os.environ["OPENROUTER_API_KEY_FILE"] = str(secret)
        self.assertFalse(self.poll())
        self.conn.request.assert_not_called()
        secret.write_text("test-file-key\n")
        self.assertEqual(router.api_key(), "test-file-key")

    def test_paid_budget_is_shared_and_separate_from_free(self):
        os.environ["CRYPTRADING_ROUTER_DIR"]=str(self.tmp)
        with patch.object(router,"models",return_value=[dict(id="example/a"),dict(id="example/b")]):
            for limit in [True,0,-1,1.5]:
                with self.assertRaises(ValueError):
                    router.save("example/a","",False,True,paid_limit=limit)
            router.save("example/a","",False,True,paid_limit=1)
            self.assertTrue(self.poll())
            self.assertEqual(router.usage(self.db,T),0)
            self.assertEqual(router.usage(self.db,T,True),1)
            router.save("example/b","",False,True,paid_limit=1)
            self.feed.return_value=[(T-3,"Another headline","https://example.net/c")]
            self.assertFalse(self.poll())
            self.assertEqual(news.filter_state(self.db,self.opts,T)[1],"paid_limit")
            self.assertEqual(self.conn.request.call_count,1)
            router.save("example/b","",False,True,paid_limit=2)
            self.results={"0":dict(assets=[],tone="neutral")}
            self.reply()
            self.assertTrue(self.poll())
            router.save(router.ROUTER,"",False,False)
            self.assertEqual(router.public_settings("x")["paid_limit"],2)
            self.assertEqual(router.usage(self.db,T+86400,True),0)

    def test_model_selection_secret_and_restore(self):
        os.environ["CRYPTRADING_ROUTER_DIR"]=str(self.tmp)
        with patch.object(router,"models",return_value=[dict(id="example/paid")]),patch.object(router,"get_data",return_value={}):
            with self.assertRaises(ValueError):
                router.save("example/paid","secret",False,False)
            self.assertEqual(router.api_key(),"test-key")
            router.save("example/paid","secret",False,True)
            self.assertTrue(self.poll())
            self.assertEqual(json.loads(self.conn.request.call_args.args[2])["model"],"example/paid")
            self.assertEqual(router.api_key(),"secret")
            self.assertNotIn("secret",json.dumps(router.public_settings("other")))
            self.assertEqual(router.settings_path().stat().st_mode&0o777,0o600)
            with patch.object(router,"get_data",side_effect=ValueError("Invalid")):
                with self.assertRaises(ValueError):
                    router.save(router.ROUTER,"broken",False,False)
            self.assertEqual(router.api_key(),"secret")
            router.save(router.ROUTER,"",True,False)
            self.assertEqual(router.api_key(),"test-key")
            self.assertFalse(router.public_settings("other")["paid"])
            with self.assertRaises(ValueError):
                router.request("example/paid",["test"],news.SYSTEM,news.SCHEMA)
