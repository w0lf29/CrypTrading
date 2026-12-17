# CrypTrading deployment

## Install with Docker
<!-- chapter: installation -->

Use Docker Engine with Compose v2 and outbound access to package registries, Kraken, news sources and OpenRouter. The image builds the dashboard, installs Python dependencies and runs as UID 10001. The host needs neither a GPU nor a local Python or Node.js installation.

From the directory containing `compose.yaml`, run the following commands.

```sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f dashboard
```

On a fresh volume the service reads the public Kraken archives, trains the BTC/EUR and ETH/EUR model, downloads recent candles and initializes the shared news profile. The initial download and CPU training may take several minutes. Exit the log view with Ctrl+C. Check readiness with `docker compose ps`.

Open [the dashboard](http://127.0.0.1:8766/) on the Docker host. From another machine, run `ssh -L 8766:127.0.0.1:8766 user@server` and open the same address locally. Keep the tunnel open while using the dashboard. Use HTTPS behind a proxy and restrict access to authorized users.

### First sign-in and recovery

Once the service is ready, run `docker compose exec dashboard cat data/setup-code` on the server. Enter this single-use code and choose a password of 12 to 256 characters. Keep both private. One administrator controls all sessions. Sign-in expires after 12 hours or a dashboard restart. Sign out under Settings → General.

If you forget the password, run `docker compose exec dashboard mv data/admin.json data/admin.previous` on the server, then `docker compose restart dashboard`. Retrieve the new code and set a new password. Restarting briefly interrupts manual tracking. Docker health checks use `/health`.

### First simulation

1. Open **Settings → Artificial intelligence**. Save an OpenRouter key, even if Ollama is the primary service. Choose the free routing option or explicitly confirm a paid model and set its call limit.
2. Optionally connect Ollama using a private address or hostname reachable from the container on port 11434. Test the connection and choose an installed model.
3. In **Sessions**, create a simulation. Review its currency, markets and risk limits. Click **Start** and confirm. Check the latest quote in the overview.

If startup fails, check the dashboard logs for archive access, DNS errors, disk space and volume permissions. The runtime needs write access to `/app/data`. Use the same Compose project name when restarting.

## Operate and update
<!-- chapter: docker -->

### Persistent data

The named volume `simulation` is mounted at `/app/data`. It includes price history, trained models, SQLite portfolios, news, notification credentials and provider settings. Protect backups as secrets. A clean deployment uses the project name `cryptrading`. To reuse a previous single-dashboard installation, first stop its services, back up its volume and use its original project name with `docker compose -p PROJECT` for every command. Check the actual volume name before starting. Never point two dashboard instances at the same volume.

### Session backups

Under **Settings → Backups**, check the selected session. **Back up now** creates a downloadable ZIP. **Transactions CSV** exports all purchases and sales across the five portfolios with UTC timestamps. Automatic backups are on by default. Every 15 minutes the server checks for unarchived sessions without a snapshot in the last 24 hours. The default is seven copies per session. Choose 1 to 30. The next snapshot applies this limit to manual and automatic copies together.

**Restore** or **Import a session** creates a separate stopped copy with purchases paused. Restored campaigns are closed. Duplicate one to start again with fresh capital. Only ZIPs signed by this installation with `data/backup.key` are accepted, up to 256 MiB. Provider keys, passwords and shared settings are excluded. Each SQLite database is copied separately. Stop all services and back up the entire volume for a simultaneous snapshot of all data.

### Volume backup and restore

Run from the same directory. Stop all writers before copying the volume. Simulated stops are inactive during this interval.

```sh
umask 077
docker compose --profile campaign stop
docker compose run --rm --no-deps -T dashboard tar -C /app/data -czf - . > simulation.tar.gz
tar -tzf simulation.tar.gz > /dev/null
docker compose up -d
```

Use a new archive name for each backup. To restore, use an empty volume in a separate Compose project and a trusted backup. Build the image first, then run `docker compose run --rm --no-deps -T dashboard tar -C /app/data -xzf - < simulation.tar.gz` before starting the service. Check the session list and balances. Avoid `docker compose down -v`, which removes the volume.

### Updates

After backing up, update the source checkout and run `docker compose up -d --build`. Check `docker compose ps`, the latest quotes and any purchase pauses. Tracking started in the dashboard resumes unless explicitly stopped or expired. No missed orders are replayed. A changed project name or a different volume can make the dashboard appear empty.

### Optional supervised campaign

After saving the OpenRouter key, run `docker compose --profile campaign up -d --build` to add one supervised BTC + ETH campaign in EUR. It uses the crossover strategy and starts with a 30-day deadline. Its reports and incidents appear in the dashboard. Use the same profile when restarting or updating both services. Once the final report is complete, the campaign container waits for shutdown without making new decisions. Ending the campaign in Settings is permanent. Restarting its container leaves a completed campaign closed. Create a new session for another experiment.

## Freqtrade simulation
<!-- chapter: freqtrade -->

The optional `freqtrade` profile runs one independent bot on Kraken spot markets BTC/EUR and ETH/EUR. No exchange keys are required. No control port is published. The dashboard reads a shared JSON report through a read-only mount. A separate `bot_data` volume holds the bot database.

From the project directory, start the services and check the logs.

```sh
docker compose --profile freqtrade up -d --build
docker compose logs --tail 40 freqtrade
```

Open **Services → Freqtrade** to check the report time and the last closed candle for each market. A link under **Sessions** opens the same view. The panel appears after the first report and stays visible if the bot stops. After 90 seconds without an update, amounts reflect the last snapshot and signals are hidden. Missing hourly data makes a signal unavailable.

### Reading results

- The bot starts with €1,000 in simulated funds and allocates €50 per entry, with two open positions at most. The simulated stop is 4% below entry. Simulated fees are 0.40% per side.
- Each hour, Crossover uses the same technical rules as CrypTrading on 203 closed candles. Freqtrade simulates fills. A sell signal without a position does not create a transaction.
- Available cash reflects free euros. Realized P&L covers closed positions since this database was created. The panel lists the latest five sales in the past 30 days. Unrealized gains and losses are excluded.
- Session risk limits, AI filters and news do not apply to the bot. Its capital and results remain separate from the five-portfolio ranking.

### Stop and resume

The CrypTrading pause and stop buttons apply only to the selected session. Stop the bot with `docker compose --profile freqtrade stop freqtrade`. Resume with `docker compose --profile freqtrade up -d freqtrade`. Simulated stops are inactive during downtime. Keep the same project name and the `bot_data` volume to retain positions. CrypTrading session backups and the `/app/data` archive exclude this volume. Back it up separately while the bot is stopped.
