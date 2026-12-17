# Installation et commandes

## Essai hors ligne

Depuis la racine du projet, utiliser Python 3.12 à 3.14 sous Linux ou un système compatible POSIX, avec uv. Le rejeu utilise des données d’exemple et ne nécessite aucune clé.

```sh
uv sync --frozen
.venv/bin/python -m cryptrading replay examples/demo.jsonl
.venv/bin/python -m unittest discover
```

## Préparer le tableau de bord

Les bases, modèles entraînés et historiques sont privés et exclus des sources. Sur une installation neuve, préparer les données **avant** de lancer Docker. Prévoir une connexion Internet, de l’espace pour les archives et une couverture suffisante des dates de backtest.toml.

```sh
.venv/bin/python -m scripts.kraken_archive
.venv/bin/python -m cryptrading history
.venv/bin/python -m cryptrading ai-train
.venv/bin/python -m cryptrading dashboard
```

Ouvrir [le tableau de bord local](http://127.0.0.1:8765/). Dans Sessions, choisir Nouvelle session puis Démarrer. Le serveur natif utilise par défaut Ollama sur le port 11434. Installer le modèle configuré dans ai.toml ou adapter son nom avant la création. Pour un serveur sans GPU, suivre [la procédure Docker avec OpenRouter](docker.md) après les trois commandes de préparation des données.

Le tableau de bord permet de piloter les simulations et les fournisseurs partagés. Il ne gère pas de comptes individuels. Réserver son accès aux administrateurs de confiance. Les fournisseurs externes reçoivent les titres publics à classer. Les options payantes peuvent engendrer des frais.

**Suspendre les achats** laisse les sorties et les stops simulés actifs. **Arrêter le suivi**, dans Paramètres → Sessions et risque, interrompt toute surveillance sans vendre les positions. Cette opération est définitive pour une campagne automatique.

## Interface et stockage

Le graphique de marché utilise les clôtures horaires et volumes de Kraken. Quand le suivi reçoit les cours, le prix courant est le milieu entre achat et vente. Les graphiques de portefeuille utilisent les relevés horaires communs aux cinq variantes, dans la limite de 2 160 relevés. Le journal affiche les 168 dernières décisions horaires et les 200 derniers événements par variante. Les historiques complets restent dans les bases SQLite. La vue Backtests affiche les rapports déjà calculés, y compris les scénarios à coûts dégradés.

Les paramètres des sessions créées dans l'interface se trouvent dans `data/ai/<session>/<stratégie>/risque.toml`, à côté du journal des commandes `commandes.jsonl` et du journal du processus `suivi.log`. Pour retrouver une telle session depuis le terminal, préciser également son fichier de configuration.

```sh
.venv/bin/python -m cryptrading --config data/ai/essai/croisement/risque.toml ai-status --session essai --strategy croisement
```

Les fichiers React compilés, les icônes et la police sont servis localement. Node.js n'est utile que pour modifier l'interface. Après modification des sources dans `dashboard/`, exécuter `npm ci --prefix dashboard` puis `npm --prefix dashboard run build` et recharger l'onglet. Les tests de l'API utilisent HTTPX en mémoire.

## Simulateur en ligne de commande

```sh
# Démonstration déterministe hors ligne, sans modifier le portefeuille
.venv/bin/python -m cryptrading replay

# Essai de 60 secondes sur les cours du marché, avec signaux fictifs
.venv/bin/python -m cryptrading run --auto --seconds 60

# Dernières décisions et dernière valorisation enregistrée
.venv/bin/python -m cryptrading status
```

Pour suivre le marché en continu, lancer `.venv/bin/python -m cryptrading run --auto`. Arrêter avec Ctrl+C. Sans `--auto`, le programme affiche les cotations et surveille les stops des positions existantes. L'affichage indique d'abord le meilleur prix acheteur, puis le meilleur prix vendeur.

**Les stops sont simulés.** Quand le programme est arrêté, le serveur en veille ou le flux indisponible, aucun stop ne peut s'exécuter. Au retour du flux, le moteur réévalue le portefeuille au prix observé. Il ne reconstitue pas les passages de seuil pendant une interruption.

## Comparer les cinq variantes en ligne de commande

Après préparation des données et configuration du fournisseur, lancer les commandes suivantes.

```sh
.venv/bin/python -m cryptrading ai-news
.venv/bin/python -m cryptrading ai-run --strategy croisement
```

Le suivi actualise ensuite les titres en arrière-plan. Utiliser Ctrl+C pour arrêter ou ajouter `--seconds 60` pour limiter le suivi de marché. L'arrêt attend la fin de la requête RSS ou Ollama en cours. Les stops fictifs dépendent de la réception des prix. Dans un autre terminal, consulter le bilan avec la même stratégie et le même nom de session.

```sh
.venv/bin/python -m cryptrading ai-status --strategy croisement
```

Les variantes partagent les mêmes cotations, le même moteur de risque et les mêmes règles de vente. Chaque portefeuille dispose de son propre capital fictif. La commande accepte aussi `--strategy cassure`, valeur par défaut.

| Portefeuille | Condition supplémentaire pour acheter |
|---|---|
| Référence | Aucune |
| Direction | Probabilité estimée de hausse à 24 h strictement supérieure à 50 % |
| Coûts | Marge nette estimée supérieure au seuil de [ai.toml](../ai.toml), fixé à 0,10 % |
| Actualités | Collecte valide et aucune alerte négative récente sur l'actif ou le marché |
| Complet | Les conditions des variantes coûts et actualités sont réunies |

Les agents filtrent uniquement les entrées issues de la stratégie. Ils ne créent aucun ordre, ne relèvent aucune limite et n'empêchent ni une sortie ni un stop. Le filtre directionnel est une comparaison exploratoire ajoutée après le constat d'inactivité du filtre de coûts.

Les cinq bases SQLite sont dans `data/ai/<session>/<stratégie>/`. La session par défaut s'appelle `suivi`. Les tables `decisions` et `journal` gardent respectivement les probabilités, marges et refus par heure puis les événements du simulateur. Le recul horaire est calculé sur les valeurs enregistrées aux décisions. Les gains manqués et les pertes évitées comptent les opérations clôturées par la référence dont l'entrée sur la même paire et la même heure a été bloquée. Un refus peut modifier les opérations suivantes.


Pour conserver une comparaison après modification du modèle, utiliser un autre nom avec `--session essai2`. Conserver une copie du modèle initial pour pouvoir relire la session.

### Modèle statistique

```sh
.venv/bin/python -m cryptrading ai-train
.venv/bin/python -m cryptrading ai-backtest
```

Ces commandes fonctionnent hors ligne si les Parquet requis sont présents. Elles remplacent le modèle ou le rapport courant. L'entraînement utilise les archives de 2022 à 2025 et écarte les cibles incomplètes ou dépassant la date de séparation. La régression logistique régularisée utilise huit variables, dont les écarts entre moyennes, la distance aux extrêmes récents, le RSI et l'identité de la paire. La cible est la hausse brute entre l'ouverture suivante et la clôture 24 heures plus tard. Le fichier `data/ai/model.json` contient les paramètres numériques et les moyennes calculées à l'entraînement.

L'agent de décision pondère les amplitudes moyennes historiques des hausses et baisses par la probabilité prévue, puis applique les frais, le glissement et l'écart achat-vente sur un aller-retour théorique. Cette estimation simplifiée ignore les sorties anticipées. Le simulateur applique les règles de sortie réelles de chaque stratégie. Le score de Brier mesure la moyenne des erreurs quadratiques des probabilités. Plus il est bas, meilleure est la prévision.

La première fenêtre reprend janvier à septembre 2026, déjà étudiés en phase 2. La deuxième utilise du 26 novembre au 15 décembre 2026 inclus dans `data/history`, avec 203 heures de préparation. Ces dates sont ajustables dans [ai.toml](../ai.toml). Sur une nouvelle installation, il faut disposer des bougies correspondantes ou définir une nouvelle fenêtre couverte par les données locales. L'option globale `--ai-config autre.toml` se place avant la commande.

## Backtests


```sh
# Étude hors ligne. Le test final reste exclu par défaut.
.venv/bin/python -m cryptrading backtest

# Reproduire aussi le test final, sans toucher à la base de simulation
.venv/bin/python -m cryptrading backtest --final

# Suivi fictif sur les cours courants, avec un portefeuille distinct par stratégie
.venv/bin/python -m cryptrading --db data/cassure.sqlite3 run --auto --strategy cassure
.venv/bin/python -m cryptrading --db data/croisement.sqlite3 run --auto --strategy croisement
```

Le fichier [backtest.toml](../backtest.toml) fixe les dates UTC, les contraintes de marché, l’écart achat-vente et le multiplicateur de coûts. La configuration de risque est celle du simulateur. Les options `--plan`, `--history` et `--output` après `backtest` permettent de changer de paramètres, de données et de destination. Chaque exécution remplace les rapports des périodes demandées dans le dossier choisi.

### Règles fixées avant le test final

Chaque heure, le moteur utilise les 203 dernières heures clôturées sans interruption. Il extrait les clôtures 4 h alignées sur minuit UTC. Les deux stratégies n'achètent que si la moyenne mobile simple des 20 dernières clôtures 4 h dépasse celle des 50 dernières. Elles vendent dès que ce filtre devient défavorable.

| Stratégie | Entrée supplémentaire requise | Autre sortie |
|---|---|---|
| Cassure | Clôture 1 h supérieure au plus haut des 48 heures précédentes | Clôture sous le plus bas des 24 heures précédentes |
| Croisement | La moyenne 12 h franchit la moyenne 36 h à la hausse et le RSI de Cutler sur 14 variations dépasse 50 | Moyenne 12 h inférieure ou égale à la moyenne 36 h |

Le moteur de risque garde le dernier mot. Les ordres du backtest sont simulés à l'ouverture suivant la clôture du signal. Le suivi direct utilise la première cotation fraîche après réception des données, y compris en cas de démarrage en cours d’heure. Le backtest vérifie les stops à l'ouverture puis à l'aide du plus bas horaire. Une ouverture sous le seuil utilise le prix d'ouverture. Sinon, le franchissement est compté au seuil en fin de bougie, avant glissement et frais. L’ordre des transactions intra-horaires et la profondeur du carnet restent inconnus.

Les trous ne sont pas comblés. Un trou bloque les signaux jusqu'à reconstruction de la fenêtre complète. Les stops restent surveillés pour les actifs cotés. Au-delà de six heures manquantes consécutives, le test s’arrête. Le comparatif inclut les euros sans rendement et l'achat-conservation de deux positions dimensionnées par les mêmes budgets initiaux, sans stop. Le rapport donne aussi une estimation ajustée à l'exposition moyenne observée, uniquement à titre descriptif.

Chaque période repart du capital initial avec un portefeuille vide. Les cours antérieurs servent uniquement au calcul des indicateurs. Toutes les positions sont vendues à la fin de chaque période. Les périodes d'étude et de test sont indépendantes. Les résultats de 2026 sont désormais connus. Une nouvelle stratégie ajustée sur ces résultats nécessitera une autre période de validation.

### Reconstituer les données sur une nouvelle installation

Lancer `.venv/bin/python -m scripts.kraken_archive` depuis la racine pour lire les deux CSV horaires dans les [archives publiques de Kraken](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data). L'import utilise des requêtes HTTP partielles, vérifie les CRC des CSV et écrit les deux fichiers Parquet. La version utilisée se termine le 30 septembre 2026, avec les CRC `93dbf864` pour XBTEUR et `fa10aefa` pour ETHEUR. Le découpage public en cinq parties peut évoluer. Les historiques récents de `data/history` restent séparés.

## Décisions et risque

Sans option `--strategy`, le mode automatique garde la règle de démonstration de la phase 1. Il compare la clôture et l'ouverture de l'heure précédente. Une hausse propose un achat, une baisse une vente, une égalité ne produit aucun ordre. Le moteur mémorise l'heure évaluée, y compris en cas de refus. Deux bougies consécutives clôturées sont requises pour chaque paire dans ce mode.

Pour tester un aller-retour isolé, exécuter les deux commandes successivement.

```sh
.venv/bin/python -m cryptrading --db data/essai.sqlite3 run --buy BTC/EUR --seconds 15
.venv/bin/python -m cryptrading --db data/essai.sqlite3 run --sell BTC/EUR --seconds 15
```

- Le portefeuille par défaut contient 1 000 € fictifs. Chaque achat utilise le prix vendeur augmenté du glissement. La vente utilise le prix acheteur diminué du glissement. Les prix sont arrondis au pas défavorable. Les frais sont appliqués à chaque transaction. Les hypothèses de 0,40 % et 0,10 % par côté sont réglables dans [config.toml](../config.toml).
- La quantité est arrondie vers le bas après prise en compte du budget de perte au stop, de la somme des risques initiaux ouverts, des liquidités, de l'exposition totale et du plafond par actif. Les règles de marché proviennent de [Kraken AssetPairs](https://docs.kraken.com/api-reference/market-data/get-tradable-asset-pairs). Une seule position par actif est possible. Les ventes à découvert sont refusées.
- Les ordres sont exécutés intégralement au prix modélisé. La profondeur du carnet, les exécutions partielles, les ordres en attente et la latence ne sont pas simulés. Le stop est testé à chaque mise à jour fraîche du prix acheteur. Un saut de prix peut dépasser le budget visé.
- Une cotation absente, périmée ou incohérente bloque les nouveaux achats. Une autre position avec une cotation valide garde son stop actif. La valorisation utilise les prix acheteurs sans anticiper les frais de sortie. La baisse journalière est calculée depuis la dernière valorisation précédant le changement de jour UTC. La pause journalière prend fin au changement de jour. La suspension depuis le sommet reste active dans cette base.
- Les profils disponibles sont `prudent`, `modere` et `dynamique`. Les valeurs sont détaillées dans [le guide](guide.fr.md). Les paramètres explicites de la section `[limits]` du fichier TOML ont priorité. Pour comparer une nouvelle configuration, utiliser une copie du fichier et une base distincte. Un portefeuille existant conserve ses paramètres d'origine.

```sh
.venv/bin/python -m cryptrading --config autre.toml --db data/autre.sqlite3 run --auto
```

## Historique et persistance

Les cotations arrivent par [WebSocket v2](https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/ticker). Les positions, frais, limites, suspensions et décisions sont stockés dans `data/paper.sqlite3`. Un seul processus de suivi peut utiliser le même portefeuille à la fois. Les horodatages internes sont en UTC, l'affichage en heure de Paris.

```sh
# Créer ou actualiser les quatre fichiers Parquet de data/history
.venv/bin/python -m cryptrading history

# Exemple avec un fichier OHLCVT Kraken sans en-tête, déjà décompressé
.venv/bin/python -m cryptrading import-csv BTC/EUR 60 XBTEUR_60.csv
```

La commande `history` charge les bougies récentes de 60 et 240 minutes via [l'API OHLC](https://docs.kraken.com/api-reference/market-data/get-ohlc-data). La dernière ligne en formation est écartée. Le mode automatique actualise uniquement les fichiers horaires. Pour étendre la période, utiliser les [archives CSV de Kraken](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data). Choisir le fichier correspondant à la paire et à l'intervalle. Les imports fusionnent par horodatage, la dernière valeur importée ayant priorité. Les périodes absentes sont comptées sans inventer de prix. Effectuer les imports hors suivi automatique.


## Développement et partage

Les guides Markdown dans docs sont également compilés dans le tableau de bord. Après modification, exécuter `npm ci --prefix dashboard` puis `npm --prefix dashboard run build`. Les scénarios navigateur de dashboard/test-*.cjs nécessitent Playwright, DASHBOARD_URL et deux campagnes de démonstration initialisées. Les tests Python fonctionnent hors ligne.

Exécuter `python3 scripts/export_public.py` puis décompresser `dist/CrypTrading-source.zip` dans un dossier vide pour préparer un dépôt GitHub. Examiner les fichiers avant publication. Garder les paramètres de déploiement dans .env ou un fichier *.local.yaml, les clés dans secrets et les données dans data. Ne jamais publier une sauvegarde du serveur.
