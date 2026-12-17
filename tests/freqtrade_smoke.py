"""Run inside the Freqtrade image with synthetic candles, without contacting Kraken."""
import pandas as pd,sys
sys.path.insert(0,"/opt/ct/strategies")
from CrypTradingCross import CrypTradingCross
try:
 CrypTradingCross({"dry_run":False})
except ValueError:pass
else:raise AssertionError
strategy=CrypTradingCross({"dry_run":True})
def check(values,expected,broken=False):
 frame=pd.DataFrame({'date':pd.date_range(end='2026-12-17T23:00Z',periods=203,freq='h'),'close':values,'high':values,'low':values,'volume':10})
 if broken:frame.loc[198,'date']=frame.loc[197,'date']
 for method in (strategy.populate_indicators,strategy.populate_entry_trend,strategy.populate_exit_trend):
  frame=method(frame,{'pair':'BTC/EUR'})
 signal=strategy.observations["BTC/EUR"]["signal"]
 print(signal,frame.enter_long.sum(),frame.exit_long.sum())
 assert (signal,frame.enter_long.sum(),frame.exit_long.sum())==expected
check([80]*100+[100]*102+[105],('achat',1,0))
check([100]*203,('vente',0,1))
check(list(range(100,303)),('wait',0,0))
check([80]*100+[100]*102+[105],('unavailable',0,0),True)
