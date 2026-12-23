# Résultats — market making Cartea-Jaimungal

Walk-forward : paramètres calibrés sur J-1, appliqués à J. In-sample = 40 premiers jours (choix de γ au meilleur Sharpe net), hors échantillon = le reste. Latence 5 ms. Lot = 100 actions, inventaire max ±1000. Net = rebate maker 0.25 c/action − fee taker 0.30 c sur la liquidation.

Paramètres choisis in-sample : AAPL AS → `AS_g1e-05`, AAPL CJ → `CJ_g3`, NVDA AS → `AS_g1e-05`, NVDA CJ → `CJ_g3`

## AAPL — hors échantillon

| métrique | naive_join | AS_g1e-05 | CJ_g3 |
|---|---|---|---|
| jours | 92.00 | 92.00 | 92.00 |
| PnL brut moyen $/j | -1,800.89 | -2,487.45 | -1,177.15 |
| PnL net moyen $/j | -861.79 | -1,436.78 | -780.81 |
| écart-type net $/j | 1,192.26 | 1,872.50 | 1,250.72 |
| Sharpe net annualisé | -11.47 | -12.18 | -9.91 |
| % jours > 0 (net) | 26.09 | 13.04 | 5.43 |
| max drawdown net $ | 79,854.70 | 132,275.70 | 71,526.05 |
| actions exécutées/j | 376,370.65 | 420,973.91 | 158,658.70 |
| spread capturé c/action | 0.23 | 0.20 | 0.08 |
| markout 1s c/action | -0.46 | -0.57 | -0.71 |
| markout 60s c/action | -0.48 | -0.60 | -0.73 |
| PnL brut c/action | -0.48 | -0.59 | -0.74 |
| rebate point mort c/action | 0.48 | 0.59 | 0.74 |
| |inventaire| moyen | 603.61 | 296.54 | 24.54 |

## NVDA — hors échantillon

| métrique | naive_join | AS_g1e-05 | CJ_g3 |
|---|---|---|---|
| jours | 91.00 | 91.00 | 91.00 |
| PnL brut moyen $/j | -4,839.13 | -3,483.18 | -739.87 |
| PnL net moyen $/j | -1,302.43 | -869.98 | -120.50 |
| écart-type net $/j | 2,105.32 | 1,991.98 | 570.77 |
| Sharpe net annualisé | -9.82 | -6.93 | -3.35 |
| % jours > 0 (net) | 21.98 | 27.47 | 49.45 |
| max drawdown net $ | 117,300.75 | 77,739.00 | 11,620.00 |
| actions exécutées/j | 1,415,353.85 | 1,046,024.18 | 247,797.80 |
| spread capturé c/action | -0.17 | -0.17 | -0.06 |
| markout 1s c/action | -0.34 | -0.33 | -0.30 |
| markout 60s c/action | -0.34 | -0.33 | -0.30 |
| PnL brut c/action | -0.34 | -0.33 | -0.30 |
| rebate point mort c/action | 0.34 | 0.33 | 0.30 |
| |inventaire| moyen | 542.26 | 246.77 | 18.73 |

## Realized spread selon la profondeur (tous les MO lit, pondéré volume)

RS = δ − mouvement du mid dans le sens du MO après h. Négatif = un ordre limite à cette profondeur perd en moyenne.

| ticker | δ (c) | part des MO | RS 1s (c) | RS 10s (c) | RS 60s (c) |
|---|---|---|---|---|---|
| AAPL | 0.50 | 100 % | -0.71 | -0.54 | -0.69 |
| AAPL | 1.00 | 37 % | -0.63 | -0.38 | -0.33 |
| AAPL | 1.50 | 13 % | -0.69 | -0.24 | 0.07 |
| AAPL | 2.00 | 5 % | -0.65 | -0.02 | 0.38 |
| NVDA | 0.50 | 100 % | -0.26 | -0.13 | 0.11 |
| NVDA | 1.00 | 7 % | -0.12 | 0.24 | 1.62 |
| NVDA | 1.50 | 2 % | 0.30 | 0.17 | 1.98 |
| NVDA | 2.00 | 1 % | 0.75 | 0.23 | 2.58 |

## Sensibilité de l'exécution (hors échantillon)

base = latence 5 ms ; lat0 / lat1ms / lat50ms = autres latences ; q3 = file d'attente ×3 (latence 5 ms).

| ticker | stratégie | variante | PnL brut $/j | PnL net $/j | actions/j | PnL brut c/action |
|---|---|---|---|---|---|---|
| AAPL | naive_join | lat0 | -1,969.72 | -479.25 | 596,938.04 | -0.33 |
| AAPL | naive_join | lat1ms | -1,791.11 | -740.16 | 421,122.83 | -0.43 |
| AAPL | naive_join | base | -1,800.89 | -861.79 | 376,370.65 | -0.48 |
| AAPL | naive_join | lat50ms | -1,632.71 | -836.60 | 319,096.74 | -0.51 |
| AAPL | naive_join | q3 | -1,955.01 | -1,180.33 | 310,592.39 | -0.63 |
| AAPL | CJ_g3 | lat0 | -780.85 | -413.91 | 146,897.83 | -0.53 |
| AAPL | CJ_g3 | lat1ms | -1,027.43 | -654.25 | 149,384.78 | -0.69 |
| AAPL | CJ_g3 | base | -1,177.15 | -780.81 | 158,658.70 | -0.74 |
| AAPL | CJ_g3 | lat50ms | -1,266.01 | -855.09 | 164,467.39 | -0.77 |
| AAPL | CJ_g3 | q3 | -1,143.01 | -804.42 | 135,548.91 | -0.84 |
| NVDA | naive_join | lat0 | -4,360.58 | 382.83 | 1,898,063.74 | -0.23 |
| NVDA | naive_join | lat1ms | -4,945.54 | -875.43 | 1,628,859.34 | -0.30 |
| NVDA | naive_join | base | -4,839.13 | -1,302.43 | 1,415,353.85 | -0.34 |
| NVDA | naive_join | lat50ms | -3,852.00 | -1,282.12 | 1,028,713.19 | -0.37 |
| NVDA | naive_join | q3 | -5,139.77 | -1,784.93 | 1,342,636.26 | -0.38 |
| NVDA | CJ_g3 | lat0 | 61.54 | 505.35 | 177,541.76 | 0.03 |
| NVDA | CJ_g3 | lat1ms | -501.01 | -0.62 | 200,189.01 | -0.25 |
| NVDA | CJ_g3 | base | -739.87 | -120.50 | 247,797.80 | -0.30 |
| NVDA | CJ_g3 | lat50ms | -1,018.68 | -274.18 | 297,882.42 | -0.34 |
| NVDA | CJ_g3 | q3 | -804.41 | -245.13 | 223,760.44 | -0.36 |

## Choix de γ par une cible de risque

Au lieu du meilleur Sharpe, on fixe un risque maximum : |stock| moyen ≤ cible (en actions). Pour chaque cible on prend le plus petit γ qui la respecte sur les 40 jours in-sample (le moins contraint), puis on vérifie hors échantillon. Le choix ne regarde pas le PnL, et AS / CJ sont comparés à risque égal. « cible tenue » = |stock| OOS ≤ cible + 10 %.

| ticker | cible |stock| moyen | famille | γ choisi | |stock| IS | |stock| OOS | cible tenue OOS | PnL net OOS $/j | écart-type $/j | max drawdown $ |
|---|---|---|---|---|---|---|---|---|---|
| AAPL | 50 | AS | AS_g0.001 | 38.74 | 46.42 | oui | -2,226.39 | 2,373.77 | 203,866.75 |
| AAPL | 50 | CJ | CJ_g3 | 28.15 | 24.54 | oui | -780.81 | 1,250.72 | 71,526.05 |
| AAPL | 100 | AS | AS_g0.0001 | 80.34 | 102.31 | oui | -1,895.73 | 2,067.64 | 173,434.35 |
| AAPL | 100 | CJ | CJ_g1 | 62.65 | 51.37 | oui | -1,041.91 | 1,451.71 | 95,460.15 |
| AAPL | 200 | AS | AS_g3e-05 | 146.13 | 178.88 | oui | -1,596.90 | 1,884.47 | 146,389.55 |
| AAPL | 200 | CJ | CJ_g0.1 | 187.23 | 137.72 | oui | -1,298.14 | 1,629.78 | 119,365.15 |
| NVDA | 50 | AS | AS_g0.0003 | 46.52 | 62.93 | non | -882.80 | 2,233.44 | 80,288.05 |
| NVDA | 50 | CJ | CJ_g3 | 24.83 | 18.73 | oui | -120.50 | 570.77 | 11,620.00 |
| NVDA | 100 | AS | AS_g0.0001 | 70.92 | 84.63 | oui | -890.91 | 2,253.30 | 81,196.25 |
| NVDA | 100 | CJ | CJ_g1 | 56.04 | 54.59 | oui | -369.36 | 1,119.89 | 33,415.95 |
| NVDA | 200 | AS | AS_g3e-05 | 133.76 | 141.65 | oui | -883.78 | 2,078.94 | 80,210.80 |
| NVDA | 200 | CJ | CJ_g0.1 | 194.21 | 174.41 | oui | -568.18 | 1,526.84 | 51,844.60 |

## Intraday vs multi-jours (stock reporté + financement SOFR)

Multi-jours : pas de liquidation le soir, le stock est repris le lendemain ; chaque nuit on paie le SOFR du jour (Rates.xlsx) en ACT/360 sur le nombre réel de nuits, plus 0,25 %/an de frais d'emprunt sur les positions courtes. « PnL de nuit » = variation de prix du stock reporté entre 16h00 et le début des données du lendemain (nuit + matinée). γ choisi in-sample dans chaque mode.

| ticker | famille | mode | stratégie | PnL net $/j | écart-type $/j | Sharpe annualisé | max drawdown $ | PnL de nuit $/j | financement $/j | coût liquidation $/j | |stock du soir| moyen |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL | naive | intraday | naive_join | -861.79 | 1,192.26 | -11.47 | 79,854.70 | 0.00 | 0.00 | 27.64 | 607.61 |
| AAPL | naive | multi-jours | naive_join | -776.98 | 2,690.39 | -4.58 | 80,069.06 | 80.30 | 4.38 | 0.27 | 619.57 |
| AAPL | AS | intraday | AS_g1e-05 | -1,436.78 | 1,872.50 | -12.18 | 132,275.70 | 0.00 | 0.00 | 28.70 | 589.13 |
| AAPL | AS | multi-jours | AS_g3e-05 | -1,243.39 | 3,013.05 | -6.55 | 113,051.90 | 344.67 | 2.67 | 0.18 | 585.87 |
| AAPL | CJ | intraday | CJ_g3 | -780.81 | 1,250.72 | -9.91 | 71,526.05 | 0.00 | 0.00 | 8.89 | 100.00 |
| AAPL | CJ | multi-jours | CJ_g3 | -778.40 | 1,335.39 | -9.25 | 71,299.17 | -5.08 | 0.37 | 0.03 | 100.00 |
| NVDA | naive | intraday | naive_join | -1,302.43 | 2,105.32 | -9.82 | 117,300.75 | 0.00 | 0.00 | 8.25 | 560.44 |
| NVDA | naive | multi-jours | naive_join | -1,255.37 | 3,347.11 | -5.95 | 127,148.89 | 40.60 | 6.29 | 0.10 | 564.84 |
| NVDA | AS | intraday | AS_g1e-05 | -869.98 | 1,991.98 | -6.93 | 77,739.00 | 0.00 | 0.00 | 9.09 | 621.98 |
| NVDA | AS | multi-jours | AS_g3e-05 | -657.71 | 3,362.25 | -3.11 | 65,435.89 | 225.25 | 6.29 | 0.25 | 617.58 |
| NVDA | CJ | intraday | CJ_g3 | -120.50 | 570.77 | -3.35 | 11,620.00 | 0.00 | 0.00 | 1.04 | 41.76 |
| NVDA | CJ | multi-jours | CJ_g3 | -152.64 | 680.29 | -3.56 | 14,199.44 | -33.15 | 0.20 | 0.00 | 41.76 |

## Grille complète (tous les jours)

| ticker | strategy | PnL brut moyen $/j | PnL net moyen $/j | écart-type net $/j | Sharpe net annualisé | actions exécutées/j | PnL brut c/action | |inventaire| moyen |
|---|---|---|---|---|---|---|---|---|
| AAPL | AS_g0.0001 | -3,019.58 | -1,858.92 | 2,060.16 | -14.32 | 464,948.48 | -0.65 | 95.65 |
| AAPL | AS_g0.0003 | -3,236.26 | -2,070.58 | 2,237.37 | -14.69 | 466,956.06 | -0.69 | 59.13 |
| AAPL | AS_g0.001 | -3,316.19 | -2,165.75 | 2,356.40 | -14.59 | 460,816.67 | -0.72 | 44.09 |
| AAPL | AS_g1e-05 | -2,527.73 | -1,426.59 | 1,899.88 | -11.92 | 441,152.27 | -0.57 | 280.95 |
| AAPL | AS_g3e-05 | -2,707.23 | -1,578.83 | 1,913.93 | -13.10 | 452,059.85 | -0.60 | 168.96 |
| AAPL | CJ_g0 | -2,279.59 | -1,251.14 | 1,837.25 | -10.81 | 411,480.30 | -0.55 | 574.10 |
| AAPL | CJ_g0.01 | -2,418.58 | -1,357.26 | 1,794.79 | -12.00 | 424,631.82 | -0.57 | 362.20 |
| AAPL | CJ_g0.03 | -2,384.83 | -1,349.99 | 1,741.18 | -12.31 | 414,036.36 | -0.58 | 247.20 |
| AAPL | CJ_g0.1 | -2,241.91 | -1,282.55 | 1,651.86 | -12.33 | 383,847.73 | -0.58 | 152.72 |
| AAPL | CJ_g0.3 | -2,093.52 | -1,215.31 | 1,584.10 | -12.18 | 351,390.15 | -0.60 | 96.74 |
| AAPL | CJ_g1 | -1,736.55 | -1,048.80 | 1,502.68 | -11.08 | 275,202.27 | -0.63 | 54.79 |
| AAPL | CJ_g3 | -1,243.31 | -806.13 | 1,337.06 | -9.57 | 174,976.52 | -0.71 | 25.63 |
| AAPL | naive_join | -1,985.19 | -915.93 | 1,350.72 | -10.76 | 428,418.94 | -0.46 | 593.76 |
| NVDA | AS_g0.0001 | -3,067.21 | -714.27 | 1,928.18 | -5.88 | 941,914.50 | -0.33 | 80.45 |
| NVDA | AS_g0.0003 | -2,995.84 | -714.36 | 1,905.40 | -5.95 | 913,308.40 | -0.33 | 57.92 |
| NVDA | AS_g0.001 | -2,787.67 | -641.12 | 1,574.55 | -6.46 | 859,317.56 | -0.32 | 45.68 |
| NVDA | AS_g1e-05 | -3,171.07 | -679.19 | 1,745.20 | -6.18 | 997,500.76 | -0.32 | 247.60 |
| NVDA | AS_g3e-05 | -3,099.64 | -682.45 | 1,806.46 | -6.00 | 967,616.03 | -0.32 | 139.24 |
| NVDA | CJ_g0 | -2,779.29 | -576.73 | 1,932.50 | -4.74 | 881,081.68 | -0.32 | 646.41 |
| NVDA | CJ_g0.01 | -2,845.82 | -561.86 | 1,701.27 | -5.24 | 913,645.04 | -0.31 | 473.04 |
| NVDA | CJ_g0.03 | -2,662.54 | -522.61 | 1,490.04 | -5.57 | 856,028.24 | -0.31 | 322.29 |
| NVDA | CJ_g0.1 | -2,354.59 | -471.82 | 1,328.30 | -5.64 | 753,156.49 | -0.31 | 180.46 |
| NVDA | CJ_g0.3 | -1,934.46 | -375.10 | 1,077.63 | -5.53 | 623,790.08 | -0.31 | 103.68 |
| NVDA | CJ_g1 | -1,544.95 | -294.21 | 965.33 | -4.84 | 500,346.56 | -0.31 | 55.03 |
| NVDA | CJ_g3 | -676.97 | -81.05 | 492.38 | -2.61 | 238,415.27 | -0.28 | 20.59 |
| NVDA | naive_join | -4,851.65 | -1,199.88 | 1,940.31 | -9.82 | 1,461,397.71 | -0.33 | 541.87 |
