"""Sélection au lancement, puis univers figé pour une comparaison reproductible."""
import json
import re
import time
from pathlib import Path

from . import kraken
from .strategy import HOUR, LOOKBACK, indicators

# Limiter la sélection à des cryptos identifiables également dans les titres RSS.
NAMES = dict(BTC="Bitcoin", ETH="Ethereum", SOL="Solana", XRP="Ripple", ADA="Cardano",
             DOGE="Dogecoin", LINK="Chainlink", AVAX="Avalanche", DOT="Polkadot",
             LTC="Litecoin", ZEC="Zcash", HYPE="Hyperliquid", NEAR="Near Protocol",
             SUI="Sui", TAO="Bittensor", ENA="Ethena", TRX="Tron", ALGO="Algorand",
             ICP="Internet Computer", AAVE="Aave", BCH="Bitcoin Cash", PEPE="Pepe",
             UNI="Uniswap", XLM="Stellar", BNB="Binance Coin", ATOM="Cosmos",
             SHIB="Shiba Inu", XTZ="Tezos", ARB="Arbitrum", APT="Aptos", FIL="Filecoin",
             POL="Polygon", HBAR="Hedera", OP="Optimism", TON="Toncoin", ETC="Ethereum Classic",
             INJ="Injective", XDC="XDC Network", VET="VeChain", DAI="Dai", RENDER="Render",
             ONDO="Ondo", WLD="Worldcoin", FET="Fetch.ai", SEI="Sei", RUNE="Thorchain",
             XMR="Monero", BTT="BitTorrent", KAS="Kaspa", CRV="Curve", GRT="The Graph")
SIZE = 24


def candidates(pairs, tickers, max_spread):
    result = {}
    for key, spec in pairs.items():
        name = spec.get("wsname", "")
        if not name.endswith("/EUR") or spec["status"] != "online" or key not in tickers:
            continue
        base = name.split("/")[0]
        symbol = {"XBT": "BTC", "XDG": "DOGE"}.get(base, base)
        if symbol not in NAMES or symbol == "DAI":
            continue
        t = tickers[key]
        bid, ask = float(t["b"][0]), float(t["a"][0])
        low, high = float(t["l"][1]), float(t["h"][1])
        turnover = float(t["v"][1]) * float(t["p"][1])
        if min(bid, low) <= 0 or turnover < 100000:
            continue
        spread = (ask / bid - 1) * 100
        amplitude = (high / low - 1) * 100
        if not 0 <= spread <= float(max_spread) or not 0.5 <= amplitude <= 60:
            continue
        result[symbol + "/EUR"] = dict(code=spec["altname"], volume_eur=round(turnover),
                                       spread=spread, amplitude=amplitude)
    return dict(sorted(result.items(), key=lambda item: -item[1]["volume_eur"]))


def select(root, max_spread):
    pairs = kraken.public("AssetPairs")
    time.sleep(1.2)
    ranking = candidates(pairs, kraken.public("Ticker"), max_spread)
    hour = int(time.time()) // HOUR * HOUR
    selected = {}
    for pair, item in ranking.items():
        time.sleep(1.25)
        codes = {pair: item["code"]}
        try:
            rows = kraken.recent(pair, 60, hour, codes)
            indicators(rows[-LOOKBACK:], hour)
            if len(rows) < 600:
                continue
            kraken.archive(root, pair, 60, rows, codes)
        except (ValueError, KeyError, OSError) as exc:
            print("Ignorée", pair, exc, flush=True)
            continue
        selected[pair] = item
        print(pair, len(rows), flush=True)
        if len(selected) == SIZE:
            break
    if len(selected) < 10 or not set(kraken.PAIRS) <= selected.keys():
        raise ValueError("Univers trop réduit ou paire témoin absente")
    (root / "selection.json").write_text(json.dumps(dict(hour=hour, markets=selected), indent=2))
    return selected


def train(root):
    """Réserver les 72 dernières heures au diagnostic chronologique, puis réajuster."""
    import numpy as np
    import pyarrow.parquet as pq
    from .ml import HORIZON, Model, vector

    selection = json.loads((root / "selection.json").read_text())
    cutoff = selection["hour"]
    observations = []
    for pair, item in selection["markets"].items():
        rows = pq.read_table(root / (item["code"] + "_60.parquet")).to_pylist()
        count = 0
        for i in range(LOOKBACK, len(rows) - HORIZON + 1):
            t = rows[i]["timestamp"]
            end = rows[i + HORIZON - 1]
            if t + HORIZON * HOUR > cutoff or end["timestamp"] != t + (HORIZON - 1) * HOUR:
                continue
            try:
                point = indicators(rows[i - LOOKBACK:i], t)
            except ValueError:
                continue
            change = float(100 * (end["close"] / rows[i]["open"] - 1))
            observations.append((t, vector(pair, point), change))
            count += 1
        if count < 250:
            raise ValueError(f"Trop peu d'observations pour {pair}")
    ts, x, returns = map(np.asarray, zip(*observations))
    split = cutoff - 72 * HOUR
    fit = ts + HORIZON * HOUR <= split
    test = ts >= split
    trial = Model.fit_arrays(x[fit], returns[fit], int(ts.min()), split)
    y = (returns[test] > 0).astype(float)
    stats = dict(validation=int(test.sum()), trained=int(fit.sum()), total=len(ts),
                 brier=float(np.mean((trial.predict(x[test]) - y)**2)),
                 constant=float(np.mean((trial.prior - y)**2)))
    Model.fit_arrays(x, returns, int(ts.min()), cutoff).save(root / "model.json")
    (root / "validation.json").write_text(json.dumps(stats, indent=2))
    return stats


def enrich(title, assets, tone, universe):
    """Complément lexical local au classement commun, sans appel externe."""
    found = set(assets)
    for pair in universe:
        symbol = pair.split("/")[0]
        if symbol in ("BTC", "ETH"):
            continue
        if (re.search(rf"\b{re.escape(symbol)}\b", title)
                or symbol in NAMES and re.search(rf"\b{re.escape(NAMES[symbol])}\b", title, re.I)):
            found.add(symbol)
    if found - set(assets) and re.search(
            r"\b(hack(?:ed|s)?|exploits?|stolen|outage|halts?|delist(?:s|ed|ing)?|breach|"
            r"drained|hacked|plunges?|collapses?|bankruptcy)\b", title, re.I):
        tone = "negative"
    return sorted(found), tone


def spot_catalog():
    """Paires au comptant cotées en EUR ou USD, avec code REST et symbole WebSocket."""
    result = {"EUR": {}, "USD": {}}
    fiat = {"EUR", "USD", "GBP", "CHF", "AUD", "JPY", "CAD", "NZD", "BRL", "MXN", "ARS"}
    for spec in kraken.public("AssetPairs").values():
        base, _, quote = spec.get("wsname", "").partition("/")
        if (quote not in result or base in fiat or spec.get("status") != "online"
                or not re.fullmatch("[A-Z0-9]{1,24}", base)
                or spec.get("altname") != base + quote
                or not all(k in spec for k in ("ordermin", "costmin", "tick_size", "lot_decimals"))):
            continue
        symbol = {"XBT": "BTC", "XDG": "DOGE"}.get(base, base)
        result[quote][symbol] = spec["altname"]
    return result


def prepare_selection(path, currency, symbols, mode, progress):
    """Entraîner hors des sessions actives. Ne publier que les marchés demandés."""
    catalog = spot_catalog()[currency]
    for symbol in symbols:
        if symbol not in catalog:
            raise ValueError(f"Marché indisponible · {symbol}/{currency}")
    hour = int(time.time()) // HOUR * HOUR
    # Une seule série de 720 h ne fournit pas les 500 observations nécessaires.
    training = list(symbols)
    if len(training) == 1:
        training.append("ETH" if symbols[0] == "BTC" else "BTC")
    markets = {}
    for i, symbol in enumerate(training, 1):
        pair = f"{symbol}/{currency}"
        progress(f"{pair} · {i}/{len(training)}")
        code = catalog[symbol]
        time.sleep(1.25)
        rows = kraken.recent(pair, 60, hour, {pair: code})
        if len(rows) < 600:
            raise ValueError(f"{pair} · historique insuffisant (600 heures requises)")
        try:
            indicators(rows[-LOOKBACK:], hour)
        except ValueError as exc:
            raise ValueError(f"{pair} · {exc}") from exc
        kraken.archive(path, pair, 60, rows, {pair: code})
        markets[pair] = {"code": code}
    progress("Entraînement du modèle")
    selection = path / "selection.json"
    selection.write_text(json.dumps(dict(hour=hour, markets=markets)))
    train(path)
    chosen = {pair: item for pair, item in markets.items() if pair.split("/")[0] in symbols}
    selection.write_text(json.dumps(dict(hour=hour, mode=mode, markets=chosen, training=training)))
