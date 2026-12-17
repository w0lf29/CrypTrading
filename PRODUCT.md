# CrypTrading product scope

CrypTrading compares simulated purchases and sales using public Kraken spot quotes. A user should be able to answer three questions from the dashboard. What does each portfolio hold? Why did it trade or wait? How did its results differ from the reference over a common period?

## Experiments

A session fixes its markets, quote currency, strategy and initial risk settings. Each session starts five independent portfolios with equal simulated capital. Reference applies the strategy and risk rules. Direction adds a probability threshold. Costs tests estimated net edge. News checks negative alerts and feed availability. Combined requires Costs and News. A filter may veto an entry. It cannot initiate a trade.

Keep price data, analysis and portfolio history scoped to the selected session. Never carry the previous session’s decision into the new view. Report missing data explicitly. Separate observed results from estimates based on closed reference trades.

## Operation

The container runs tracking independently of the browser. Users create and start sessions explicitly. Pausing purchases leaves sales and stops active. Stopping tracking leaves positions open without monitoring. An optional supervised campaign also records incidents and daily reports.

Market data and language model availability can vary. Unavailable news blocks new entries for News and Combined. It must not block exits. Keep costs, quotas and provider fallback visible where they affect the user. Notifications are opt-in and shared across sessions.
