"""Lecture publique uniquement, sans identifiant ni signature."""

import csv
import json
import ssl
import time
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import certifi
import pyarrow as pa
import pyarrow.parquet as pq
from websockets.sync.client import connect

from .engine import Market, PAIRS, Quote
from .strategy import LOOKBACK, indicators

TLS = ssl.create_default_context(cafile=certifi.where())
COLUMNS = ["timestamp", "open", "high", "low", "close", "volume", "trades"]
SCHEMA = pa.schema([(name, pa.int64() if name in ("timestamp", "trades")
                      else pa.decimal256(76, 38)) for name in COLUMNS])


def public(endpoint, **params):
    url = f"https://api.kraken.com/0/public/{endpoint}?{urlencode(params)}"
    with urlopen(Request(url, headers={"User-Agent": "CrypTrading/0.5"}),
                 context=TLS, timeout=12) as response:
        payload = json.load(response, parse_float=D)
    if payload["error"]:
        raise ValueError(f"Kraken {endpoint} : {payload['error']}")
    return payload["result"]


def markets(codes=PAIRS):
    pairs = public("AssetPairs", pair=",".join(codes.values()))
    by_name = {v["altname"]: v for v in pairs.values()}
    result = {}
    for pair, name in codes.items():
        spec = by_name[name]
        result[pair] = Market(D(spec["ordermin"]), D(spec["costmin"]),
                              D(1).scaleb(-spec["lot_decimals"]), D(spec["tick_size"]),
                              spec["status"] == "online")
    return result


def candle(row, interval):
    ts, op, high, low, close, volume, trades = row
    ts, trades = int(ts), int(trades)
    op, high, low, close, volume = map(D, (op, high, low, close, volume))
    if (ts < 0 or ts % (interval * 60) or trades < 0 or volume < 0
            or not 0 < low <= min(op, close) <= max(op, close) <= high
            or not high.is_finite() or not volume.is_finite()):
        raise ValueError(f"Bougie invalide à {ts}")
    return dict(zip(COLUMNS, (ts, op, high, low, close, volume, trades), strict=True))


def recent(pair, interval, now, codes=PAIRS):
    result = public("OHLC", pair=codes[pair], interval=interval)
    rows, = (v for k, v in result.items() if k != "last")
    # Kraken inclut toujours en dernier la période non clôturée.
    return [candle([*r[:5], *r[6:]], interval) for r in rows[:-1]
            if int(r[0]) + interval * 60 <= now]


def archive(root: Path, pair, interval, rows, codes=PAIRS):
    root.mkdir(exist_ok=True, parents=True)
    path = root / f"{codes[pair]}_{interval}.parquet"
    data = {}
    if path.exists():
        data.update((r["timestamp"], r) for r in pq.read_table(path).to_pylist())
    data.update((r["timestamp"], r) for r in rows)
    if not data:
        raise ValueError(f"Aucune bougie clôturée pour {pair}")
    stamps = sorted(data)
    table = pa.Table.from_pylist([data[t] for t in stamps], schema=SCHEMA)
    with NamedTemporaryFile(dir=root, suffix=".parquet", delete_on_close=False) as temp:
        pq.write_table(table, temp.name, compression="zstd")
        Path(temp.name).replace(path)
    missing = (stamps[-1] - stamps[0]) // (interval * 60) + 1 - len(stamps)
    return len(stamps), missing


def import_csv(root, path, pair, interval, now):
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = (candle(row, interval) for row in csv.reader(f) if row)
        return archive(root, pair, interval,
                       (r for r in rows if r["timestamp"] + interval * 60 <= now))


def history(root):
    now = int(time.time())
    for pair in PAIRS:
        for interval in (60, 240):
            rows = recent(pair, interval, now)
            count, gaps = archive(root, pair, interval, rows)
            print(f"{pair} {interval} min · {count} bougies · {gaps} périodes manquantes")
            time.sleep(1)


def hourly_features(root, hour):
    points = {}
    for pair in PAIRS:
        rows = recent(pair, 60, hour)
        archive(root, pair, 60, rows)
        points[pair] = indicators(rows[-LOOKBACK:], hour)
    return points


def hourly_signals(root, hour, strategy="demo"):
    """Les mêmes règles que dans le backtest, sur les clôtures disponibles."""
    orders = {}
    if strategy != "demo":
        return {p: side for p, f in hourly_features(root, hour).items()
                if (side := f.signal(strategy))}
    for pair in PAIRS:
        rows = recent(pair, 60, hour)
        archive(root, pair, 60, rows)
        if [r["timestamp"] for r in rows[-2:]] != [hour - 7200, hour - 3600]:
            raise ValueError(f"Historique horaire incomplet pour {pair}")
        last = rows[-1]
        if last["close"] != last["open"]:
            orders[pair] = "achat" if last["close"] > last["open"] else "vente"
    return orders


def stream(deadline=None, codes=PAIRS):
    """Renvoie chaque mise à jour, avec un battement pour les contrôles de délai."""
    with connect("wss://ws.kraken.com/v2", ssl=TLS, open_timeout=10,
                 close_timeout=2, max_queue=64) as ws:
        ws.send(json.dumps(dict(method="subscribe", params=dict(
            channel="ticker", symbol=list(codes), event_trigger="bbo", snapshot=True))))
        last = time.monotonic()
        quotes = {}
        online = False
        while deadline is None or time.monotonic() < deadline:
            try:
                payload = json.loads(ws.recv(timeout=1), parse_float=D)
                last = time.monotonic()
            except TimeoutError:
                if time.monotonic() - last > 10:
                    raise TimeoutError("Flux Kraken silencieux")
                payload = {}
            if payload.get("success") is False:
                raise ValueError(payload.get("error", "Abonnement refusé"))
            if payload.get("channel") == "status":
                online = payload["data"][0]["system"] == "online"
                if not online:
                    raise ValueError("Kraken indisponible pour les transactions")
            if payload.get("channel") == "ticker":
                for item in payload["data"]:
                    pair = item["symbol"]
                    ts = datetime.fromisoformat(item["timestamp"]).timestamp()
                    q = Quote(D(item["bid"]), D(item["ask"]), int(ts))
                    if pair in codes and (pair not in quotes or q.timestamp >= quotes[pair].timestamp):
                        quotes[pair] = q
            if online:
                yield quotes.copy()
