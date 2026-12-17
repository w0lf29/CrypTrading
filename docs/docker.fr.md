# Déploiement de CrypTrading

## Installer avec Docker
<!-- chapter: installation -->

Prévois Docker Engine avec Compose v2 et un accès sortant aux registres de paquets, à Kraken, aux sources d’actualités et à OpenRouter. Docker compile le tableau de bord et installe les dépendances Python. Le processus utilise l’UID 10001. Aucun GPU ni installation locale de Python ou de Node.js ne sont nécessaires.

Depuis le dossier contenant `compose.yaml`, lance les commandes suivantes.

```sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f dashboard
```

Sur un volume neuf, le service lit les archives publiques de Kraken, entraîne le modèle BTC/EUR et ETH/EUR, récupère les bougies récentes et initialise le profil d’actualités partagé. Le téléchargement et l’entraînement sur processeur peuvent prendre plusieurs minutes. Quitte les journaux avec Ctrl+C. Vérifie l’état du service avec `docker compose ps`.

Ouvre [le tableau de bord](http://127.0.0.1:8766/) sur l’hôte Docker. Depuis un autre ordinateur, lance `ssh -L 8766:127.0.0.1:8766 utilisateur@serveur` puis ouvre la même adresse localement. Garde le tunnel ouvert pendant la consultation. Toute personne ayant accès au tableau de bord peut gérer toutes les sessions. L’application ne possède pas de système d’authentification.

1. Ouvre **Paramètres → Intelligence artificielle**. Enregistre une clé OpenRouter, même si Ollama est prioritaire. Choisis le routage gratuit ou confirme explicitement un modèle payant et règle son plafond d’appels.
2. Pour utiliser Ollama, indique une adresse privée ou un nom d’hôte joignable depuis le conteneur sur le port 11434. Teste la connexion et sélectionne un modèle installé.
3. Dans **Sessions**, crée une simulation. Vérifie sa devise, ses marchés et ses limites de risque. Clique sur **Démarrer**, confirme et vérifie la dernière cotation dans la vue d’ensemble.

En cas d’échec, consulte les journaux du tableau de bord. Vérifie l’accès aux archives, la résolution DNS, l’espace disque et les droits en écriture sur `/app/data`. Conserve le même nom de projet Compose au redémarrage.

## Exploitation et mises à jour
<!-- chapter: docker -->

### Données persistantes

Le volume nommé `simulation` est monté dans `/app/data`. Il conserve les historiques, les modèles entraînés, les portefeuilles SQLite, les actualités, les identifiants de notification et les réglages des fournisseurs. Protège les sauvegardes comme des secrets. Le projet par défaut s’appelle `cryptrading`. Pour reprendre une installation à tableau de bord unique, arrête ses services, sauvegarde le volume et utilise le nom du projet d’origine avec `docker compose -p PROJET` pour chaque commande. Vérifie le nom réel du volume avant de démarrer. Ne lance jamais deux tableaux de bord sur le même volume.

### Sauvegarde et restauration

Depuis le même dossier, arrête les services qui écrivent dans le volume avant de le copier. Les stops simulés sont inactifs pendant cette interruption.

```sh
umask 077
docker compose --profile campaign stop
docker compose run --rm --no-deps -T dashboard tar -C /app/data -czf - . > simulation.tar.gz
tar -tzf simulation.tar.gz > /dev/null
docker compose up -d
```

Choisis un nouveau nom d’archive à chaque sauvegarde. Pour restaurer, utilise un volume vide dans un autre projet Compose et une archive de confiance. Construis d’abord l’image puis exécute `docker compose run --rm --no-deps -T dashboard tar -C /app/data -xzf - < simulation.tar.gz` avant de démarrer le service. Vérifie les sessions et les soldes. Évite `docker compose down -v` qui supprime le volume.

### Mise à jour

Après la sauvegarde, actualise les sources puis lance `docker compose up -d --build`. Vérifie `docker compose ps`, la fraîcheur des cours et les pauses d’achat. Les suivis démarrés depuis l’interface reprennent sauf arrêt volontaire ou échéance dépassée. Les ordres manqués ne sont pas rejoués. Un changement de nom de projet ou de volume peut donner l’impression que le tableau de bord est vide.

### Campagne supervisée facultative

Après avoir enregistré la clé OpenRouter, lance `docker compose --profile campaign up -d --build` pour ajouter une campagne BTC + ETH en EUR. Elle utilise la stratégie Croisement avec une durée initiale de 30 jours. Ses bilans et incidents apparaissent dans le tableau de bord. Utilise ce même profil pour redémarrer ou mettre à jour les deux services. Après le bilan final, le conteneur de campagne reste en attente sans prendre de nouvelles décisions. L’arrêt depuis les paramètres est définitif. Redémarrer le conteneur laisse la campagne clôturée. Crée une nouvelle session pour une autre expérience.
