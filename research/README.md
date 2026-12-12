# Trading AI Research — Google Colab

Google Colab est réservé à la recherche, au backtesting et à l'entraînement hors production. Ne lance pas le moteur de signaux de production dans une session Colab gratuite : les sessions peuvent s'interrompre.

Export depuis MT5 les historiques EURUSD et XAUUSD en CSV avec les colonnes :
time,open,high,low,close,tick_volume

Notebook recommandé :
1. Nettoyage et validation des données OHLC.
2. Calcul des variables techniques.
3. Création d'une cible future sans utiliser de données futures dans les variables.
4. Découpage strict par date ou TimeSeriesSplit.
5. Validation walk-forward.
6. Déduction des frais et slippage.
7. Comparaison à une stratégie naïve.
8. Export du modèle seulement après validation hors échantillon.

Un score d'exactitude ou une courbe de capital isolée ne prouve pas une rentabilité exploitable. Mesure les performances nettes, le drawdown, le nombre de trades et leur stabilité sur plusieurs régimes.
