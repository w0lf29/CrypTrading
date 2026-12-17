# Changelog

## 0.9.0

- Require administrator sign-in. On first access, retrieve the one-time setup code with `docker compose exec dashboard cat data/setup-code` and choose a password.
- Use `/health` for container health checks. Access to simulation data requires authentication.
- Add signed session snapshots, automatic retention, restore as a separate stopped copy and CSV transaction exports.
- Verify Python tests, translation keys, documentation and Docker builds in CI. Publish a GitHub release when a new version passes on main.

## 0.8.0

- Build the UI in Docker and provide a single Compose setup with an optional supervised campaign.
- Include English and French user and deployment guides.

## 0.7.1

- Manage notification credentials from Settings and use consistent browser icons.

## 0.7.0

- Resume dashboard tracking on restart, duplicate and archive sessions, inspect filter outcomes and configure event notifications.
