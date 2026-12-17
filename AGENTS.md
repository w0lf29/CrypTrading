# Contributing to CrypTrading

Write Git commit subjects and bodies in English, including merges, reverts and releases. Keep engineering notes in English. Maintain the English and French user guides together.

## Boundaries

- Keep all portfolios simulated. Use public market data only. Never add exchange trading credentials to a provider form.
- Treat session identifiers, saved configuration, model fingerprints and SQLite files as persistent data. Test upgrades against a disposable volume. Never use live credentials in tests.
- Keep environment-specific addresses, tokens, generated bundles, database files and deployment overrides out of Git and the Docker build context.

## Working on the project

Run commands from the repository root. Read PRODUCT.md for trading behavior and DESIGN.md for interface conventions.

- Run the offline suite with `uv run --frozen python -m unittest discover`.
- Build the UI with `npm --prefix dashboard ci` and `npm --prefix dashboard run build`. Edit the sources under dashboard and docs. Docker generates the same bundles and fonts in a separate build stage.
- Check `docker compose --profile campaign config --quiet` and build the dashboard image. Use a fresh project name and an unused host port for an isolated smoke test.
- For browser tests, provide Playwright, a browser and DASHBOARD_URL. Set CT_BROWSER_STATE to a private Playwright storage state file for a disposable authenticated test instance. Keep the file outside the repository. The session and comparison scenarios require populated simulation data. Keep requests that modify state mocked.
- Update both languages when controls, defaults or deployment steps change. Keep section identifiers in sync with dashboard/Guide.jsx and in-app links.
