# CrypTrading guide

## sessions · Sessions

A **mode** defines the assets. A **session** combines a mode, strategy, risk settings and history. Each session compares five independent simulated portfolios. No real orders are sent.

### Choose a session

Use the header selector to switch views while other sessions keep running. Sessions groups experiments by mode. The pencil changes the display name while preserving the original identifier, positions and history. Refreshing keeps your page and session in this tab, discards unsaved edits and closes confirmations.

### Create an experiment

**1. Pick a mode and currency.** Choose BTC + ETH or search 1–24 available Kraken spot assets under Multicrypto. EUR and USD use their own markets. Changing currency clears the basket without converting amounts. Use Settings on each Sessions row to review the saved limits and markets.

Custom baskets and USD sessions train on recent data. Each market needs at least 600 hourly candles and 203 consecutive recent hours. Single-asset training also uses BTC or ETH without trading it. BTC + ETH in EUR retains the historical model. Assets outside the extended news profile receive market-wide alerts only.

**2. Choose a name.** Try “Conservative crossover 4%”. Use up to 64 characters without slashes or backslashes. Names must be unique within the same mode and strategy.

**3. Select a strategy.** Crossover detects accelerating trends. Breakout looks for a close above a recent high. See Signals for the exact rules.

**4. Check the provider and risk.** Depending on the installation, pick a provider here or under AI settings. The form starts with the selected session’s values. Profiles replace several limits. Review capital, cap in the session currency, asset allocation and stop distance separately.

**5. Create and start.** Creating initializes five balances and selects the new session. Press Start and confirm. Check service status and the latest quote. Funds can remain in cash until a signal qualifies.

> The form creates a new experiment. The selected session panel controls the existing tracker. To compare stop distances, start two sessions with identical settings except for the stop and compare a common period.

### Change the duration

In Settings → Sessions and risk, **Current session** shows saved markets and limits. Select Change duration, choose whole hours or days and check the new end time in Paris before saving. From Sessions, open Settings then Manage this session. The change only affects the selected session.

Duration starts at the first launch, including pauses. A day is 24 hours. To extend a 30-day campaign by a week, enter 37 days. The end must be in the future. Completed campaigns stay closed. Extending Multicrypto alone does not extend its shared news collector.

**New session** has a separate form and budget. Manual sessions can run without a deadline. At expiry monitoring and stops cease without selling holdings. Extend the duration or select No end date, then Start to resume.

## parametres · Settings

**Settings** opens **General**. Reloading preserves the tab in the address. Switching the header session changes which saved portfolio settings you see.

| Tab | Purpose | Scope |
|---|---|---|
| General | Language, theme, version and display time zone | This browser |
| Sessions and risk → Current session | Inspect markets, costs and limits, edit duration or stop tracking | Selected session |
| Sessions and risk → New session | Choose mode, currency, markets, strategy, risk and duration | New simulation |
| AI | Ollama connection and model, OpenRouter key, model and paid limit | Shared collection |
| Sources | Feeds, public accounts and alert weights | Shared collection |

The AI and Sources tabs require the extended profile for the selected session. The base installation uses `ai.toml`. See [Docker](docker.md). With no sessions, open New session, create one and start tracking. Duration is capped at 87,600 hours.

## suivi · Pause and stop

In the header, **Pause purchases** blocks entries for all five portfolios. Quotes, valuations, sales and simulated stops continue while valid prices arrive. The pause survives restarts. Resuming removes only the manual pause.

**Stop tracking** is under Settings → Sessions and risk in the selected session panel. Check the name before confirming. Tracking ends without selling positions. History remains available.

**Sessions.** Open a row’s settings to duplicate its markets, risk settings and total duration with a fresh balance and no positions. Archive inactive sessions or finished campaigns. Restore them from Archives without restarting tracking.

**AI agents.** Expand a portfolio under Purchase decisions for hourly counts per pair. Submitted buys may still fail risk checks. Execution rejections include sales. Each filter veto is matched to a closed reference trade entered in the same UTC hour on the same pair. Manual pauses are excluded. Avoided losses and missed gains use reference sizes after fees. Different exposures and timing limit the estimate.

**Manual sessions** can restart using Start. Tracking started from the dashboard since version 0.7 resumes on server restart unless stopped or expired. Downtime counts and paused purchases stay paused. Manage command-line trackers from their terminal.

**Automatic campaigns** resume after service restarts until their deadline. Interruptions count towards the selected duration. Ending a campaign from settings is permanent. Create another session to start again.

> Simulated stops require live monitoring and fresh quotes. Missed prices are never replayed. Closing the browser leaves the server running.

The BTC + ETH campaign collects news for Multicrypto. Without another compatible collector, stopping it eventually blocks News and Full entries in Multicrypto.

## notifications · Notifications

Open **Settings → Notifications** and select one destination for all sessions. Delivery is off by default. A check mark identifies saved destinations.

- **Telegram** requires a bot token and a numeric chat ID or public @channel. Start a conversation with the bot or give it permission to post.
- **Discord** requires the full channel webhook URL on discord.com.
- **ntfy** requires an HTTPS topic URL and an optional token. Use a private topic.
- **Gotify** requires an HTTPS endpoint ending in `/message` and an application token.

Choose events and save. Simulated trades include the session, portfolio, pair, quantity and price. Only monitored campaigns produce incidents and report notices. Each save starts with new events. The server processes one message every ten seconds and retries failures. Interrupted delivery can result in duplicates.

Replace credentials by entering all fields again. Saved secrets remain on the server. Select Disabled and save to keep credentials without sending messages. Delete removes the selected credentials after confirmation and stops delivery if that destination was active.

## risque · Risk limits

### Budget

**Starting capital** is allocated separately to each portfolio. With €1,000 each variant starts with €1,000.

**Risk per purchase** targets the loss at the stop. At 0.25% of €1,000 this is €2.50. Stop distance, fees and slippage determine quantity.

**Total risk** caps initial risks across open positions. With a 0.50% cap on €1,000 and €3 already at risk, €2 remains.

**Stop distance** sets the trigger below entry. A 4% stop on €100 triggers near €96. A price gap can produce a larger loss.

### Exposure

**Euro cap** and **total exposure** limit capital committed to new entries. The lower of the cap in the session currency and the percentage of current equity applies, less the value of existing holdings.

**Exposure per asset** limits each pair at entry. Each portfolio can hold one position per pair. Price rises may later push exposure above the cap without forcing sales.

With €1,000, 20% exposure and a €150 cap, €100 already invested leaves at most €50 before other limits. The engine rounds quantity down and rejects orders below market minimums.

### Automatic suspensions

**Daily loss** uses the last valuation before the UTC day changed. Hitting this limit blocks that portfolio’s purchases until the next UTC day.

**Drawdown** measures the decline from peak equity. A fall from €1,200 to €1,140 is 5%. Hitting this limit permanently blocks entries in this portfolio database, even after manual resume.

**Profiles** set risk per purchase, exposure, daily loss and drawdown respectively. Conservative uses 0.25%, 20%, 1%, 5%. Moderate uses 0.5%, 40%, 2%, 8%. Dynamic uses 1%, 60%, 3%, 12%. The form sets total risk to twice the risk per purchase.

> Estimates use starting capital. Live budgets change with equity. Limits cannot guarantee a maximum loss.

## signaux · Signals and orders

Decisions use 203 consecutive completed hourly candles. A candle summarizes one price period. Moving averages use closing prices. The 20-period average of four-hour candles must exceed the 50-period average, otherwise the strategy signals a sale.

**Crossover.** The hourly 12-period average must cross above the 36-period average with Cutler RSI over 14 changes above 50. Staying above does not trigger a new entry. Returning to or below the slow average signals a sale.

**Breakout.** A close above the previous 48-hour high signals a purchase. Closing below the previous 24-hour low signals a sale.

**Processing order.** Sales happen first. The standard EUR pair requires both markets. Custom baskets and the USD pair rank eligible assets by decreasing net edge. Missing data can exclude an asset from the current decision. A missing quote on a holding prevents new purchases and preserves the last complete valuation.

**Execution.** Portfolio filters, fresh quotes, market minimums and risk limits apply. The spread is the gap between ask and bid. Defaults reject purchases above a 0.30% spread and apply 0.40% fees and 0.10% adverse slippage per side. Stops use fresh bids between hourly decisions. Sales require holdings. Fills assume full execution without order book depth.

## portefeuilles · Five portfolios

All variants share the strategy and starting limits. Entry filters change subsequent holdings and available cash.

**Reference** uses technical signals and risk controls as the baseline.

**Direction** requires an estimated probability above 50% of a gross price increase over 24 hours. A small rise may still fail to cover costs.

**Costs** requires enough estimated edge after fees, spread and slippage. The dashboard shows the session threshold in this chapter.

**News** requires a working filter with no applicable negative market or asset alert. Positive news alone cannot trigger a purchase.

**Full** requires both Costs and News to pass. Direction remains a separate experiment.

## analyse · Reading results

**Overview.** Selecting a pair changes the chart and analysis for this browser tab. The line can include a live midpoint. Candles, extremes, volumes and the multi-asset grid use completed hours.

**Portfolios.** Equity includes cash and holdings valued at bid before future exit fees. Return uses the starting capital of that portfolio in the session currency.

**Compare.** Select one to four sessions over 24 hours, 7 days or 30 days. At least two hourly decisions shared by every variant in every selected session are required. The window ends at the last common hour, which may be old for stopped sessions.

- Returns start at zero at the first common observation. A portfolio that fell from 1,000 to 950 before that observation and recovered to 969 shows +2% here and −3.10% in Portfolios.
- Maximum drawdown uses hourly peaks within the window. Risk checks also run between hourly decisions.
- Trades and fees cover activity after the first observation through the last. Winning sales include both fees even if the purchase predates the window.
- Buy and hold uses equal weights, fees and slippage on entry and exit, excluding spreads and minimum sizes. Missing closes hide this benchmark. Selecting a row toggles its curve.

**AI agents and Activity.** The summary shows the latest Full decision for the selected pair and the current news sentiment. Open a decision by selecting its pair. Review the signal, filter and recorded execution. The risk engine may refuse a proposed trade. Older decisions may lack article references.

**Reports.** Automatic campaigns produce daily and final reports. Manual sessions retain their activity and portfolio history.

## ia · AI and sources

A statistical model estimates direction and edge. A language model classifies public headlines. Shared settings can affect multiple sessions.

**Ollama.** Enable it, enter a private IPv4 address or hostname without a protocol or port, and test. The server tries LAN then Tailscale on port 11434. Names must resolve inside the container. Select an installed model and save. Local analyses use no OpenRouter quota.

**OpenRouter.** The hybrid setup falls back when local inference is unavailable or invalid. Disabling Ollama uses OpenRouter alone. Select automatic free routing, a free model or a paid model with explicit confirmation. Review pricing before saving. Existing keys stay hidden.

**Quota.** Free routing schedules 50 attempts per UTC day across sessions sharing the volume, including failed attempts and fallback. The provider may reject requests earlier. A batch may wait for a time slot even with remaining quota.

**Paid models.** Choose a daily paid call limit before confirming billing in AI settings. The initial 50 attempts per UTC day are shared by all paid models and sessions. Failed attempts count. Free fallback has its own counter. Costs vary with token usage.

**Source weights.** Observation classifies without a direct veto. Standard uses the estimated alert duration. Enhanced doubles new negative alerts up to six hours. A failed veto source or a pending batch can make the filter unavailable.

**Sources.** Check active feeds under Settings → Sources before adding a public X account or Telegram channel. Suggestions remain inactive until confirmed. Access depends on server connectivity. Only collected headlines and messages are classified. Negative alerts may affect one asset or the entire market.

## aide · Troubleshooting

**No purchases.** Check tracking, pause, price freshness, 203 hours of history, signals, filters and risk limits. Check Activity for refusals. Resuming purchases leaves automatic limits in place.

**News unavailable.** Check service status, last collection, source errors, pending batches, quota and collector. The server profile polls every ten minutes and expires after 50 minutes. Only News and Full block purchases in this case.

**Creation failed.** Check the name, positive values, trained model and provider key. Custom baskets need enough recent market data. BTC + ETH in EUR requires the historical model. See [Installation](installation.md) and [Docker](docker.md).

**Preferences.** General settings includes theme, language and version. Browser preferences are local. Provider settings are shared. Restrict access to people authorized to control all sessions.

## x · Connect X

Create or select an app in the [X Developer Console](https://developer.x.com/). Copy its **Bearer Token** from **Keys and tokens**. Check [Recent Search access](https://docs.x.com/x-api/posts/search/quickstart/recent-search), [credits and spending limits](https://docs.x.com/x-api/getting-started/pricing).

> Reads can incur charges even with local inference or observation mode. Never paste the token into chat, a source field or version control.

Run the first block below as an administrator in Bash from the deployment directory. Enter the raw token at the hidden prompt. Adjust UID 10001 if Docker uses remapped IDs.

```bash
(
  set -eu
  umask 077
  mkdir -p secrets
  read -rsp "Bearer Token X " token
  printf '\n'
  test -n "$token"
  tmp=$(mktemp secrets/.x.XXXXXX)
  trap 'rm -f "$tmp"' EXIT
  printf '%s' "$token" > "$tmp"
  unset token
  chown 10001 "$tmp"
  chmod 400 "$tmp"
  mv "$tmp" secrets/x_bearer_token
)
```

Append **:compose.x.yaml** to the existing COMPOSE_FILE in .env on Linux. Preserve all other files. If using -f flags, append -f compose.x.yaml instead.

Recreating the services briefly interrupts tracking and simulated stops. Restart manual sessions afterwards. For manual-only setups, recreate and check dashboard alone. These commands check readability without displaying the token.

```bash
docker compose --profile campaign config --quiet &&
docker compose --profile campaign up -d --no-deps --force-recreate dashboard campaign
docker compose exec -T dashboard python -c 'from cryptrading.sources import token; assert token()'
docker compose --profile campaign exec -T campaign python -c 'from cryptrading.sources import token; assert token()'
```

In **Settings → Sources**, select X, add @account, choose Observation and enable it. Check collection status and X billing. Only a successful fetch confirms access. Each poll requests up to ten posts per enabled account, excluding replies and reposts. Disable the account to stop reads.

## reel · Live trading

> CrypTrading only simulates trades. No action converts a portfolio into a funded account or sends an order.

Manual trades placed separately on an exchange are outside the simulator. Its stops cannot protect them.

Automation would require a separate execution engine using [Kraken’s private API](https://docs.kraken.com/api/docs/rest-api/add-order/), isolated capital, one selected variant, protected credentials without withdrawal rights, independent limits, partial fill handling and reconciliation after outages. Test recovery, duplicate prevention and handling of outstanding orders before any activation. Never enter exchange credentials in AI or source settings.
