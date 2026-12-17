# CrypTrading sur un homelab Linux

Cette configuration crée une campagne fictive indépendante de 30 jours. Le volume
`cryptrading-homelab_simulation` conserve les cinq portefeuilles et les rapports.
Préparer les historiques et le modèle selon le [guide d’installation](installation.md) avant de démarrer. Aucun GPU n’est requis. Les fichiers de configuration ci-dessous s’utilisent depuis la racine du projet.

## Préparation

Prévoir Docker Engine avec Compose v2, une connexion sortante à Kraken, aux flux
RSS et à OpenRouter, et une [clé OpenRouter](https://openrouter.ai/keys).
Sur Linux avec Docker classique, le processus du conteneur utilise l’UID 10001.
Le dossier privé protège le secret sur l’hôte. Adapter les permissions en cas de
remappage des UID ou de Docker rootless.

```bash
install -d -m 700 secrets
read -rs -p "Clé OpenRouter " cle
printf '\n'
(umask 077 && printf '%s' "$cle" > secrets/openrouter_api_key)
unset cle
sudo chown 10001 secrets/openrouter_api_key
sudo chmod 400 secrets/openrouter_api_key

sudo install -d -o 10001 -m 700 secrets/router
test -s data/ai/model.json && test -s data/history/XBTEUR_60.parquet && test -s data/history/ETHEUR_60.parquet
```

## Configuration privée

Créer un fichier `.env` local avec ce contenu pour Docker Compose sous Linux. Il prépare le stockage des réglages IA et permet de démarrer la campagne à la demande. Laisser les adresses vides pour démarrer avec OpenRouter seul.

```ini
COMPOSE_FILE=compose.yaml:compose.homelab.yaml:compose.ollama.yaml
OLLAMA_LAN_IP=
OLLAMA_TAIL_IP=
OLLAMA_MODEL=gemma3:4b
```

Ces valeurs initialisent le volume neuf. Après activation du profil élargi décrite plus bas, Paramètres → Intelligence artificielle permet de modifier les adresses, le modèle et la clé. Le service dashboard écrit dans secrets/router et campaign le lit. Protéger ce dossier comme une clé. Ne pas exposer Ollama sur Internet. Pour utiliser un nom local ou Tailscale, vérifier la résolution et le routage depuis les deux conteneurs. Si nécessaire ajouter un fichier compose.local.yaml avec les extra_hosts des deux services à COMPOSE_FILE.

## Démarrage

Depuis ce même dossier, définir la fonction pour le terminal courant. Vérifier
la lecture de la clé sans l’afficher avant de lancer les 30 jours.

```bash
cryptrading_compose() {
  docker compose --profile campaign "$@"
}
cryptrading_compose config --quiet
cryptrading_compose up -d --build --wait dashboard
cryptrading_compose exec dashboard python -c 'from cryptrading.openrouter_provider import api_key; assert api_key(), "Clé illisible"'
```

Après ces vérifications, démarrer le suivi. L’acceptation réelle de la clé sera
vérifiée lors du premier lot de titres.

```bash
cryptrading_compose up -d campaign
cryptrading_compose ps
cryptrading_compose logs --tail 60 campaign
cryptrading_compose exec dashboard python -m cryptrading.campaign status
```

Depuis un poste client, remplacer utilisateur et serveur pour ouvrir le tunnel.

```bash
ssh -N -L 8766:127.0.0.1:8766 utilisateur@serveur
```

Ouvrir [le tableau de bord](http://127.0.0.1:8766/). Fermer le tunnel ne coupe
pas le suivi. L’interface de commande reste liée à la boucle locale du serveur.

## Fonctionnement et limites

- Les deux conteneurs utilisent `restart: unless-stopped`. Activer Docker au démarrage
  de l’hôte. L’échéance inclut les interruptions. Les stops restent fictifs et
  aucun ordre manqué n’est rejoué.
- Après clôture, le conteneur de campagne reste inactif pour éviter une boucle
  de redémarrages. Consulter le bilan final dans le tableau de bord.
  Pour arrêter les conteneurs en conservant les données, utiliser
  `cryptrading_compose down` sans `-v`. Pour reprendre avant l’échéance, utiliser `cryptrading_compose up -d dashboard campaign`.

Le volume reçoit le modèle et les historiques manquants au premier lancement. Sauvegarder le volume à froid, .env et les secrets séparément. Éviter down -v qui efface les données. Avant de mettre à jour le tableau de bord, arrêter proprement les sessions manuelles puis les relancer. Utiliser `docker compose up -d --build --no-deps dashboard` pour laisser les campagnes tourner.

## Ajouter la campagne Multicrypto

Préparer le panier dans un répertoire neuf depuis la racine du projet. Les marchés sont classés par volume après contrôle du spread, de l’amplitude et de l’historique. Il faut au moins dix marchés dont BTC et ETH. Le modèle est réajusté après un diagnostic sur les 72 dernières heures.

```sh
.venv/bin/python - <<'PYTHON'
from pathlib import Path
from cryptrading import universe
root = Path("data/multi-prep")
root.mkdir(parents=True, exist_ok=False)
universe.select(root, 0.30)
print(universe.train(root))
PYTHON
```

Attendre que la campagne BTC + ETH soit active. Ajouter `:compose.multi.yaml` à la fin de COMPOSE_FILE dans .env. Le service réutilise l’image du tableau de bord et lit le cache d’actualités de la campagne principale. Sa date de fin est alignée sur celle de cette campagne. L’arrêt du collecteur peut rendre le filtre indisponible.

```sh
docker compose up -d multidevises
docker compose logs --tail 30 multidevises
```

## Activer le profil élargi des actualités

Le profil initial utilise les flux de ai.homelab.toml et OpenRouter. Les onglets Intelligence artificielle et Sources, le classement hybride Ollama et la couverture de tout le panier nécessitent le profil élargi. Activer celui-ci sur les deux campagnes avant de créer des sessions manuelles pour que celles-ci héritent des paramètres. Les sessions manuelles existantes conservent leur profil initial.


Le profil actif est indiqué dans les bilans journaliers et dans la page Actualités.
Les sources actives peuvent ensuite être adaptées dans Paramètres.
Le script `scripts/activate_feeds.py` est destiné à une installation qui possède
déjà les deux campagnes. Dans le dossier du déploiement, la commande suivante
teste les flux et prépare un premier lot dans le cache partagé. Elle consomme des
appels gratuits si des titres attendent un classement.

```bash
docker compose run --rm --no-deps -T dashboard python - < scripts/activate_feeds.py
```

Le script refuse l’activation si une position est ouverte ou si le profil est déjà installé. Pour activer le profil après vérification, exécuter `docker compose run --rm --no-deps -T dashboard python - --activate < scripts/activate_feeds.py`. Redémarrer les deux collecteurs de cours avec `docker compose --profile campaign restart campaign multidevises`. La surveillance est interrompue pendant ce redémarrage. Conserver les marqueurs datés avec les bases.

## Proxy inverse facultatif

Le tunnel SSH suffit pour un usage privé. Pour un proxy authentifié, ajouter compose.npm.yaml à COMPOSE_FILE. Définir NPM_IP, NPM_ORIGIN (origine HTTPS exacte sans chemin), DASHBOARD_GATEWAY (passerelle du réseau Docker) et DASHBOARD_LAN_IP (adresse de l’hôte) dans .env. Restreindre le port au proxy autorisé. Vérifier la configuration avec `docker compose config --quiet` puis recréer dashboard. Le proxy doit remplacer les en-têtes transmis par le client et préserver le nom de domaine.

## Comparateur, décisions et sources

Le comparateur aligne jusqu’à quatre sessions sur les heures de décision communes
des 30 derniers jours. Les rendements sont recalés au premier relevé. Les ventes
gagnantes sont comptées après commissions, y compris si l’achat précède la période.
La référence achat-conservation répartit le capital à parts égales entre actifs
sans rééquilibrage. Elle inclut frais et glissement mais ignore le spread et les
minimums d’ordre. Les intervalles incomplets sont signalés dans la vue.

Dans Agents IA ou Journal, cliquer sur la paire d’une décision pour voir les
valeurs mémorisées, les contrôles et les événements du même instant. Les anciennes
décisions peuvent manquer d’informations sur le modèle et les articles associés.
Le bilan des titres négatifs utilise les clôtures disponibles sur le panier de la
session affichée et ne constitue pas un test contrôlé des modèles.

Paramètres → Sources gère les flux communs. Les suggestions et ajouts démarrent
désactivés. L’observation classe les titres sans veto. Standard applique la durée
estimée. Renforcée double les durées des nouveaux titres négatifs, au maximum six
heures. Un échec de lecture d’une source avec veto rend le filtre indisponible.
Les changements sont datés dans la table source_changes de news.sqlite3.
Les URL RSS ajoutées doivent servir directement du RSS ou Atom en HTTPS public,
sans redirection. Telegram lit les textes des derniers messages publics visibles.
Pour les comptes X, suivre le chapitre [Connecter X](guide.fr.md#x--connecter-x).
