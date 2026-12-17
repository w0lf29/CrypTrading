# Installation et commandes

## Essai hors ligne

Depuis la racine du projet, utiliser Python 3.12 à 3.14 sous Linux ou un système compatible POSIX, avec uv. Le rejeu utilise des données d’exemple et ne nécessite aucune clé.

```sh
uv sync --frozen
.venv/bin/python -m cryptrading replay examples/demo.jsonl
.venv/bin/python -m unittest discover
```

## Préparer le tableau de bord

Pour une [installation Docker simple](docker.md), la préparation est automatique. En mode natif, le tableau de bord démarre sans données. Pour utiliser le duo BTC + ETH en EUR en mode natif ou démarrer les campagnes Docker, prépare le modèle statistique et les cours sur la machine de ton choix. Exécute les trois premières commandes avant de lancer Docker. La quatrième lance le serveur natif uniquement.

Pour un panier personnalisé ou le duo USD sur le serveur natif, le formulaire prépare les données récentes directement auprès de Kraken. Il faut une connexion réseau et suffisamment d’observations pour entraîner le modèle.

```sh
.venv/bin/python -m scripts.kraken_archive
.venv/bin/python -m cryptrading history
.venv/bin/python -m cryptrading ai-train
.venv/bin/python -m cryptrading dashboard
```

Ouvrir [le tableau de bord local](http://127.0.0.1:8765/). Dans Sessions, choisir Nouvelle session puis Démarrer. Le serveur natif utilise par défaut Ollama sur le port 11434. Installer le modèle configuré dans ai.toml ou adapter son nom avant la création. Pour un serveur sans GPU, suivre [la procédure Docker avec OpenRouter](docker.md).

Le tableau de bord permet de piloter les simulations et les fournisseurs partagés. Il ne gère pas de comptes individuels. Réserver son accès aux administrateurs de confiance. Les fournisseurs externes reçoivent les titres publics à classer. Les options payantes peuvent engendrer des frais.

**Suspendre les achats** laisse les sorties et les stops simulés actifs. **Arrêter le suivi**, dans Paramètres → Sessions et risque, interrompt toute surveillance sans vendre les positions. Cette opération est définitive pour une campagne automatique.

## Interface et stockage

Le graphique de marché utilise les clôtures horaires et volumes de Kraken. Quand le suivi reçoit les cours, le prix courant est le milieu entre achat et vente. Les graphiques de portefeuille utilisent les relevés horaires communs aux cinq variantes, dans la limite de 2 160 relevés. Le journal affiche les 168 dernières décisions horaires et les 200 derniers événements par variante. Les historiques complets restent dans les bases SQLite.

Les paramètres des sessions créées dans l'interface se trouvent dans `data/ai/<session>/<stratégie>/risque.toml`, à côté du journal des commandes `commandes.jsonl` et du journal du processus `suivi.log`. Pour retrouver une telle session depuis le terminal, préciser également son fichier de configuration.

```sh
.venv/bin/python -m cryptrading --config data/ai/essai/croisement/risque.toml ai-status --session essai --strategy croisement
```

Le nom affiché peut être différent du nom du dossier. Renommer une session ne déplace pas les fichiers. Le mode, les paires et la devise restent ceux de la création. Le tableau de bord sert les scripts, les styles et les polices localement.

Pour une **session manuelle**, `duree.json` conserve le premier démarrage et la durée totale. Pour une **campagne automatique**, `campagne.json` conserve les bornes. Les rapports sont accessibles depuis la vue d’ensemble. Chaque portefeuille possède sa propre base SQLite. Les sessions partagent le fichier de collecte `data/ai/news.sqlite3`.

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

La commande `ai-news` effectue un passage. Elle est facultative. Chaque suivi manuel lancé par `ai-run` actualise les titres en arrière-plan. Utiliser Ctrl+C pour arrêter ou ajouter `--seconds 60` pour limiter le suivi de marché. L'arrêt attend la fin de la requête RSS ou Ollama en cours. Les stops fictifs dépendent de la réception des prix. Dans un autre terminal, consulter le bilan avec la même stratégie et le même nom de session.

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

Les agents filtrent uniquement les entrées issues de la stratégie. Ils ne créent aucun ordre, ne relèvent aucune limite et n'empêchent ni une sortie ni un stop.

Les cinq bases SQLite sont dans `data/ai/<session>/<stratégie>/`. La session par défaut s'appelle `suivi`. Les tables `decisions` et `journal` gardent respectivement les probabilités, marges et refus par heure puis les événements du simulateur. Le recul horaire est calculé sur les valeurs enregistrées aux décisions. Les gains manqués et les pertes évitées comptent les opérations clôturées par la référence dont l'entrée sur la même paire et la même heure a été bloquée. Un refus peut modifier les opérations suivantes.


Pour conserver une comparaison après modification du modèle, utiliser un autre nom avec `--session essai2`. Conserver une copie du modèle initial pour pouvoir relire la session.

## Données et modèle statistique

**Duo EUR.** La commande `python -m scripts.kraken_archive` lit les séries horaires XBTEUR et ETHEUR dans les archives Kraken en cinq parties. Elle écrit deux Parquet dans `data/archive`. Si l’hébergeur change le découpage ou refuse les lectures partielles, vérifie le message d’erreur avant de continuer. La commande `history` alimente un autre répertoire, `data/history`, pour les cotations récentes.

La commande `ai-train` fonctionne hors ligne avec ces deux archives. Elle exige les 203 heures précédant le 1er janvier 2022 UTC, les bornes de la période 2022–2025 incluse et rejette les interruptions de plus de six heures. Elle remplace `data/ai/model.json`. Conserve une copie avant de réentraîner un modèle utilisé par des sessions existantes. Le contrôle de compatibilité refuse la reprise si l’empreinte a changé.

**Paniers personnalisés et duo USD.** La préparation récupère les séries horaires récentes par marché. Elle requiert au moins 600 bougies par série, dont 203 consécutives en fin de fenêtre, puis au moins 250 observations exploitables par paire. La validation réserve les 72 dernières heures et le modèle final est réajusté sur les données disponibles. Une série courte, trouée ou déséquilibrée peut être refusée. Le modèle du panier et les cours sont conservés dans le dossier de la session.

**Calcul.** Le modèle local est une régression logistique à huit variables. La cible est la hausse brute entre l’ouverture et la clôture de la 24ᵉ heure. Les observations dont la cible est incomplète sont exclues. Le filtre Coûts combine la probabilité et les amplitudes moyennes historiques des hausses et baisses. Il déduit l’écart achat-vente, le glissement et les frais d’un aller-retour théorique. Les sorties anticipées restent possibles.

Le seuil de marge est défini par `min_edge_pct`. Les anciennes dates `recent_start` et `recent_end` restent dans les fichiers IA pour la compatibilité des empreintes. Elles ne pilotent ni l’entraînement ni la durée des sessions. Place l’option globale `--ai-config autre.toml` avant la commande.

## Décisions et risque

Sans option `--strategy`, le mode automatique garde la règle de démonstration du simulateur individuel. Il compare la clôture et l'ouverture de l'heure précédente. Une hausse propose un achat, une baisse une vente, une égalité ne produit aucun ordre. Le moteur mémorise l'heure évaluée, y compris en cas de refus. Deux bougies consécutives clôturées sont requises pour chaque paire dans ce mode.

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

Les cotations arrivent par [WebSocket v2](https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/ticker). Pour le simulateur individuel, les positions, frais, limites et suspensions sont stockés dans `data/paper.sqlite3`. Un seul processus de suivi peut utiliser le même portefeuille à la fois. Les horodatages internes sont en UTC, l’affichage du tableau de bord en heure de Paris. Les bilans journaliers changent de jour à minuit UTC.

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
