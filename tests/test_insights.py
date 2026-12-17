import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from cryptrading import insights, sources, feeds, news
from cryptrading.dashboard import SourceEdit


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.db=self.enterContext(closing(sqlite3.connect(":memory:")))

    def test_inventory(self):
        self.assertEqual(len([s for s in sources.inventory(self.db).values() if s["enabled"]]),7)
        req=SourceEdit(action="add",url="@newchannel",channel="telegram",enabled=True)
        sources.save(self.db,req)
        url="https://t.me/s/newchannel"
        self.assertTrue(sources.inventory(self.db)[url]["enabled"])
        sources.save(self.db,req.model_copy(update={"action":"update","enabled":False}))
        self.assertFalse(sources.inventory(self.db)[url]["enabled"])
        sources.save(self.db,req.model_copy(update={"action":"delete"}))
        self.assertNotIn(url,sources.inventory(self.db))
        with patch("cryptrading.sources.token",return_value=""),self.assertRaises(ValueError):
            sources.save(self.db,SourceEdit(action="update",url="@krakenfx",channel="x",enabled=True))

    def test_public_only(self):
        for url in ("http://feed.example", "https://a@feed.example", "https://example.net:25/rss"):
            with self.assertRaises(ValueError):
                sources.address("rss",url)
        with patch("socket.getaddrinfo",return_value=[(0,0,0,"",("127.0.0.1",443))]),self.assertRaises(ValueError):
            sources.public_get("https://example.org/rss")

    def test_telegram(self):
        html=b'<div data-post="News/123"><div class="tgme_widget_message_text js-message_text">BTC <b>event</b></div><time datetime="2026-01-01T10:00:00+00:00"></time></div>'
        with patch("cryptrading.sources.public_get",return_value=html):
            result=sources.fetch(dict(url="https://t.me/s/news",channel="telegram"))
            self.assertEqual(result[0][1:],("BTC event","https://t.me/News/123"))

    def test_x(self):
        with patch("cryptrading.sources.token",return_value="fake"),patch("cryptrading.sources.public_get",
            return_value=json.dumps({"data":[dict(id="12",text="BTC",created_at="2026-01-01T00:00:00Z")]})):
            self.assertEqual(sources.fetch(dict(url="https://x.com/krakenfx",channel="x"))[0][2],
                             "https://x.com/krakenfx/status/12")

    def test_metrics_and_costs(self):
        self.assertAlmostEqual(insights.metrics([100,120,90,110])["draw"],-25)
        result=insights.activity([(1,"BTC","achat",1,100,2),(4,"BTC","vente",1,103,2)],2,5)
        self.assertEqual((result["fees"],result["closed"],result["count"],result["win"]),(2,1,1,0))

    def test_duplicate(self):
        s="Bitcoin ETF approval announcement triggers a major shift in the market"
        self.assertTrue(sources.duplicate(s+"!",[set(feeds.normalized(s).split())]))
