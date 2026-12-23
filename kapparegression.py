import numpy as np
import pandas as pd


def regrouper_ordres_marche(df_trades_enriched):
    """
    Un ordre au marché qui 'balaye' plusieurs prix apparaît comme plusieurs prints au
    même instant. On les regroupe : profondeur atteinte = print le plus éloigné du mid.
    """
    tr = df_trades_enriched
    s = np.where(tr['side'].to_numpy() == 'BUY', 1, -1)
    t = tr['t'].to_numpy()
    profondeur = s * (tr['value'].to_numpy() - tr['Mid'].to_numpy())
    nouveau = np.ones(len(t), bool)
    nouveau[1:] = (np.abs(np.diff(t)) > 1e-4) | (np.diff(s) != 0)
    groupe = np.cumsum(nouveau) - 1
    mo = pd.DataFrame({'g': groupe, 's': s, 'dep': profondeur,
                       'vol': tr['volume'].to_numpy(), 't': t})
    return mo.groupby('g').agg(s=('s', 'first'), dep=('dep', 'max'),
                               vol=('vol', 'sum'), t=('t', 'first'))


def estimate_as_parameters(df_trades_enriched, duree, lot=100, r2_min=0.5,
                           grille=np.round(np.arange(0.005, 0.0301, 0.005), 4)):
    """
    Estime kappa et A de  Lambda(delta) = A * exp(-kappa * delta)  par régression
    linéaire de ln(Lambda) sur delta  :  ln Lambda = ln A - kappa * delta.

    Lambda(delta) = volume agressif (en lots / seconde) des ordres au marché qui
    atteignent AU MOINS la profondeur delta : c'est le volume qui exécuterait un ordre
    limite placé à delta du mid (fonction de survie).

    La grille de profondeurs est fixe (0,5 c à 3 c) : des tranches à effectif égal
    (quantiles) donneraient un lambda constant par construction, donc une pente nulle.

    Renvoie un dict : kappa, A, A_ask, A_bid (intensités par côté à kappa commun), r2.
    """
    FALLBACK = dict(kappa=100.0, A=1.0, A_ask=1.0, A_bid=1.0, r2=np.nan, fallback=True)

    if df_trades_enriched is None or df_trades_enriched.empty or duree <= 0:
        print("⚠️  Pas de trades : fallback.")
        return FALLBACK

    mo = regrouper_ordres_marche(df_trades_enriched)

    lam = {}
    for side, nom in ((1, 'ask'), (-1, 'bid')):
        m = mo[mo.s == side]
        lam[nom] = np.array([m.vol[m.dep >= g - 1e-9].sum() for g in grille]) / (lot * duree)
    lam_moy = 0.5 * (lam['ask'] + lam['bid'])
    ok = lam_moy > 0
    if ok.sum() < 3:
        print("⚠️  Pas assez de profondeurs observées : fallback.")
        return FALLBACK

    # Régression linéaire : ln(lambda) = ln(A) - kappa * delta
    x, y = grille[ok], np.log(lam_moy[ok])
    slope, intercept = np.polyfit(x, y, 1)
    y_pred = slope * x + intercept
    r2 = 1 - np.sum((y - y_pred) ** 2) / np.sum((y - y.mean()) ** 2)

    if slope >= 0:
        print(f"⚠️  Pente positive ({slope:.2f}) : relation anormale, fallback.")
        return FALLBACK
    if r2 < r2_min:
        # On garde l'estimation : un fallback arbitraire (A=1) serait pire qu'une
        # régression bruitée. On le signale seulement.
        print(f"⚠️  R²={r2:.2f} < {r2_min} : estimation conservée mais peu fiable.")

    kappa = -slope
    # intensité de chaque côté à kappa commun (le modèle CJ impose un kappa commun)
    A_ask = np.exp(np.mean(np.log(np.maximum(lam['ask'][ok], 1e-12)) + kappa * x))
    A_bid = np.exp(np.mean(np.log(np.maximum(lam['bid'][ok], 1e-12)) + kappa * x))
    return dict(kappa=float(kappa), A=float(np.exp(intercept)), A_ask=float(A_ask),
                A_bid=float(A_bid), r2=float(r2), fallback=False)


def estimate_sigma(df_nbbo):
    """Volatilité du mid en $/sqrt(s), mesurée sur une grille d'une seconde."""
    T = df_nbbo.attrs['T']
    grille = np.arange(0.0, T, 1.0)
    t = df_nbbo['t'].to_numpy()
    idx = np.clip(np.searchsorted(t, grille, side='right') - 1, 0, len(t) - 1)
    mid = df_nbbo['Mid'].to_numpy()[idx]
    return float(np.sqrt(np.mean(np.diff(mid) ** 2)))
