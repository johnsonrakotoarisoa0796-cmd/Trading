# Trading AI — EURUSD & XAUUSD

Version 0.1.0 — **observation et recherche uniquement**.

Ce dépôt initialise ton projet Trading AI selon la configuration retenue :
- Marchés : Forex et Or.
- Symboles de départ : EURUSD et XAUUSD (les suffixes du broker doivent être configurés exactement).
- Style : hybride, plusieurs signaux explicables.
- Compte autorisé : MetaQuotes-Demo uniquement.
- Hébergement visé : Oracle Cloud Always Free.
- Interface : tableau de bord web.
- Google Colab : recherche, backtesting et validation hors production.

## État de sécurité

**Aucun ordre n'est passé par cette version.** Il n'existe aucun endpoint d'exécution d'ordre et l'EA MQL5 n'appelle aucune fonction OrderSend. Le moteur Python ne fait que collecter les données, calculer des signaux informatifs et les présenter au tableau de bord.

L'EA refuse de démarrer si le compte MT5 n'est pas un compte DEMO. L'API rejette aussi tout heartbeat dont le mode n'est pas DEMO. Les secrets sont fournis par variables d'environnement et ne doivent jamais être committés.

Les signaux BUY/SELL/HOLD sont des scores de recherche, pas des probabilités calibrées ni des recommandations financières.

## Architecture

1. Oracle Ampere A1 ARM : API FastAPI, analyse Python et base SQLite.
2. Oracle AMD E2.1.Micro x86_64 : essai séparé de MT5 sous Wine et de l'EA MQL5.
3. EA MT5 : envoie l'état du compte et les bougies M15 clôturées par HTTPS.
4. FastAPI : vérifie la clé bridge, le symbole, le mode DEMO et la cohérence OHLC.
5. Vercel : tableau de bord Vite, aucune clé MT5 ou bridge dans le navigateur.
6. Colab : notebook de recherche, jamais le moteur de production 24/7.
7. GitHub Actions : tests backend et compilation du tableau de bord.

## Démarrage local — Windows PowerShell

Depuis le dossier du dépôt :

    cd backend
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env

Génère trois secrets indépendants :

    python -c "import secrets; print(secrets.token_urlsafe(48))"

Renseigne dans backend/.env :
- BRIDGE_API_KEY
- DASHBOARD_PASSWORD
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

## Déploiement Oracle — cible gratuite, à valider

Architecture envisagée :
- VM A1 Ampere ARM pour Python/FastAPI et SQLite.
- VM AMD E2.1.Micro x86_64 pour MT5/Wine seulement, si les ressources sont suffisantes.

L'instance AMD Always Free peut ne fournir qu'1 Go de RAM. MT5 + Wine peut être trop lourd ou instable. L'instance ARM A1 peut héberger Python mais ne doit pas être supposée compatible avec le terminal Windows MT5. Aucun fonctionnement 24/7 n'est garanti avant un essai prolongé.

Sur la VM API :
1. Crée un utilisateur Linux non privilégié.
2. Déploie backend/ dans /opt/trading-ai/backend.
3. Installe les dépendances dans un environnement virtuel.
4. Place les secrets dans /etc/trading-ai/trading-ai.env, permissions 600.
5. Place SQLite dans /var/lib/trading-ai.
6. Configure le service systemd fourni.
7. Mets Nginx et TLS devant Uvicorn ; Uvicorn reste lié à 127.0.0.1.
8. N'ouvre au public que HTTPS. Restreins SSH à ton IP d'administration.

Les scripts deployment/trading-ai.service et deployment/nginx-trading-ai.conf sont des modèles à adapter. Ne démarre pas le service avant d'avoir créé le fichier d'environnement et installé le certificat TLS.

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
- Arrêt de la phase si MT5/Wine ne tient pas de façon stable sur la VM gratuite.

Voir backend/.env.example pour les paramètres.