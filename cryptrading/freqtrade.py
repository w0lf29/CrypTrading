"""Read only the simulator's public, atomic heartbeat. No bot control channel."""
import json
import math
import time
from pathlib import Path

REPORT = Path("/report/status.json")
PAIRS = ("BTC/EUR", "ETH/EUR")


def amount(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError
    return value


def status():
    try:
        if not REPORT.exists():
            return None
        if REPORT.is_symlink() or REPORT.stat().st_size > 32768:
            raise ValueError
        data = json.loads(REPORT.read_text())
        if data["dry_run"] is not True:
            raise ValueError
        now = int(time.time())
        updated = int(data["updated"])
        markets = []
        for pair in PAIRS:
            row = data["markets"].get(pair)
            signal = "unavailable"
            if row:
                if int(row["hour"]) == now // 3600 * 3600:
                    signal = row["signal"]
                if signal not in ("achat", "vente", "wait", "unavailable"):
                    raise ValueError
            markets.append(dict(pair=pair, signal=signal, close=amount(row["close"]) if row else None,
                                hour=int(row["hour"]) if row else None))
        positions = [dict(pair=p["pair"], stake=amount(p["stake"]), price=amount(p["price"]),
                          since=int(p["since"])) for p in data["positions"] if p["pair"] in PAIRS]
        closed = [dict(pair=t["pair"], ts=int(t["ts"]), profit=amount(t["profit"]))
                  for t in data.get("closed", [])[:5] if t["pair"] in PAIRS]
        return dict(closed=closed, fresh=0 <= now-updated < 90, updated=updated,
                    initial=amount(data["initial"]), cash=amount(data["cash"]),
                    realized=amount(data["realized"]), positions=positions, markets=markets,
                    version=str(data["version"])[:24])
    except (OSError, KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return {"error": True}
