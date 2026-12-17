# CrypTrading

CrypTrading simule des portefeuilles sur les marchés publics de Kraken. Chaque session compare cinq variantes sur les mêmes cotations. Toutes les opérations utilisent un capital fictif.

![Tableau de bord CrypTrading sur ordinateur avec les cours BTC et ETH, le graphique et les cinq stratégies](docs/images/tableau-de-bord-ordinateur.png)

*L’Atlas des cours, en mode clair sur ordinateur. Les captures utilisent des données fictives.*

## Démarrage rapide

Sur macOS ou Linux, installe [uv](https://docs.astral.sh/uv/getting-started/installation/). Le projet utilise Python 3.12 à 3.14.

```sh
git clone https://github.com/w0lf29/CrypTrading.git
cd CrypTrading
uv sync --frozen
```

**Essayer le simulateur hors ligne.** Cette commande rejoue une série de cotations d’exemple et affiche les opérations simulées dans le terminal. Elle fonctionne sans clé d’API.

```sh
uv run --frozen python -m cryptrading replay examples/demo.jsonl
```

**Ouvrir le tableau de bord.** Lance le serveur et ouvre [CrypTrading sur le port 8765](http://127.0.0.1:8765/).

```sh
uv run --frozen python -m cryptrading dashboard
```

Au premier lancement, le tableau de bord s’ouvre sans session ni historique. Pour alimenter les graphiques et lancer une simulation avec les cours Kraken, suis la section [Préparer le tableau de bord](docs/installation.md#préparer-le-tableau-de-bord).

## Sur mobile

<img src="docs/images/tableau-de-bord-mobile.png" width="325" alt="CrypTrading sur mobile avec les cours BTC et ETH, le graphique Bitcoin et les statistiques sur 24 heures">

## Documentation

- [Guide utilisateur en français](docs/guide.fr.md)
- [English user guide](docs/guide.en.md)
- [Installation et commandes](docs/installation.md)
- [Déploiement Docker](docs/docker.md)
