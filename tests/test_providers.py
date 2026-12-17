"""Tester les fournisseurs avec des réponses synthétiques et sans clé réelle."""
import json
import os
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import news, openai_provider
from cryptrading.ml import Options
from tests.test_ai import T


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.local = Options.load(Path("tests/providers.toml"))
        self.remote = Options.load(Path("tests/providers.toml"), "openai")
        self.enterContext(patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=True))

    def test_pinned_settings_and_old_fingerprint(self):
        path = self.tmp / "ai.toml"
        self.remote.save(path)
        self.assertEqual(self.remote, Options.load(path))
        self.assertNotIn("test-key", path.read_text())
        with self.assertRaises(ValueError):
            Options.load(path, "ollama")
        self.local.save(path)
        path.write_text(path.read_text().replace('provider = "ollama"', ''))
        self.assertEqual(Options.load(path), self.local)
        self.assertNotIn("provider", self.local.identity())
        self.assertIn("provider", self.remote.identity())

    @patch("cryptrading.openai_provider.http.client.HTTPSConnection")
    def test_response_and_redaction(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 200
        obj = dict(assets=["ETH"], tone="neutral")
        part = dict(type="output_text", text=json.dumps(obj))
        payload = dict(status="completed", output=[dict(type="message", content=[part])])
        def request():
            response.read.return_value = json.dumps(payload).encode()
            return openai_provider.classify("News", self.remote.model, news.SYSTEM, news.SCHEMA)
        self.assertEqual(news.validate(request()), (["ETH"], "neutral"))
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/responses"))
        self.assertEqual(json.loads(body)["input"], json.dumps({"headline": "News"}))
        self.assertFalse(json.loads(body)["store"])
        self.assertTrue(json.loads(body)["text"]["format"]["strict"])
        self.assertNotIn("test-key", body)
        self.assertEqual(headers["Authorization"], "Bearer test-key")
        payload["status"] = "incomplete"
        with self.assertRaises(ValueError):
            request()
        payload["status"] = "completed"
        part["type"] = "refusal"
        with self.assertRaises(ValueError):
            request()
        response.status = 429
        with self.assertRaisesRegex(ValueError, "HTTP 429"):
            request()

    @patch("cryptrading.news.local_server", side_effect=AssertionError)
    @patch("cryptrading.news.time.time", return_value=T)
    @patch("cryptrading.news.fetch", return_value=[(T-2, "BTC", "https://example.org")])
    @patch("cryptrading.openai_provider.classify")
    def test_provider_isolation_and_failure(self, classify, *_):
        path = self.tmp / "news.db"
        opts = replace(self.remote, model=self.local.model)
        classify.return_value = dict(assets=["BTC"], tone="negative")
        news.collect(path, opts)
        with closing(news.open_db(path)) as db:
            self.assertTrue(news.snapshot(db, opts, T))
            self.assertIsNone(news.snapshot(db, self.local, T))
            os.environ["OPENAI_API_KEY_FILE"] = str(self.tmp / "missing")
            self.assertFalse(news.poll(db, opts))
            self.assertIsNone(news.snapshot(db, opts, T))
            self.assertEqual(classify.call_count, 1)
            secret = self.tmp / "missing"
            secret.write_text("test-file-key\n")
            self.assertEqual(openai_provider.api_key(), "test-file-key")
