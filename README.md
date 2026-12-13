# Trading AI — EURUSD & XAUUSD

Version 0.1.0 — **observation et recherche uniquement**.

Configuration retenue :
- Marchés : Forex et Or ; symboles de départ EURUSD et XAUUSD.
- Style : hybride, avec plusieurs signaux explicables.
- Compte autorisé : MetaQuotes-Demo uniquement.
- Hébergement API : Oracle Cloud, VM AMD E2.1.Micro actuellement créée.
- Interface : tableau de bord web.
- Google Colab : recherche, backtesting et validation hors production.

## État de sécurité

**Aucun ordre n'est passé par cette version.** Il n'existe aucun endpoint d'exécution d'ordre et l'EA MQL5 n'appelle aucune fonction OrderSend. Le moteur Python collecte les données, calcule des signaux informatifs et les présente au tableau de bord.

L'EA refuse de démarrer si le compte MT5 n'est pas un compte DEMO. L'API rejette aussi tout heartbeat dont le mode n'est pas DEMO. Les secrets sont fournis par variables d'environnement et ne doivent jamais être committés.

Les signaux BUY/SELL/HOLD sont des scores de recherche, pas des probabilités calibrées ni des recommandations financières.

## Authentification du tableau de bord

Le premier compte administrateur est créé depuis l'écran initial du tableau de bord avec un nom, une adresse e-mail, un mot de passe et un code d'activation à usage unique. Le code est fourni uniquement par l'administrateur du serveur ; il n'est jamais intégré au frontend. Le premier compte est ensuite enregistré dans SQLite avec un hash PBKDF2-HMAC-SHA256 salé. L'inscription publique est verrouillée dès qu'un compte existe. Les connexions utilisent l'adresse e-mail et le mot de passe ; les échecs sont limités par adresse IP.

Générez le code d'activation sur le serveur et stockez-le dans \`DASHBOARD_SETUP_TOKEN\` dans le fichier d'environnement. Ne placez jamais ce code dans GitHub ou dans une variable Vite.

## Architecture

1. **Oracle Cloud — API :** la VM actuellement créée est une \`VM.Standard.E2.1.Micro\` sous Oracle Linux 9, avec 1 Go de RAM. Elle est réservée à FastAPI, SQLite et aux tâches légères. Un seul worker Uvicorn est prévu. N'y lance pas d'entraînement ML ni MT5/Wine.
2. **MetaTrader 5 :** le terminal MT5 et l'EA MQL5 ne sont pas encore déployés. Ils devront tourner dans un environnement séparé compatible avec MT5 et rester connectés à un compte DEMO.
3. **EA MQL5 :** envoie l'état du compte et les bougies M15 clôturées par HTTPS.
4. **FastAPI :** vérifie la clé bridge, le symbole, le mode DEMO et la cohérence OHLC.
5. **Vercel :** tableau de bord Vite, aucune clé MT5 ou bridge dans le navigateur.
6. **Colab :** notebook de recherche, jamais le moteur de production 24/7.
7. **GitHub Actions :** tests backend et compilation du tableau de bord.

L'instance Ampere A1 avait été envisagée, mais sa création n'a pas abouti faute de capacité disponible dans la région. Ne considère donc pas l'architecture A1 comme déployée.

## Démarrage local — Windows PowerShell

Depuis le dossier du dépôt :

    cd backend
    py -3.12 -m venv .venv
    .\\.venv\\Scripts\\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env

Génère les secrets indépendants :

    python -c "import secrets; print(secrets.token_urlsafe(48))"

Renseigne dans backend/.env :
- BRIDGE_API_KEY
- DASHBOARD_SETUP_TOKEN
- JWT_SECRET

N'utilise jamais les valeurs d'exemple. Lance ensuite :

    python -m pytest -q
    uvicorn app.main:app --host 127.0.0.1 --port 8000

Vérifie http://127.0.0.1:8000/health. La documentation interactive est disponible en développement seulement à /docs.

## Tableau de bord web

    cd dashboard
    npm install
    npm run dev
    npm run build

Crée dashboard/.env.local avec VITE_API_BASE_URL=http://127.0.0.1:8000 en local. Pour Vercel, configure l'URL HTTPS publique de l'API dans les variables de projet. Configure ensuite CORS_ORIGINS côté API avec l'origine exacte du site Vercel.

Le tableau de bord affiche le dernier état MT5, les signaux et l'état DEMO. Il ne permet pas de modifier les paramètres de risque ni d'envoyer d'ordres.

## Connexion MetaTrader 5 DEMO

1. Connecte MT5 au compte MetaQuotes-Demo.
2. Ouvre MetaEditor et compile mt5/TradingAI_Bridge.mq5.
3. Attache l'EA aux graphiques EURUSD M15 et XAUUSD M15.
4. Dans MT5, Options → Expert Advisors, ajoute exactement l'hôte HTTPS de l'API à la liste blanche WebRequest.
5. Renseigne l'URL HTTPS et la clé bridge dans les paramètres de l'EA.
6. Consulte l'onglet Experts et le tableau de bord pour confirmer les heartbeats et les bougies.

Certains brokers ajoutent des suffixes comme EURUSD.a ou XAUUSDm. Vérifie les noms dans Market Watch puis adapte ALLOWED_SYMBOLS dans l'environnement serveur. N'élargis pas inutilement la liste des symboles.

Le Strategy Tester MT5 ne permet pas d'utiliser WebRequest. Teste les stratégies en backtesting séparé ; teste la liaison réseau en démo forward-test.

## Déploiement Oracle — étape API

La VM actuellement disponible est une \`VM.Standard.E2.1.Micro\` sous Oracle Linux 9 (1 Go de RAM). Elle convient uniquement à un premier essai du backend léger ; ses ressources sont limitées et sa capacité Always Free dépend des quotas et conditions OCI.

Ordre de déploiement :
1. Vérifier les droits d'administration nécessaires à l'installation.
2. Créer un utilisateur Linux non privilégié.
3. Déployer backend/ dans /opt/trading-ai/backend.
4. Installer les dépendances dans un environnement virtuel.
5. Placer les secrets dans /etc/trading-ai/trading-ai.env, permissions 600.
6. Placer SQLite dans /var/lib/trading-ai.
7. Configurer et vérifier le service systemd fourni.
8. Mettre Nginx et TLS devant Uvicorn ; Uvicorn reste lié à 127.0.0.1.
9. N'ouvrir au public que HTTPS. Restreindre SSH à l'adresse d'administration.

Le plugin OCI Run Command exécute normalement les scripts sous l'utilisateur \`ocarun\`. Il ne faut pas supposer que cet utilisateur possède sudo ; ses permissions doivent être configurées de façon contrôlée avant toute installation système.

Les scripts deployment/trading-ai.service et deployment/nginx-trading-ai.conf sont des modèles à adapter. Ne démarre pas le service avant d'avoir créé le fichier d'environnement et installé un certificat TLS valide.

**État au 12 décembre 2026 :** le dépôt GitHub et la VM existent, mais l'API n'est pas encore installée sur la VM ; aucun endpoint public HTTPS ni liaison MT5 n'est encore validé.

## Colab et validation scientifique

Le notebook research/Trading_AI_Research.ipynb est le laboratoire hors production. Il est destiné à l'import de données historiques CSV exportées de MT5, à la création de variables, aux tests chronologiques et à la comparaison de modèles.

Avant toute évolution :
- séparer chronologiquement entraînement, validation et test ;
- faire une validation walk-forward sans fuite temporelle ;
- intégrer spread, commission, swap et slippage ;
- comparer au benchmark simple ;
- mesurer rendement net, drawdown, taux de trades, espérance et stabilité ;
- faire un forward-test démo suffisamment long ;
- tester les coupures réseau, données périmées, spreads anormaux et redémarrages.

## Règles non négociables pour la première phase

- DEMO uniquement ; aucun compte réel.
- Aucune exécution automatique d'ordre dans v0.1.
- Pas de secret dans GitHub, le code frontend ou les journaux.
- HTTPS obligatoire entre MT5 et l'API.
- Refus des symboles non autorisés et des bougies OHLC invalides.
- Arrêt de la phase si MT5/Wine ne tient pas de façon stable dans un environnement compatible.

Voir backend/.env.example pour les paramètres.
