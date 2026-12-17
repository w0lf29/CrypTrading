# CrypTrading sur un homelab Linux

## Installation simple pour une nouvelle instance

Depuis la racine des sources, avec Docker Compose v2, lance la commande suivante.

```sh
docker compose -f compose.simple.yaml up -d --build
docker compose -f compose.simple.yaml logs -f dashboard
```

Le premier lancement télécharge les archives publiques Kraken, entraîne le modèle BTC/ETH en EUR sur CPU et charge les cours récents. Attends que le serveur écoute sur le port 8766. Si la préparation échoue, consulte les journaux et vérifie l’accès sortant à Kraken. Le service réessaie au redémarrage. L’image est construite localement.

Ouvre [le tableau de bord](http://127.0.0.1:8766/) depuis l’hôte. Depuis un autre ordinateur, utilise un tunnel SSH avec `ssh -L 8766:127.0.0.1:8766 utilisateur@serveur` puis ouvre la même adresse. L’accès reste limité à la boucle locale.

1. Dans **Paramètres → Intelligence artificielle**, renseigne une clé OpenRouter. Elle est requise comme solution de secours même avec Ollama. Choisis un modèle et enregistre.
2. Dans **Sessions**, crée ta première simulation et démarre-la. Le profil de nouvelles couvre 24 actifs. Les autres actifs reçoivent uniquement les alertes générales.
3. Pour mettre à jour le service, relance la première commande après mise à jour des sources. Le volume `cryptrading-simple_simulation` contient les réglages, les clés, les cours et les portefeuilles. Sauvegarde-le et évite `down -v`.

Cette installation démarre uniquement le tableau de bord et les sessions que tu y lances. Elle utilise un volume distinct des campagnes décrites plus bas. Sur une installation existante, conserve tes fichiers Compose habituels.

## Notifications facultatives

Crée un fichier privé `destinations.json` avec uniquement les services souhaités. Les adresses et jetons restent sur le serveur. Exemple à adapter localement et à conserver hors du dépôt.

```json
{
  "telegram": {"token": "JETON_DU_BOT", "chat_id": "IDENTIFIANT"},
  "discord": {"url": "https://discord.com/api/webhooks/IDENTIFIANT/JETON"},
  "ntfy": {"url": "https://ntfy.example.org/sujet", "token": "JETON"},
  "gotify": {"url": "https://gotify.example.org/message", "token": "JETON_APPLICATION"}
}
```

Le jeton ntfy est facultatif. Utilise une destination privée. Les envois contiennent le nom de la simulation et, selon la catégorie, la variante, la paire, la quantité et le prix, le texte de l’incident ou la date du bilan. Pour Telegram, ouvre d’abord une conversation avec le bot.

Sur l’installation simple, depuis le dossier des sources, copie le fichier dans le volume. Adapte le chemin du fichier privé. Pour les campagnes, retire `-f compose.simple.yaml` afin d’utiliser ta configuration existante. En mode natif, utilise directement `data/ai/destinations.json`.

```sh
docker compose -f compose.simple.yaml exec -T dashboard sh -ec 'umask 077; cat > data/ai/destinations.json' < ~/destinations.json
```

Ouvre **Paramètres → Notifications**, choisis une destination et les catégories à transmettre. Les notifications sont désactivées par défaut. Chaque enregistrement repart des événements suivants. Les transactions concernent toutes les sessions visibles. Seules les campagnes produisent des incidents de supervision et des bilans clôturés. Le service traite un message toutes les dix secondes et réessaie en cas d’échec. Une interruption après réception peut entraîner un doublon.

## Campagnes automatiques sur un homelab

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

Le volume reçoit le modèle et les historiques manquants au premier lancement. Sauvegarder le volume à froid, .env et les secrets séparément. Éviter down -v qui efface les données. Depuis la version 0.7, les suivis démarrés via le tableau de bord reprennent automatiquement après sa mise à jour si leur durée le permet. Vérifie leur état après le redémarrage. Utiliser `docker compose up -d --build --no-deps dashboard` pour laisser les campagnes tourner. Les services de suivi en cours gardent leur ancienne image. Pour mettre leur code à jour, planifier une courte interruption, reconstruire l’image avec `docker compose --profile campaign build campaign` puis recréer les services déjà utilisés avec `docker compose --profile campaign up -d --no-deps --force-recreate campaign multidevises`. Omettre `multidevises` si ce service est absent. Vérifier les journaux et la reprise des cotations.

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

Attendre que la campagne BTC + ETH soit active. Ajouter `:compose.multi.yaml` à la fin de COMPOSE_FILE dans .env. Le service utilise l’image cryptrading:homelab de la campagne principale et lit son cache d’actualités. Sa date de fin est initialement alignée sur celle de cette campagne. Les modifications de durée sont ensuite indépendantes. L’arrêt du collecteur peut rendre le filtre indisponible.

```sh
docker compose up -d multidevises
docker compose logs --tail 30 multidevises
```

## Activer le profil élargi des actualités

Le profil initial utilise les flux de ai.homelab.toml et OpenRouter. Le profil élargi nécessite les deux campagnes automatiques et exactement 24 symboles reconnus dans le panier automatique. Un panier de 10 à 23 actifs peut fonctionner sans ce profil. Les adresses Ollama et la clé sont lues par les services qui collectent les titres. Les onglets Intelligence artificielle et Sources, le classement hybride Ollama et la couverture de tout le panier nécessitent le profil élargi. Activer celui-ci sur les deux campagnes avant de créer des sessions manuelles pour que celles-ci héritent des paramètres. Les sessions manuelles existantes conservent leur profil initial.


Le profil actif est indiqué dans les bilans journaliers et dans la page Actualités.
Les sources actives peuvent ensuite être adaptées dans Paramètres.
Le script `scripts/activate_feeds.py` est destiné à une installation qui possède
déjà les deux campagnes. Dans le dossier du déploiement, la commande suivante
teste les flux et prépare un premier lot dans le cache partagé. Elle consomme des
appels gratuits si des titres attendent un classement.

```bash
docker compose run --rm --no-deps -T dashboard python - < scripts/activate_feeds.py
```

La vérification seule ne modifie pas les marqueurs. Avec `--activate`, le script refuse l’activation si une position est ouverte ou si le profil est déjà installé. Pour activer le profil après vérification, exécuter `docker compose run --rm --no-deps -T dashboard python - --activate < scripts/activate_feeds.py`. Redémarrer les deux collecteurs de cours avec `docker compose --profile campaign restart campaign multidevises`. La surveillance est interrompue pendant ce redémarrage. Conserver les marqueurs datés avec les bases.

## Proxy inverse facultatif

Le tunnel SSH suffit pour un usage privé. Pour un proxy authentifié, ajouter compose.npm.yaml à COMPOSE_FILE. Définir NPM_IP, NPM_ORIGIN (origine HTTPS exacte sans chemin), DASHBOARD_GATEWAY (passerelle du réseau Docker) et DASHBOARD_LAN_IP (adresse de l’hôte) dans .env. Restreindre le port au proxy autorisé. Vérifier la configuration avec `docker compose config --quiet` puis recréer dashboard. Le proxy doit préserver le nom de domaine, transmettre le protocole HTTPS et remplacer X-Real-IP par l’adresse du client. L’application vérifie le proxy et n’autorise que les adresses clientes des réseaux privés configurés ou du réseau Tailscale pris en charge. Le tableau de bord ne fournit pas de comptes utilisateurs.

## Vérifier le fonctionnement

Sélectionne la campagne dans l’en-tête. Contrôle les cotations et la collecte dans État des services. Après une décision horaire, consulte le Journal. Le [guide utilisateur](guide.fr.md) détaille les variantes et la lecture du comparateur.

Dans Paramètres → Sources, les ajouts commencent désactivés. Les modifications sont consignées dans la table `source_changes` de `news.sqlite3`. Les flux ajoutés doivent servir directement du RSS ou Atom en HTTPS public, sans redirection. Telegram lit les textes visibles des derniers messages publics. Pour X, suivre le chapitre [Connecter X](guide.fr.md#x--connecter-x).
