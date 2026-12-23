"""
Corrélation entre AAPL et NVDA.

Pour chaque jour commun aux deux actions :
  * on reconstruit le mid (milieu bid/ask) des deux titres sur une grille de temps commune
    (temps absolu, car les données des deux titres ne commencent pas forcément au même instant) ;
  * on calcule les rendements sur différents horizons (100 ms ... 5 min) et leur corrélation ;
  * lead-lag : corrélation entre le rendement d'AAPL à t et celui de NVDA à t + décalage.
On ajoute la corrélation des rendements journaliers (clôture à clôture).

Sortie : results/correlation.png + tableau dans la console.
Usage  : python correlation.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data import lister_dates_disponibles, charger_evenements

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

PAS = 0.1                                        # grille de 100 ms
HORIZONS = [0.1, 0.5, 1, 5, 10, 30, 60, 300]     # secondes
LAGS = np.arange(-20, 21)                        # décalages en pas de 100 ms (±2 s)
OUT = Path(__file__).parent / "results"


def mid_sur_grille(date, ticker, t0, t1):
    """Mid sur la grille [t0, t1) (secondes depuis minuit UTC), dernière valeur connue."""
    d = charger_evenements(date, ticker)
    debut = pd.Timestamp(str(d["start"])).tz_convert("UTC")
    t_abs = (debut - debut.normalize()).total_seconds() + d["t"]
    mid = (d["bid"] + d["ask"]) / 2
    grille = np.arange(t0, t1, PAS)
    i = np.searchsorted(t_abs, grille, side="right") - 1
    return mid[np.clip(i, 0, None)], t_abs[0], t_abs[-1]


def bornes(date, ticker):
    d = charger_evenements(date, ticker)
    debut = pd.Timestamp(str(d["start"])).tz_convert("UTC")
    s = (debut - debut.normalize()).total_seconds()
    return s + d["t"][0], s + d["t"][-1], (d["bid"][-1] + d["ask"][-1]) / 2


def main():
    dates = sorted(set(lister_dates_disponibles(ticker="AAPL")) & set(lister_dates_disponibles(ticker="NVDA")))
    corr = {h: [] for h in HORIZONS}
    leadlag = []
    clotures = []
    for k, date in enumerate(dates):
        a0, a1, ca = bornes(date, "AAPL")
        n0, n1, cn = bornes(date, "NVDA")
        clotures.append((date, ca, cn))
        t0, t1 = max(a0, n0), min(a1, n1)
        if t1 - t0 < 600:
            continue
        ma, _, _ = mid_sur_grille(date, "AAPL", t0, t1)
        mn, _, _ = mid_sur_grille(date, "NVDA", t0, t1)
        la, ln = np.log(ma), np.log(mn)
        for h in HORIZONS:
            s = int(round(h / PAS))
            ra, rn = la[s::s] - la[:-s:s], ln[s::s] - ln[:-s:s]
            if len(ra) > 10 and ra.std() > 0 and rn.std() > 0:
                corr[h].append(np.corrcoef(ra, rn)[0, 1])
        ra, rn = np.diff(la), np.diff(ln)
        ligne = []
        for L in LAGS:   # L > 0 : AAPL aujourd'hui vs NVDA plus tard (AAPL mène)
            x, y = (ra[:len(ra) - L], rn[L:]) if L >= 0 else (ra[-L:], rn[:len(rn) + L])
            ligne.append(np.corrcoef(x, y)[0, 1])
        leadlag.append(ligne)
        print(f"\r{k + 1}/{len(dates)} jours", end="", flush=True)
    print()

    c = pd.DataFrame(clotures, columns=["date", "AAPL", "NVDA"]).set_index("date")
    rj = np.log(c).diff().dropna()
    corr_jour = rj.corr().iloc[0, 1]

    moy = {h: np.mean(v) for h, v in corr.items()}
    ll = np.nanmean(np.array(leadlag), axis=0)

    print("\nCorrélation des rendements AAPL / NVDA (moyenne sur", len(leadlag), "jours)")
    for h in HORIZONS:
        print(f"  horizon {h:>6g} s : {moy[h]:.2f}")
    print(f"  journalier (clôture à clôture, {len(rj)} jours) : {corr_jour:.2f}")
    j = int(np.argmax(ll))
    print(f"\nLead-lag (rendements 100 ms) : max {ll[j]:.3f} au décalage {LAGS[j] * PAS * 1000:+.0f} ms "
          f"(décalage 0 : {ll[LAGS == 0][0]:.3f}, +100 ms : {ll[LAGS == 1][0]:.3f}, -100 ms : {ll[LAGS == -1][0]:.3f})")

    # ---------- figure ----------
    INK, GRID, BLUE = "#1f2328", "#d0d7de", "#2a6fdb"
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
    ax = axes[0]
    xs = HORIZONS + [23400]
    ys = [moy[h] for h in HORIZONS] + [corr_jour]
    ax.plot(xs, ys, "-o", color=BLUE, lw=2, ms=6)
    for x, y in zip(xs, ys):
        ax.annotate(f"{y:.2f}", (x, y), textcoords="offset points", xytext=(0, 8), ha="center",
                    fontsize=8, color=INK)
    ax.set_xscale("log")
    ax.set_xticks(xs)
    ax.set_xticklabels(["100ms", "0.5s", "1s", "5s", "10s", "30s", "1min", "5min", "1 jour"], fontsize=8)
    ax.set_ylim(0, 1)
    ax.set_ylabel("corrélation des rendements")
    ax.set_title("Corrélation AAPL / NVDA selon l'horizon", loc="left", fontsize=11)

    ax = axes[1]
    ax.bar(LAGS * PAS * 1000, ll, width=80, color=BLUE)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xlabel("décalage (ms) : > 0 = AAPL avant NVDA, < 0 = NVDA avant AAPL")
    ax.set_ylabel("corrélation (rendements 100 ms)")
    ax.set_title("Lead-lag : qui bouge en premier ?", loc="left", fontsize=11)

    for ax in axes:
        ax.grid(True, color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.text(0.01, 0.01, f"{len(leadlag)} jours communs, mid = (bid+ask)/2, séance régulière seulement.",
             fontsize=8, color="#57606a")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / "correlation.png", dpi=150)
    print("\nFigure :", OUT / "correlation.png")


if __name__ == "__main__":
    main()
