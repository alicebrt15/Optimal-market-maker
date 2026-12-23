"""
Simulation (backtest) des stratégies de market making sur les ticks réels.

Pour chaque jour J :
  1. calibration sur la VEILLE (kappa, A, sigma) -> pas de look-ahead ;
  2. la stratégie pré-calcule sa table delta[seconde, inventaire] ;
  3. le moteur d'exécution rejoue tous les événements (quotes + trades) de J ;
  4. MarketMakerPnL (tracker.py) comptabilise les exécutions, liquidation au close.

Hypothèses d'exécution (moteur _simuler) :
  * un ordre de L actions par côté, prix = mid +/- delta arrondi au tick le plus proche
    (ex aequo -> le plus loin du mid), jamais à travers le carnet ;
  * file d'attente : en rejoignant le meilleur prix on se place DERRIÈRE la taille
    affichée ; en améliorant le prix on est seul ; derrière le meilleur prix, file =
    taille médiane du touch. La file n'avance qu'avec les trades ;
  * exécution du lot quand un trade agressif traverse notre prix, ou quand le volume
    échangé à notre prix dépasse (file devant nous + L) ;
  * latence : un nouvel ordre n'est actif qu'après `lat` secondes (5 ms par défaut),
    l'ancien reste exécutable pendant ce temps. Sans latence, un même sweep nous
    exécute plusieurs fois (repost instantané au niveau suivant) : biais optimiste ;
  * pas de rebates ni de frais dans le PnL brut (ajoutés dans plot_results.py).

Une exécution se fait au prix de NOTRE ordre (pas au prix du trade) et pour un lot
(pas tout le volume du trade) ; les quotes sont recalculées à chaque événement avec le
vrai temps restant jusqu'au close.

Usage :  python simu.py            (2 tickers, tous les jours, multiprocess)
         python simu.py --quick    (10 jours AAPL)
"""
import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import pandas as pd
from numba import njit

from data import lister_dates_disponibles, charger_et_nettoyer
from kapparegression import estimate_as_parameters, estimate_sigma
from stat_tools import NaiveStrategy, OptimalStrategy, CarteaJaimungalStrategy
from tracker import MarketMakerPnL

try:  # emojis OK même si la sortie est redirigée (y compris dans les processus parallèles)
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

TICK = 0.01
N_LOTS, LOT = 10, 100          # inventaire max : +/- 10 lots de 100 actions
LATENCE = 0.005                # 5 ms


# ─────────────────────────────── moteur d'exécution ───────────────────────────────
@njit(cache=False)  # pas de cache disque : écritures concurrentes dans OneDrive
def _px_ask(mid, d):
    return np.ceil((mid + d) / TICK - 0.5 + 1e-6) * TICK


@njit(cache=False)  # pas de cache disque : écritures concurrentes dans OneDrive
def _px_bid(mid, d):
    return np.floor((mid - d) / TICK + 0.5 - 1e-6) * TICK


@njit(cache=False)  # pas de cache disque : écritures concurrentes dans OneDrive
def _file(px, meilleur, taille, file_prof, sgn):
    # sgn = +1 côté bid (meilleur = plus haut), -1 côté ask
    if sgn * (px - meilleur) > 1e-6:
        return 0.0          # on améliore le prix : seul en tête
    if abs(px - meilleur) <= 1e-6:
        return taille       # on rejoint : derrière la taille affichée
    return file_prof        # derrière le meilleur prix


@njit(cache=False)  # pas de cache disque : écritures concurrentes dans OneDrive
def _simuler(t, is_trade, price, vol, bid, ask, bsz, asz, side, dA, dB, N, L, join,
             file_prof, lat, qm, inv0):
    n_ev = t.shape[0]
    nT = dA.shape[0]
    eps = 1e-6
    inv = inv0  # stock de départ en lots (0 en intraday, stock de la veille en multi-jours)
    # ordre actif (a*) et remplacement en attente (p*) pour chaque côté
    ahb = False; apb = 0.0; aqb = 0.0
    aha = False; apa = 0.0; aqa = 0.0
    phb = False; ppb = 0.0; ptb = 0.0; plb = False
    pha = False; ppa = 0.0; pta = 0.0; pla = False
    maxf = 200000
    f_t = np.empty(maxf); f_s = np.empty(maxf, np.int8)
    f_px = np.empty(maxf); f_mid = np.empty(maxf)
    nf = 0
    abs_inv_temps = 0.0
    t_prec = t[0]

    for i in range(n_ev):
        ti = t[i]
        abs_inv_temps += abs(inv) * (ti - t_prec)
        t_prec = ti
        b = bid[i]; a = ask[i]
        if a - b < eps:
            continue  # carnet locké / croisé
        mid = 0.5 * (a + b)

        # activation des remplacements dont la latence est écoulée
        if phb and ti >= ptb:
            ahb = plb; apb = ppb; phb = False
            if ahb:
                aqb = _file(apb, b, bsz[i] * qm, file_prof * qm, 1.0)
        if pha and ti >= pta:
            aha = pla; apa = ppa; pha = False
            if aha:
                aqa = _file(apa, a, asz[i] * qm, file_prof * qm, -1.0)

        # --- exécutions ---
        fb = False; fa = False
        if ahb:
            if apb > b + eps:
                aqb = 0.0                    # nous sommes devenus le meilleur bid
            if a <= apb + eps:
                fb = True                    # le marché traverse notre bid
            elif is_trade[i] and side[i] == -1:
                if price[i] < apb - eps:
                    fb = True                # trade au-delà de notre prix
                elif price[i] < apb + eps:
                    aqb -= vol[i]            # trade à notre prix : la file avance
                    if aqb <= -L:
                        fb = True
        if aha:
            if apa < a - eps:
                aqa = 0.0
            if b >= apa - eps:
                fa = True
            elif is_trade[i] and side[i] == 1:
                if price[i] > apa + eps:
                    fa = True
                elif price[i] > apa - eps:
                    aqa -= vol[i]
                    if aqa <= -L:
                        fa = True
        if fb and nf < maxf:
            inv += 1; ahb = False; phb = False
            f_t[nf] = ti; f_s[nf] = 1; f_px[nf] = apb; f_mid[nf] = mid; nf += 1
        if fa and nf < maxf:
            inv -= 1; aha = False; pha = False
            f_t[nf] = ti; f_s[nf] = -1; f_px[nf] = apa; f_mid[nf] = mid; nf += 1

        # --- nouvelles cotations (table de la stratégie) ---
        r = int(ti)
        if r >= nT:
            r = nT - 1
        k = inv + N

        db = dB[r, k]
        veut = not np.isnan(db)
        px = 0.0
        if veut:
            px = b if join else _px_bid(mid, db)
            if px > a - TICK + eps:
                px = a - TICK
            if px <= 0:
                veut = False
        cur_has = plb if phb else ahb
        cur_px = ppb if phb else apb
        if veut != cur_has or (veut and abs(px - cur_px) > eps):
            if lat <= 0.0:
                ahb = veut; apb = px
                if veut:
                    aqb = _file(px, b, bsz[i] * qm, file_prof * qm, 1.0)
            else:
                phb = True; plb = veut; ppb = px; ptb = ti + lat

        da = dA[r, k]
        veut = not np.isnan(da)
        px = 0.0
        if veut:
            px = a if join else _px_ask(mid, da)
            if px < b + TICK - eps:
                px = b + TICK
        cur_has = pla if pha else aha
        cur_px = ppa if pha else apa
        if veut != cur_has or (veut and abs(px - cur_px) > eps):
            if lat <= 0.0:
                aha = veut; apa = px
                if veut:
                    aqa = _file(px, a, asz[i] * qm, file_prof * qm, -1.0)
            else:
                pha = True; pla = veut; ppa = px; pta = ti + lat

    return f_t[:nf], f_s[:nf], f_px[:nf], f_mid[:nf], abs_inv_temps


def simuler_journee(df_nbbo, strategie, lat=LATENCE, qm=1.0, N=N_LOTS, L=LOT,
                    tracker=None, liquider=True):
    """
    Joue une journée avec une stratégie déjà calibrée. Renvoie un dict de résultats.
      tracker  : None -> nouveau tracker à stock nul (mode intraday) ;
                 sinon le tracker de la veille, dont on reprend le stock (mode multi-jours).
      liquider : True -> stock soldé au close en traversant le spread ; False -> reporté.
    """
    if tracker is None:
        tracker = MarketMakerPnL()
    inv0 = int(round(tracker.inv_veille / L))
    T = df_nbbo.attrs['T']
    dA, dB = strategie.tables(T, N, L)
    c = lambda col, typ=float: df_nbbo[col].to_numpy(typ)
    file_prof = float(np.median(np.r_[c('BidSize'), c('AskSize')]))
    ft, fs, fpx, fmid, abs_inv = _simuler(
        c('t'), c('is_trade', bool), c('value'), c('volume'), c('Bid'), c('Ask'),
        c('BidSize'), c('AskSize'), c('side_num', np.int8), dA, dB, N, L,
        strategie.join, file_prof, lat, float(qm), inv0)

    # Comptabilité des exécutions dans le tracker
    for ti, s, px, m in zip(ft, fs, fpx, fmid):
        tracker.update_on_trade('BUY' if s == 1 else 'SELL', L, px, m, ti)
    inv_close = tracker.inv_veille + tracker.inventory_intraday
    # PnL de la nuit : variation de prix du stock reporté entre le close de la veille et
    # le début des données du jour (la nuit + la matinée, absente des données)
    pnl_nuit = tracker.inv_veille * (df_nbbo['Mid'].iloc[0] - tracker.prix_cloture_veille) \
        if tracker.inv_veille != 0 else 0.0
    bid_fin, ask_fin = df_nbbo['Bid'].iloc[-1], df_nbbo['Ask'].iloc[-1]
    if liquider:
        tracker.liquidate(bid_fin, ask_fin)
    rep = tracker.get_pnl_report(0.5 * (bid_fin + ask_fin))

    res = dict(pnl=rep['pnl_jour'], spread_pnl=rep['spread_pnl'],
               inventory_pnl=rep['inventory_pnl'] - pnl_nuit, pnl_nuit=pnl_nuit,
               liq_cost=rep['liquidation_cost'],
               n_fills=len(ft), n_buy=int((fs == 1).sum()), n_sell=int((fs == -1).sum()),
               inv_open=inv0 * L, inv_close=inv_close, mean_abs_inv=abs_inv * L / T,
               mid_close=0.5 * (bid_fin + ask_fin))
    # markout : gain par rapport au mid h secondes après l'exécution
    t, mid = c('t'), c('Mid')
    for h in (1, 10, 60):
        j = np.clip(np.searchsorted(t, ft + h, side='right') - 1, 0, len(mid) - 1)
        res[f'markout_{h}s'] = float((fs * (mid[j] - fpx) * L).sum())
    res['fills'] = (ft, fs, fpx, fmid)
    return res


BORROW_FEE = 0.0025   # frais d'emprunt de titres pour les positions courtes (0.25 %/an)


def run_backtest_multijours(strategie, ticker="AAPL", nb_jours=130, lat=LATENCE, qm=1.0,
                            reporter=True, calibs=None, verbose=True):
    """
    Walk-forward pour UNE stratégie : calibrée sur J-1, jouée sur J.
      reporter=True  : mode MULTI-JOURS. Le stock du soir est gardé et repris le lendemain ;
                       chaque nuit on paie le financement au SOFR du jour (Rates.xlsx),
                       ACT/360 sur le nombre réel de nuits. Liquidation seulement le dernier jour.
      reporter=False : mode INTRADAY, stock soldé chaque soir.
    Colonnes : pnl (spread + inventaire intraday + pnl_nuit - liquidation), funding
    (coût de la nuit qui SUIT ce jour), pnl_apres_funding = pnl - funding.
    """
    from data import charger_sofr, taux_du_jour
    sofr = charger_sofr()
    dates = lister_dates_disponibles(nb_jours, ticker)
    tracker = MarketMakerPnL()
    results = []
    for k in range(1, len(dates)):
        veille, jour = dates[k - 1], dates[k]
        if calibs is not None:
            params, sigma = calibs[veille]
        else:
            df_v, tr_v = charger_et_nettoyer(veille, ticker)
            params, sigma = estimate_as_parameters(tr_v, df_v.attrs['T'], LOT), estimate_sigma(df_v)
        strategie.calibrer(params, sigma)
        df_j, _ = charger_et_nettoyer(jour, ticker)
        dernier = k == len(dates) - 1
        res = simuler_journee(df_j, strategie, lat, qm, tracker=tracker,
                              liquider=(not reporter) or dernier)
        res.pop('fills')
        # financement de la nuit qui suit (jusqu'au prochain jour de bourse)
        if reporter and not dernier:
            nb = (pd.Timestamp(dates[k + 1]) - pd.Timestamp(jour)).days
            taux = taux_du_jour(sofr, jour)
            funding = tracker.reset_for_new_day(res['mid_close'], taux, nb, BORROW_FEE)
        else:
            nb, taux, funding = 0, taux_du_jour(sofr, jour), 0.0
            tracker = MarketMakerPnL()  # stock soldé : on repart de zéro
        results.append(dict(ticker=ticker, date=jour, calib_date=veille, strategy=strategie.nom,
                            kappa=params['kappa'], sigma=sigma, sofr=taux, nb_nuits=nb,
                            funding=funding, pnl_apres_funding=res['pnl'] - funding,
                            liquide=(not reporter) or dernier, **res))
        if verbose:
            print(f"📅 {jour}  PnL {res['pnl']:>10,.0f} $  stock soir {res['inv_close']:>+6.0f}"
                  f"  financement {funding:>7.2f} $")
    return pd.DataFrame(results)


# ───────────────────────── comparaison de toutes les stratégies ─────────────────────────
GAMMA_AS = [1e-5, 3e-5, 1e-4, 3e-4, 1e-3]
GAMMA_CJ = [0.0, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0]
VARIANTES = [("lat0", dict(lat=0.0)), ("lat1ms", dict(lat=0.001)),
             ("lat50ms", dict(lat=0.05)), ("q3", dict(qm=3.0))]


def _une_journee(ticker, veille, jour):
    df_v, tr_v = charger_et_nettoyer(veille, ticker)
    params = estimate_as_parameters(tr_v, df_v.attrs['T'], LOT)
    sigma = estimate_sigma(df_v)
    df_j, _ = charger_et_nettoyer(jour, ticker)
    base = dict(ticker=ticker, date=jour, calib_date=veille, T=df_j.attrs['T'],
                kappa=params['kappa'], A_ask=params['A_ask'], A_bid=params['A_bid'],
                r2_kappa=params['r2'], sigma=sigma)

    strategies = ([NaiveStrategy()] + [OptimalStrategy(g) for g in GAMMA_AS]
                  + [CarteaJaimungalStrategy(g) for g in GAMMA_CJ])
    lignes = []
    for s in strategies:
        s.calibrer(params, sigma)
        famille = "naive" if isinstance(s, NaiveStrategy) else ("AS" if isinstance(s, OptimalStrategy) else "CJ")
        variantes = [("base", {})] + (VARIANTES if famille != "AS" else [])
        for nom_v, kw in variantes:
            res = simuler_journee(df_j, s, **{"lat": LATENCE, **kw})
            res.pop('fills')
            lignes.append(dict(base, strategy=s.nom, family=famille,
                               param=getattr(s, 'gamma', np.nan), variant=nom_v, **res))
    return lignes


def _calibrer(ticker, date):
    df, tr = charger_et_nettoyer(date, ticker)
    return ticker, date, estimate_as_parameters(tr, df.attrs['T'], LOT), estimate_sigma(df)


def _une_serie(ticker, famille, gamma, calibs, nb_jours):
    """Mode multi-jours : une stratégie jouée jour après jour (séquentiel : le stock se reporte)."""
    s = {"naive": lambda: NaiveStrategy(), "AS": lambda: OptimalStrategy(gamma),
         "CJ": lambda: CarteaJaimungalStrategy(gamma)}[famille]()
    df = run_backtest_multijours(s, ticker, nb_jours, reporter=True, calibs=calibs, verbose=False)
    df["family"], df["param"], df["variant"] = famille, gamma, "base"
    return df.to_dict("records")


def main_multijours(args):
    tickers = ["AAPL"] if args.quick else ["AAPL", "NVDA"]
    nb = 11 if args.quick else 1000
    t0 = time.time()
    # 1) calibrations (indépendantes jour par jour -> en parallèle)
    calibs = {tk: {} for tk in tickers}
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(_calibrer, tk, d) for tk in tickers for d in lister_dates_disponibles(nb, tk)[:-1]]
        for f in as_completed(futs):
            tk, d, p, s = f.result()
            calibs[tk][d] = (p, s)
    print(f"✅ calibrations faites ({time.time() - t0:.0f}s)")
    # 2) une série séquentielle par (ticker, stratégie), les séries en parallèle
    specs = [("naive", np.nan)] + [("AS", g) for g in GAMMA_AS] + [("CJ", g) for g in GAMMA_CJ]
    lignes = []
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(_une_serie, tk, f, g, calibs[tk], nb): (tk, f, g) for tk in tickers for f, g in specs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                lignes += f.result()
            except Exception as e:
                print("❌ ERREUR", futs[f], repr(e))
            print(f"  {i}/{len(futs)} séries  ({time.time() - t0:.0f}s)", flush=True)
    df = pd.DataFrame(lignes).sort_values(["ticker", "date", "strategy"])
    fichier = "resultats_multijours_quick.csv" if args.quick else "resultats_multijours.csv"
    df.to_csv(fichier, index=False)
    print(f"💾 Résultats sauvegardés : {fichier}")


def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # emojis OK même si la sortie est redirigée
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--mode", choices=["intraday", "multijours"], default="intraday",
                    help="intraday : stock soldé chaque soir ; multijours : stock reporté + financement SOFR")
    args = ap.parse_args()
    if args.mode == "multijours":
        return main_multijours(args)
    tickers = ["AAPL"] if args.quick else ["AAPL", "NVDA"]
    taches = []
    for tk in tickers:
        ds = lister_dates_disponibles(11 if args.quick else 1000, tk)
        taches += [(tk, ds[k - 1], ds[k]) for k in range(1, len(ds))]
    print(f"🚀 {len(taches)} journées à simuler")
    lignes, t0 = [], time.time()
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(_une_journee, *t): t for t in taches}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                lignes += f.result()
            except Exception as e:
                print("❌ ERREUR", futs[f], repr(e))
            if i % 20 == 0 or i == len(taches):
                print(f"  {i}/{len(taches)}  ({time.time() - t0:.0f}s)", flush=True)
    df = pd.DataFrame(lignes).sort_values(["ticker", "date", "strategy", "variant"])
    fichier = "resultats_backtest_quick.csv" if args.quick else "resultats_backtest.csv"
    df.to_csv(fichier, index=False)
    print(f"💾 Résultats sauvegardés : {fichier}")


if __name__ == "__main__":
    main()
