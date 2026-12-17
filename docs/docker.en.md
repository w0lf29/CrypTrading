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

Open [the dashboard](http://127.0.0.1:8766/) on the Docker host. From another machine, run `ssh -L 8766:127.0.0.1:8766 user@server` and open the same address locally. Keep the tunnel open while using the dashboard. Anyone with access can manage all sessions. The app does not provide user authentication.

1. Open **Settings → Artificial intelligence**. Save an OpenRouter key, even if Ollama is the primary service. Choose the free routing option or explicitly confirm a paid model and set its call limit.
2. Optionally connect Ollama using a private address or hostname reachable from the container on port 11434. Test the connection and choose an installed model.
3. In **Sessions**, create a simulation. Review its currency, markets and risk limits. Click **Start** and confirm. Check the latest quote in the overview.

If startup fails, check the dashboard logs for archive access, DNS errors, disk space and volume permissions. The runtime needs write access to `/app/data`. Use the same Compose project name when restarting.

## Operate and update
<!-- chapter: docker -->

### Persistent data

The named volume `simulation` is mounted at `/app/data`. It includes price history, trained models, SQLite portfolios, news, notification credentials and provider settings. Protect backups as secrets. A clean deployment uses the project name `cryptrading`. To reuse a previous single-dashboard installation, first stop its services, back up its volume and use its original project name with `docker compose -p PROJECT` for every command. Check the actual volume name before starting. Never point two dashboard instances at the same volume.

### Backup and restore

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
