"""Dry-run adapter for the hourly CrypTrading crossover."""
import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from freqtrade import __version__
from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy

from signals import HOUR, LOOKBACK, indicators


class CrypTradingCross(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1h"
    startup_candle_count = LOOKBACK
    can_short = False
    stoploss = -0.04
    minimal_roi = {}
    process_only_new_candles = True

    def __init__(self, config):
        if config.get("dry_run") is not True:
            raise ValueError("CrypTrading requires dry-run mode")
        super().__init__(config)
        self.observations = {}

    def populate_indicators(self, dataframe, metadata):
        # Only the last closed candle is actionable in this dry-run integration.
        dataframe["ct_signal"] = 0
        if len(dataframe) < LOOKBACK:
            return dataframe
        bars = [
            dict(timestamp=int(row.date.timestamp()), close=Decimal(str(row.close)),
                 high=Decimal(str(row.high)), low=Decimal(str(row.low)))
            for row in dataframe.tail(LOOKBACK).itertuples()
        ]
        hour = bars[-1]["timestamp"] + HOUR
        try:
            side = indicators(bars, hour).signal("croisement")
        except ValueError:
            side = "unavailable"
        dataframe.loc[dataframe.index[-1], "ct_signal"] = {"achat":1, "vente":-1}.get(side, 0)
        self.observations[metadata["pair"]] = dict(
            hour=hour, close=float(bars[-1]["close"]), signal=side or "wait")
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        dataframe["enter_long"] = ((dataframe.ct_signal == 1) & (dataframe.volume > 0)).astype(int)
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        dataframe["exit_long"] = (dataframe.ct_signal == -1).astype(int)
        return dataframe

    def bot_loop_start(self, current_time, **kwargs):
        positions = [dict(pair=t.pair, stake=t.stake_amount, price=t.open_rate,
                          since=int(t.open_date_utc.timestamp()))
                     for t in Trade.get_trades_proxy(is_open=True)]
        history = Trade.get_trades_proxy(is_open=False, close_date=current_time-timedelta(days=30))
        closed = [dict(pair=t.pair, profit=t.close_profit_abs, ts=int(t.close_date_utc.timestamp()))
                  for t in sorted(history, key=lambda x: x.close_date_utc, reverse=True)[:5]]
        snapshot = dict(closed=closed,
            dry_run=True, version=__version__, updated=int(current_time.timestamp()),
            cash=self.wallets.get_free("EUR"), initial=self.config["dry_run_wallet"],
            realized=Trade.get_total_closed_profit(), positions=positions,
            markets=self.observations)
        path = Path("/report/status.json")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(snapshot, allow_nan=False))
        tmp.replace(path)
