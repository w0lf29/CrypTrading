# CrypTrading

[English guide](docs/guide.en.md) · [Docker in English](docs/docker.en.md) · [Guide en français](docs/guide.fr.md) · [Docker en français](docs/docker.fr.md)

![CrypTrading overview with Bitcoin and Ethereum quotes and a 24-hour BTC/EUR chart](docs/images/overview-en.png)

*English interface with simulated data · Interface en anglais avec données fictives*

<details>
<summary>Portfolio results and mobile view · Résultats des portefeuilles et vue mobile</summary>

![Net returns, fees and equity history for all five simulated portfolios in dark mode](docs/images/portfolios-en.png)

<p align="center">
  <img src="docs/images/candles-en.png" width="320" alt="Mobile dashboard showing hourly BTC/EUR candlesticks and trading volume in dark mode">
</p>

</details>

## English

Compare five simulated portfolios on public Kraken spot markets. Choose BTC and ETH or a basket of up to 24 assets in EUR or USD. Inspect each decision and compare results after simulated trading costs. No exchange credentials or real orders are involved.

With Docker Compose v2, run the following commands from the repository root.

```sh
docker compose up -d --build
docker compose logs -f dashboard
```

The first start downloads Kraken data and trains the baseline model on CPU. Open [the dashboard](http://127.0.0.1:8766/) when the server is ready. Run `docker compose exec dashboard cat data/setup-code` once to retrieve your private setup code. Create the administrator password, then save an OpenRouter key in **Settings → Artificial intelligence**, create a session and select **Start**. Ollama is optional. The dashboard binds to loopback and requires administrator sign-in.

Run an optional [Freqtrade simulation](docs/docker.en.md#freqtrade-simulation) alongside the dashboard.

## Français

Compare cinq portefeuilles fictifs sur les marchés au comptant de Kraken. Choisis BTC et ETH ou un panier de 1 à 24 actifs en EUR ou USD. Consulte les motifs de chaque décision et compare les résultats après frais simulés. Aucune clé Kraken ni aucun ordre réel.

Depuis la racine du dépôt, avec Docker Compose v2, lance les commandes ci-dessus. Au premier démarrage, le conteneur télécharge les cours et entraîne le modèle de référence sur processeur. Ouvre [le tableau de bord](http://127.0.0.1:8766/), récupère le code privé avec `docker compose exec dashboard cat data/setup-code` et crée le mot de passe administrateur. Enregistre une clé OpenRouter dans **Paramètres → Intelligence artificielle**, puis crée une session et clique sur **Démarrer**. Ollama est facultatif. Le tableau de bord écoute sur la boucle locale et exige une connexion administrateur.

Un [bot Freqtrade en simulation](docs/docker.fr.md#freqtrade-en-simulation) peut fonctionner en parallèle du tableau de bord.

## Development

[Changelog](CHANGELOG.md) · [Contributing](AGENTS.md) · [Product scope](PRODUCT.md) · [Interface](DESIGN.md) · [License](LICENSE)
