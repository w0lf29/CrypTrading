"""Initialise le profil partagé d’une installation Docker autonome."""
import json
import time
from pathlib import Path

from cryptrading import feeds, monitor, news

root = Path("data/ai")
root.mkdir(parents=True, exist_ok=True)
news.open_db(root / "news.sqlite3").close()
marker = root / feeds.MARKER
if not marker.exists():
    symbols = "BTC ETH SOL XRP ADA DOGE LINK AVAX DOT LTC ZEC HYPE NEAR SUI TAO ENA TRX ALGO ICP AAVE BCH PEPE UNI XLM"
    monitor.write(marker, json.dumps(feeds.profile(symbols.split(), int(time.time()))))
