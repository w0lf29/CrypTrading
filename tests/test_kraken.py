import json
import unittest
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptrading import kraken


def row(ts):
    return [ts, "100", "120", "90", "110", "105", "12.5", 32]


class KrakenTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    @patch("cryptrading.kraken.public")
    def test_only_completed_bars_and_vwap_removed(self, public):
        public.return_value = {"XXBTZEUR": [row(0), row(3600), row(7200)], "last": 3600}
        data = kraken.recent("BTC/EUR", 60, 20000)
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["volume"], D("12.5"))
        self.assertEqual(len(kraken.recent("BTC/EUR", 60, 4000)), 1)

    @patch("cryptrading.kraken.public")
    def test_hourly_signal_and_missing_bar(self, public):
        public.return_value = {"pair": [row(0), row(3600), row(7200)]}
        self.assertEqual(kraken.hourly_signals(self.root, 7200),
                         {"BTC/EUR": "achat", "ETH/EUR": "achat"})
        public.return_value = {"pair": [row(0), row(7200), row(10800)]}
        with self.assertRaisesRegex(ValueError, "incomplet"):
            kraken.hourly_signals(self.root, 10800)

    def test_csv_merge_order_gaps_and_parquet(self):
        csv = self.root / "XBTEUR_60.csv"
        csv.write_text("7200,10,12,8,11,45.55,4\n0,10,11,10,10,2,1\n10800,1,1,1,1,1,1\n")
        for _ in range(2):
            self.assertEqual(kraken.import_csv(self.root, csv, "BTC/EUR", 60, 10801), (2, 1))
        saved = kraken.pq.read_table(csv.with_suffix(".parquet")).to_pylist()
        self.assertEqual([r["timestamp"] for r in saved], [0, 7200])
        self.assertEqual(saved[1]["volume"], D("45.55"))
        csv.write_text("3600,10,11,9,10,1,4\n")
        self.assertEqual(kraken.import_csv(self.root, csv, "BTC/EUR", 60, 10801), (3, 0))

    def test_bad_ohlc(self):
        with self.assertRaises(ValueError):
            kraken.candle([0, 100, 99, 90, 100, 10, 4], 60)

    @patch("cryptrading.kraken.public")
    def test_market_constraints(self, public):
        spec = dict(lot_decimals=8, ordermin="0.002", costmin="0.45",
                    tick_size="0.01", status="online")
        public.return_value = {"XETHZEUR": dict(spec, altname="ETHEUR"),
                               "XXBTZEUR": dict(spec, altname="XBTEUR", status="cancel_only")}
        rules = kraken.markets()
        self.assertFalse(rules["BTC/EUR"].online)
        self.assertEqual(rules["ETH/EUR"].step, D("1e-8"))

    @patch("cryptrading.kraken.connect")
    def test_snapshot_then_offline(self, connect):
        ws = connect.return_value.__enter__.return_value
        ws.recv.side_effect = [
            '{"channel":"status","data":[{"system":"online"}]}',
            '{"channel":"ticker","data":[{"symbol":"BTC/EUR","bid":999.1,"ask":1000,'
            '"timestamp":"2026-01-01T00:00:00.123456Z"}]}',
            '{"channel":"status","data":[{"system":"maintenance"}]}',
        ]
        with closing(kraken.stream()) as stream:
            self.assertEqual(next(stream), {})
            self.assertEqual(next(stream)["BTC/EUR"], kraken.Quote(D("999.1"), D(1000), 1767225600))
            with self.assertRaisesRegex(ValueError, "indisponible"):
                next(stream)
        subscription = json.loads(ws.send.call_args.args[0])
        self.assertEqual(subscription["method"], "subscribe")
        self.assertEqual(subscription["params"]["event_trigger"], "bbo")
