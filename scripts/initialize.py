"""Prepare a fresh data volume and hand control to the dashboard."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from cryptrading import feeds, monitor, news
from cryptrading.engine import PAIRS


def initialize(data):
    root = data / "ai"
    root.mkdir(parents=True, exist_ok=True)
    (data / "router").mkdir(mode=0o700, exist_ok=True)
    model = root / "model.json"
    if not model.exists() or not model.stat().st_size:
        subprocess.run([sys.executable, "-m", "scripts.kraken_archive"], check=True)
        subprocess.run([sys.executable, "-m", "cryptrading", "ai-train"], check=True)
    history = [data / "history" / f"{code}_60.parquet" for code in PAIRS.values()]
    if any(not path.exists() or not path.stat().st_size for path in history):
        subprocess.run([sys.executable, "-m", "cryptrading", "history"], check=True)
    news.open_db(root / "news.sqlite3").close()
    marker = root / feeds.MARKER
    if not marker.exists():
        symbols = "BTC ETH SOL XRP ADA DOGE LINK AVAX DOT LTC ZEC HYPE NEAR SUI TAO ENA TRX ALGO ICP AAVE BCH PEPE UNI XLM"
        monitor.write(marker, json.dumps(feeds.profile(symbols.split(), int(time.time()))))


if __name__ == "__main__":
    initialize(Path("data"))
    os.execv(sys.executable, [sys.executable, "-m", "cryptrading", "dashboard", "--container", "--port", "8766"])
