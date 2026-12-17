# Guide de CrypTrading

## sessions · Sessions

Le **mode** définit comment choisir les actifs. Le panier est fixé à la création de la session. Une **session** associe cette liste à une stratégie, des limites de risque et un historique. Chaque session compare cinq portefeuilles fictifs indépendants. Aucun ordre réel ne part vers Kraken.

### Consulter une session

Le sélecteur de l’en-tête change la session affichée. Les autres suivis continuent. La page Sessions regroupe les expériences par mode. Le bouton Paramètres de chaque ligne affiche le panier, les limites, les frais et le modèle actif sans changer de session. Le crayon change le nom affiché en conservant les positions, l’historique et l’identifiant interne.

Le navigateur conserve la page dans l’adresse et la sélection dans l’onglet. Une actualisation abandonne les saisies non enregistrées et ferme les confirmations. Elle ne relance aucune opération.

### Créer une comparaison

**1. Choisis le mode et la devise.** Dans Sessions, clique sur Nouvelle session. BTC + ETH suit ces deux actifs. Multicrypto permet de chercher de 1 à 24 symboles parmi les marchés au comptant Kraken disponibles en EUR ou USD. Changer la devise efface le panier en préparation. Le capital et les plafonds saisis sont exprimés dans la nouvelle devise, sans conversion. Les prix proviennent des paires correspondantes.

Le serveur vérifie les historiques, dont 600 bougies horaires au minimum et 203 heures consécutives récentes, avant de créer un panier personnalisé. Si une paire est incompatible, retire-la et réessaie. Le modèle est entraîné sur les données récentes pour chaque panier personnalisé et pour BTC + ETH en USD. Pour une seule crypto, BTC ou ETH complète l’échantillon d’entraînement sans être négocié. Le duo EUR utilise le modèle historique. Les résultats des modèles ne sont donc pas directement comparables.

Les cryptos hors du profil d’actualités élargi bénéficient des alertes générales du marché. Le formulaire précise les symboles sans analyse dédiée.

**2. Donne un nom explicite.** Par exemple « Croisement prudent 4 % ». Utilise 64 caractères au maximum, sans barre oblique ni barre inversée. Le nom doit être unique pour la même stratégie dans le même mode.

**3. Choisis la stratégie.** Croisement attend une accélération de la tendance. Cassure cherche le franchissement d’un sommet récent. Le chapitre Signaux détaille les conditions exactes.

**4. Vérifie le fournisseur et le risque.** Selon l’installation, le fournisseur se choisit ici ou dans Intelligence artificielle. Les champs reprennent les réglages de la session affichée. Choisir un profil modifie plusieurs limites. Vérifie aussi le capital, le plafond dans la devise choisie, la limite par actif et le stop.

**5. Crée puis démarre.** Créer la session initialise cinq soldes et sélectionne la nouvelle session. Clique ensuite sur Démarrer et confirme. Vérifie l’état des services et l’heure de la dernière cotation. Les fonds peuvent rester en liquidités plusieurs jours en attendant un signal.

> Le formulaire prépare une nouvelle simulation. La fiche Session actuelle concerne le suivi existant. Pour tester une autre stratégie ou modifier le risque, crée une session distincte.

### Choisir ou modifier la durée

Dans **Paramètres → Sessions et risque**, la vue **Session actuelle** présente les marchés et les limites enregistrées. Depuis Sessions, ouvre Paramètres sur la ligne voulue puis Gérer cette session. Utilise **Modifier la durée**, choisis des heures ou des jours entiers, vérifie la date de fin en heure de Paris et enregistre. La modification concerne uniquement la session affichée.

La durée totale est comptée depuis le premier démarrage, pauses et interruptions comprises. Un jour vaut 24 heures. Par exemple, pour prolonger de 7 jours une campagne de 30 jours, saisis 37 jours. Une échéance passée est refusée. Une campagne terminée reste clôturée. La limite de saisie est de 87 600 heures, soit 3 650 jours. Modifier une campagne ne décale pas la fin de l’autre. Si la collecte de BTC + ETH se termine avant Multicrypto, les variantes dépendantes des actualités peuvent manquer de titres.

**Nouvelle session** ouvre un formulaire distinct avec son propre budget prévisionnel. Une session manuelle peut rester sans échéance ou s’arrêter à la fin de la durée choisie. À l’échéance, le suivi et les stops cessent sans vente des positions. Pour la relancer, prolonge sa durée ou choisis Sans échéance puis Démarrer.

### Faire un test comparable

Pour isoler l’effet du stop, démarre deux sessions avec le même mode, la même stratégie et le même capital. Change uniquement la distance du stop. Compare la même période et note tout changement de sources ou de modèle.

## parametres · Paramètres

Un clic sur **Paramètres** ouvre **Général**. Si tu actualises la page, tu restes dans l’onglet indiqué par l’adresse. Pour revenir à une session, sélectionne-la dans l’en-tête.

| Onglet | Ce que tu peux changer | Portée |
|---|---|---|
| Général | Langue et thème. Tu y trouves aussi la version et le fuseau d’affichage. | Ce navigateur |
| Sessions et risque → Session actuelle | Durée, arrêt du suivi. Le panier, les frais et les limites sont consultables. | Session sélectionnée |
| Sessions et risque → Nouvelle session | Mode, devise, actifs, nom, stratégie, durée, risque et, selon l’installation, fournisseur | Nouvelle simulation |
| Intelligence artificielle | Connexion et modèle Ollama, clé, modèle et plafond payant OpenRouter | Collecte partagée |
| Sources | Flux, comptes publics et effet des alertes | Collecte partagée |

**Onglets absents.** Intelligence artificielle et Sources apparaissent avec le profil élargi de la session sélectionnée. L’installation de base lit les réglages du fournisseur dans `ai.toml`. Pour installer le profil élargi, consulte [Serveur Docker](docker.md).

**Sans session.** Dans Sessions et risque, commence par Nouvelle session. Le formulaire ne modifie aucun portefeuille existant. Une fois la session créée, démarre son suivi pour recevoir les décisions horaires.

**Dupliquer ou archiver.** Dans Sessions, ouvre les paramètres de la ligne. Dupliquer préremplit une nouvelle simulation avec les marchés, la durée totale et les réglages de risque. Modifie le nom puis valide. Le capital repart de sa valeur initiale, sans positions ni historique. Archiver masque une session à l’arrêt ou une campagne terminée. Restaurer dans Archives la rend visible sans démarrer le suivi.

**Décisions d’achat.** Dans Agents IA, ouvre une variante pour compter les décisions par paire et par heure. Un achat transmis peut encore être refusé par le moteur de risque. Les refus à l’exécution incluent les ventes. Pour chaque veto du filtre, la comparaison recherche un achat de la référence sur la même paire et la même heure UTC. Seules les positions revendues sont comptées, frais déduits. Par exemple, 2/5 signifie que deux des cinq veto ont une opération comparable clôturée. Les pertes évitées et gains manqués utilisent la taille de la position de référence. La pause manuelle est exclue. Les écarts de capital, d’exposition et de calendrier limitent cette estimation.

## notifications · Notifications

Dans **Paramètres → Notifications**, choisis une destination commune à toutes les sessions. Les notifications sont désactivées par défaut. Les services déjà configurés sont repérés par une coche.

- **Telegram** utilise le jeton du bot et l’identifiant numérique du chat ou le nom public du canal avec @. Ouvre une conversation avec le bot ou autorise-le à publier dans le canal.
- **Discord** utilise l’adresse complète du webhook du salon, de la forme `https://discord.com/api/webhooks/123/jeton`.
- **ntfy** utilise l’adresse HTTPS complète du sujet et un jeton facultatif. Choisis un sujet privé.
- **Gotify** utilise l’adresse HTTPS terminée par `/message` et le jeton de l’application.

Choisis les événements puis clique sur **Enregistrer**. Les achats et ventes simulés indiquent la session, la variante, la paire, la quantité et le prix. Les incidents et les avis de bilan concernent uniquement les campagnes supervisées. Chaque enregistrement démarre avec les prochains événements, sans reprendre les précédents. Le service traite un message toutes les dix secondes et réessaie en cas d’échec. Une interruption après réception peut entraîner un doublon.

**Remplacer les identifiants** demande de remplir à nouveau tous les champs du service. Les valeurs enregistrées restent sur le serveur. **Désactivées** puis **Enregistrer** arrête les envois et conserve les destinations. **Supprimer** efface les identifiants après confirmation et coupe les envois si la destination était active.

## suivi · Pause et arrêt

Dans l’en-tête, **Suspendre les achats** s’applique aux cinq portefeuilles de la session sélectionnée. Les cours, valorisations, ventes sur signal et stops continuent tant que le suivi reçoit des cours valides. La pause persiste au redémarrage. Reprendre les achats retire seulement cette pause manuelle.

**Arrêter le suivi** se trouve dans Paramètres → Sessions et risque, dans la fiche de la session sélectionnée. Vérifie son nom et confirme. Aucun ordre de vente n’est simulé à cette occasion. L’historique reste consultable.

**Session manuelle.** Le bouton Démarrer permet de reprendre. Un suivi démarré depuis le tableau de bord en version 0.7 ou ultérieure reprend au redémarrage du serveur, sauf arrêt volontaire ou échéance dépassée. Les interruptions comptent dans la durée et les achats suspendus restent suspendus. Un suivi lancé depuis un terminal se gère depuis ce terminal.

**Campagne automatique.** Elle reprend après un redémarrage tant que son échéance n’est pas passée et que son service est actif. Les interruptions comptent dans la durée prévue. L’arrêt demandé depuis les paramètres clôt définitivement la campagne. Crée une autre session pour recommencer.

> Les stops sont simulés. Ils cessent pendant un arrêt ou une interruption de cotation. Les prix manqués ne sont pas rejoués. Fermer le navigateur laisse les suivis du serveur en marche.

Dans le déploiement à deux campagnes, BTC + ETH collecte les titres pour Multicrypto. Sans autre collecte compatible, arrêter la première finit par bloquer les achats Actualités et Complet de la seconde. Les autres variantes poursuivent leur suivi.

## risque · Limites de risque

### Lire le budget

**Capital initial** donne le solde de départ dans la devise choisie à chacun des cinq portefeuilles. Avec 1 000 €, chaque variante dispose de 1 000 €. Les résultats se comparent séparément.

**Risque par achat** fixe la perte visée si le stop est atteint. À 0,25 % de 1 000 €, le budget de perte est de 2,50 €. La quantité achetée dépend de la distance au stop, des frais et du glissement.

**Risque cumulé** limite la somme des risques initiaux des positions ouvertes. À 0,50 % de 1 000 €, il reste 2 € de budget si les positions existantes mobilisent déjà 3 €.

**Distance du stop** place le seuil sous le prix d’entrée. Pour une entrée à 100 € et un stop de 4 %, le seuil est proche de 96 €. Le moteur vend au cours acheteur disponible après déclenchement. Un saut de prix peut accroître la perte.

### Limiter le capital engagé

**Plafond engagé** impose un montant maximal dans la devise choisie. **Exposition totale** fixe un pourcentage de la valeur actuelle du portefeuille. Le moteur applique le plus petit des deux plafonds aux nouveaux achats et déduit la valeur des positions ouvertes.

**Exposition par actif** limite la part allouée à une paire lors de l’achat. Une seule position est possible par paire et par portefeuille. Les hausses de cours peuvent ensuite dépasser les plafonds sans vente forcée.

Avec 1 000 €, une exposition totale de 20 % et un plafond de 150 €, le portefeuille peut engager au plus 150 €. Si 100 € sont déjà engagés, il reste au maximum 50 € avant les autres contraintes. Le moteur arrondit la quantité vers le bas et refuse les ordres trop petits.

### Suspensions automatiques

**Perte journalière** compare la valeur du portefeuille à sa dernière valorisation avant le changement de jour UTC. Une fois le seuil atteint, les achats de ce portefeuille restent bloqués jusqu’au jour UTC suivant.

**Recul depuis le sommet** compare la valeur au plus haut enregistré. Passer de 1 200 € à 1 140 € représente 5 % de recul. Atteindre la limite bloque durablement les achats dans cette base, même après une reprise manuelle.

**Profils** dans l’ordre risque par achat, exposition totale, perte journalière et recul. Prudent applique 0,25 %, 20 %, 1 % et 5 %. Modéré applique 0,5 %, 40 %, 2 % et 8 %. Dynamique applique 1 %, 60 %, 3 % et 12 %. Le formulaire propose un risque cumulé égal au double du risque par achat.

> Les estimations affichées utilisent le capital initial. En cours de suivi, les budgets évoluent avec la valorisation. Les seuils ne garantissent aucune perte maximale.

## signaux · Signaux et ordres

Les stratégies utilisent 203 heures consécutives clôturées. Les décisions sont horaires. Une bougie résume les prix d’une période. Une moyenne mobile est la moyenne des dernières clôtures. Sur les bougies de quatre heures, la moyenne sur 20 périodes doit dépasser celle sur 50. Sinon la stratégie propose une vente.

**Croisement.** La moyenne horaire sur 12 heures doit passer de dessous ou à égalité à strictement au-dessus de celle sur 36 heures. Le RSI de Cutler sur 14 variations doit dépasser 50, ce qui indique que les hausses dominent. Une moyenne courte qui reste au-dessus ne crée pas un nouveau croisement. Retour à égalité ou en dessous pour vendre.

**Cassure.** Une clôture au-dessus du plus haut des 48 heures précédentes propose un achat. Une clôture sous le plus bas des 24 heures précédentes propose une vente.

**Exécution.** Un signal passe par les filtres du portefeuille, la validité des cours, les minima de marché et les limites de risque. Le spread est l’écart entre le prix vendeur et le prix acheteur. Par défaut, au-delà de 0,30 %, l’achat est refusé. Les frais simulés sont de 0,40 % et le glissement défavorable de 0,10 % par côté.

**Ordre de traitement.** Le moteur traite les ventes avant les achats. Le duo EUR classique attend les deux marchés. Pour les paniers personnalisés et le duo USD, les paires disponibles sont évaluées par marge nette décroissante. Une paire sans historique exploitable ou sans prix frais peut manquer une décision. Si le prix d’une position ouverte manque, les nouveaux achats sont bloqués et la dernière valorisation complète est conservée.

Les stops sont contrôlés sur les cotations fraîches entre deux décisions horaires. Les ventes exigent une position détenue. La simulation suppose une exécution intégrale et ignore la profondeur du carnet.

## portefeuilles · Cinq portefeuilles

Tous partagent la stratégie et les limites de départ. Seul le filtre d’entrée varie. Une première décision différente change les liquidités et les opportunités suivantes.

**Référence** applique les règles techniques et les contrôles de risque. C’est le témoin.

**Direction** exige une probabilité de hausse brute à 24 heures strictement supérieure à 50 %. Une légère hausse peut rester insuffisante pour couvrir les frais.

**Coûts** exige une marge estimée suffisante après frais, écart et glissement. Le seuil de la session figure dans ce chapitre du tableau de bord.

**Actualités** exige un filtre disponible et aucune alerte négative applicable au marché ou à la paire. Un titre positif ne déclenche aucun achat.

**Complet** combine Coûts et Actualités. Une seule condition manquante suffit à refuser l’entrée. Le filtre Direction reste une expérience séparée.

## analyse · Lire les résultats

**Vue d’ensemble.** Choisir une paire modifie le graphique et l’analyse affichée. La sélection est mémorisée par session dans l’onglet. La courbe peut inclure le dernier prix médian entre achat et vente. Les bougies, les extrêmes, le volume et les variations de la grille Multicrypto utilisent les heures clôturées. Un tiret indique une valeur indisponible.

**Portefeuilles.** La valeur additionne les liquidités et les positions au prix acheteur, avant les futurs frais de vente. La performance nette compare cette valeur au capital initial du portefeuille, dans la devise de la session. Une opération ouverte peut donc faire varier la performance avant toute vente.

**Comparateur.** Choisis une à quatre sessions et une période de 24 h, 7 jours ou 30 jours. Seules les heures de décision communes aux cinq variantes de toutes les sessions sélectionnées sont conservées. Il en faut au moins deux. La période se termine à la dernière heure commune, qui peut être ancienne si une session est arrêtée.

- Chaque courbe part de 0 % au premier relevé commun. Un portefeuille passé de 1 000 € à 950 € avant ce relevé puis remonté à 969 € affiche +2 % dans le comparateur et −3,10 % dans Portefeuilles.
- Le repli maximal mesure la pire baisse depuis un sommet de la fenêtre, sur les relevés horaires. Le moteur de risque vérifie aussi les prix entre ces relevés.
- Les opérations et les frais couvrent les achats et ventes après le premier relevé et jusqu’au dernier inclus. Une vente gagnante tient compte des frais des deux côtés, même si l’entrée précède la fenêtre.
- Achat-conservation répartit le capital à parts égales entre actifs. La courbe inclut frais et glissement à l’entrée et à la sortie, sans spread ni minimum d’ordre. Elle disparaît si une clôture manque. Cliquer sur une ligne masque sa courbe sans changer le classement.

**Agents IA et Journal.** Le résumé décrit la dernière décision de Complet pour la paire choisie. Le sentiment reflète la collecte actuelle. Pour savoir ce qui s’est passé à une heure précise, sélectionne la paire dans une ligne de décision. Vérifie le signal, le filtre puis les événements enregistrés. Une proposition peut encore être refusée par le moteur de risque. Les anciennes décisions peuvent manquer de références aux articles.

**Bilans et incidents.** Les campagnes automatiques produisent des rapports journaliers et un bilan final. Les sessions manuelles restent consultables dans Portefeuilles, Comparateur et Journal.

## ia · IA et sources

Le modèle statistique local estime la direction et la marge. Le modèle de langage classe les titres publics. Les réglages de collecte partagés peuvent donc modifier plusieurs sessions en même temps.

**Ollama.** Active le service, saisis un nom ou une IPv4 privée sans protocole ni port et teste la connexion. Le serveur tente le réseau local puis Tailscale sur le port 11434. Un nom doit être résolu depuis le conteneur. Choisis un modèle installé puis enregistre. Les analyses locales ne consomment pas le quota OpenRouter.

**OpenRouter.** Dans le profil hybride, le service prend le relais si le modèle local est indisponible ou renvoie une réponse invalide. Désactiver Ollama utilise uniquement OpenRouter. Choisis le routage gratuit automatique, un modèle gratuit ou un modèle payant avec confirmation explicite. Vérifie le tarif avant d’enregistrer. Le champ de remplacement laisse la clé actuelle masquée.

**Quota.** Le profil gratuit répartit 50 tentatives par jour UTC entre les sessions du volume. Les erreurs et les tentatives de secours comptent. Le fournisseur peut refuser un appel plus tôt. Un lot peut attendre le prochain créneau même si le total quotidien reste inférieur à 50.

**Modèles payants.** Dans Paramètres → Intelligence artificielle, choisis un modèle payant et règle le plafond quotidien avant de confirmer la facturation. La limite initiale de 50 tentatives est modifiable. Elle est commune à toutes les sessions et à tous les modèles payants. Changer de modèle ne la remet pas à zéro. Les échecs comptent et le secours gratuit utilise le compteur gratuit distinct. Une limite d’appels ne garantit pas un montant maximal de dépenses.

**Poids des sources.** Observation classe les titres sans bloquer directement un achat. Standard applique la durée estimée de l’alerte. Renforcée double la durée des nouvelles alertes négatives, avec un maximum de six heures. Un échec de lecture d’une source Standard ou Renforcée rend le filtre indisponible. Des titres encore en attente de classement peuvent aussi retarder la validation de la collecte.

**Sources.** Dans Paramètres → Sources, vérifie les flux actifs avant d’ajouter un compte X ou une chaîne Telegram publique. Les suggestions restent inactives avant validation. La disponibilité dépend des accès du serveur. L’analyse se limite aux titres et messages collectés. Une alerte négative peut concerner un actif ou tout le marché.

## aide · Dépannage

**Aucun achat.** Vérifie dans cet ordre le démarrage, la pause, la fraîcheur des cours, les 203 heures requises, le signal, le filtre et les limites. Un refus est consigné dans le journal. Reprendre les achats ne contourne aucune limite automatique.

**Actualités indisponibles.** Dans État des services, consulte la dernière collecte, les erreurs des sources, les lots en attente et le quota. Par défaut, le collecteur attend dix minutes entre deux passages. Une collecte devient périmée après 20 minutes en configuration locale et 50 minutes avec ai.homelab.toml. Vérifie aussi le service collecteur. Seuls Actualités et Complet bloquent alors les entrées.

**Création impossible.** Vérifie le nom, les valeurs positives, le modèle statistique entraîné et la clé du fournisseur sélectionné. Pour un panier personnalisé, vérifie la disponibilité de chaque marché et des données récentes. Le modèle historique est requis pour BTC + ETH en EUR. Consulte [Installation](installation.md) et [Serveur Docker](docker.md).

**Préférences.** Paramètres → Général regroupe le thème, la langue et la version. Les préférences du navigateur sont locales. Les paramètres des fournisseurs sont partagés sur le serveur. Réserve l’accès aux personnes autorisées à piloter toutes les sessions.

## x · Connecter X

CrypTrading peut lire les publications publiques d’un compte. Aucun accès à ton compte personnel n’est nécessaire. Les sources X sont partagées entre les sessions utilisant le profil élargi.

### 1. Créer le jeton

Dans la [console développeur X](https://developer.x.com/), crée ou sélectionne une application. Dans **Keys and tokens**, récupère le **Bearer Token** de l’application. Vérifie l’accès à [Recent Search](https://docs.x.com/x-api/posts/search/quickstart/recent-search), les crédits disponibles et la [limite de dépenses](https://docs.x.com/x-api/getting-started/pricing).

> Les lectures X sont facturées indépendamment de l’IA, y compris avec Ollama ou en mode Observation. Ne colle jamais ce jeton dans un champ de source, un dépôt Git ou une conversation.

### 2. Installer le secret Docker

Depuis la racine du déploiement, dans Bash avec les droits d’administration du serveur, exécute ce bloc. Colle uniquement la valeur du jeton à l’invite masquée. L’utilisateur du conteneur utilise l’UID 10001 avec Docker classique. Adapte les permissions si les UID sont remappés.

```bash
(
  set -eu
  umask 077
  mkdir -p secrets
  read -rsp "Bearer Token X " token
  printf '\n'
  test -n "$token"
  tmp=$(mktemp secrets/.x.XXXXXX)
  trap 'rm -f "$tmp"' EXIT
  printf '%s' "$token" > "$tmp"
  unset token
  chown 10001 "$tmp"
  chmod 400 "$tmp"
  mv "$tmp" secrets/x_bearer_token
)
```

Dans le fichier local `.env`, ajoute **:compose.x.yaml** à la fin de la valeur existante de **COMPOSE_FILE** sous Linux. Conserve les autres fichiers et leur ordre. Si tu utilises des options -f, ajoute -f compose.x.yaml à tes commandes habituelles. Vérifie que le fichier existe sur le serveur.

### 3. Charger et vérifier

Sur une installation à deux campagnes, planifie une brève interruption de surveillance. Les stops simulés sont inactifs pendant le redémarrage. Relance ensuite les suivis manuels. Les commandes suivantes conservent les volumes et vérifient que le secret est lisible sans l’afficher.

```bash
docker compose --profile campaign config --quiet &&
docker compose --profile campaign up -d --no-deps --force-recreate dashboard campaign
docker compose exec -T dashboard python -c 'from cryptrading.sources import token; assert token()'
docker compose --profile campaign exec -T campaign python -c 'from cryptrading.sources import token; assert token()'
```

Si tu utilises uniquement des sessions manuelles, recrée et vérifie uniquement dashboard. Un jeton détecté signifie que le fichier est lisible. Seule une collecte réussie confirme les droits et les crédits.

### 4. Choisir les comptes

Dans **Paramètres → Sources**, choisis X, saisis @compte, puis Ajouter. Le compte reste désactivé. Choisis Observation avant de l’activer pour évaluer sa pertinence sans bloquer les achats. Vérifie la dernière collecte dans Actualités et les dépenses dans la console X.

Le collecteur demande jusqu’à dix publications par compte actif et par passage, hors réponses et republications. En cas d’échec, vérifie le jeton, l’accès à la recherche récente, les crédits et les limites de requêtes. Désactive la source pour interrompre les lectures.

## reel · Trading réel

> CrypTrading fonctionne uniquement en simulation. Démarrer, reprendre ou modifier le capital ne transmet aucun ordre réel. Aucun portefeuille fictif ne peut être converti en solde Kraken.

Pour une opération ponctuelle, il faut passer séparément par l’interface de la plateforme. CrypTrading ne suivra pas cette position et ses stops simulés ne la protégeront pas.

L’automatisation nécessiterait un moteur distinct connecté à [l’API privée de Kraken](https://docs.kraken.com/api/docs/rest-api/add-order/). Il faudrait isoler le capital réel, sélectionner une seule stratégie et une seule variante, protéger les clés sans droit de retrait, gérer les exécutions partielles et vérifier les soldes et les ordres après toute interruption.

Avant une activation, il faudrait tester les refus et les reprises sans exécuter d’ordres, empêcher les doublons, définir des plafonds indépendants et prévoir une procédure d’arrêt qui traite les ordres déjà ouverts. Ne saisis aucune clé Kraken dans les paramètres IA ou Sources.
