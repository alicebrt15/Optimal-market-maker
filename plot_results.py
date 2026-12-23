"""
Analyse des résultats de simu.py (resultats_backtest.csv) -> results/*.png + results/RESULTATS.md
et tableau de bord interactif plotly (plot_backtest_results).

Protocole :
  * période in-sample = 40 premiers jours de chaque ticker : on y choisit, pour AS et CJ,
    le gamma au meilleur Sharpe (PnL net) ;
  * période out-of-sample = jours restants : seuls ces chiffres servent au verdict.
  * PnL brut = sans frais. PnL net = + rebate maker par action exécutée passivement
    - fee taker sur la liquidation de fin de journée (REBATE / TAKER_FEE).

Usage :  python plot_results.py           (PNG + RESULTATS.md)
         python plot_results.py --show    (+ tableau de bord plotly dans le navigateur)
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data import lister_dates_disponibles, charger_et_nettoyer
from kapparegression import estimate_as_parameters, estimate_sigma, regrouper_ordres_marche
from stat_tools import NaiveStrategy, CarteaJaimungalStrategy
from simu import simuler_journee

ROOT = Path(__file__).resolve().parent
R = ROOT / "results"
L = 100
REBATE = 0.0025     # $/action, rebate maker typique NYSE/Nasdaq (0.20-0.30 c)
TAKER_FEE = 0.0030  # $/action
N_IS = 40
COL = {"CJ": "#2a78d6", "AS": "#1baf7a", "naive": "#eda100"}
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "axes.edgecolor": INK2,
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
    "lines.linewidth": 2, "legend.frameon": False,
})


def load():
    df = pd.read_csv(ROOT / "resultats_backtest.csv")
    df["variant"] = df["variant"].fillna("base")
    df["shares"] = df["n_fills"] * L
    df["pnl_net"] = df["pnl"] + REBATE * df["shares"] - TAKER_FEE * df["inv_close"].abs()
    dates = {tk: sorted(g.date.unique()) for tk, g in df.groupby("ticker")}
    df["sample"] = [("IS" if dates[t].index(d) < N_IS else "OOS") for t, d in zip(df.ticker, df.date)]
    return df


def stats(g):
    p, pn = g.pnl.values, g.pnl_net.values
    cum = np.cumsum(pn)
    sh = g.shares.sum()
    return pd.Series({
        "jours": len(g),
        "PnL brut moyen $/j": p.mean(),
        "PnL net moyen $/j": pn.mean(),
        "écart-type net $/j": pn.std(ddof=1),
        "Sharpe net annualisé": pn.mean() / pn.std(ddof=1) * np.sqrt(252) if pn.std() > 0 else np.nan,
        "% jours > 0 (net)": 100 * (pn > 0).mean(),
        "max drawdown net $": (np.maximum.accumulate(cum) - cum).max(),
        "actions exécutées/j": g.shares.mean(),
        "spread capturé c/action": 100 * g.spread_pnl.sum() / sh,
        "markout 1s c/action": 100 * g.markout_1s.sum() / sh,
        "markout 60s c/action": 100 * g.markout_60s.sum() / sh,
        "PnL brut c/action": 100 * g.pnl.sum() / sh,
        "rebate point mort c/action": -100 * (g.pnl.sum() - TAKER_FEE * g.inv_close.abs().sum()) / sh,
        "|inventaire| moyen": g.mean_abs_inv.mean(),
    })


def select(df):
    base = df[df.variant == "base"]
    chosen = {"naive": "naive_join"}
    for tk in df.ticker.unique():
        for fam in ["AS", "CJ"]:
            g = base[(base.ticker == tk) & (base.family == fam) & (base["sample"] == "IS")]
            s = g.groupby("strategy").pnl_net.agg(lambda x: x.mean() / x.std())
            chosen[(tk, fam)] = s.idxmax()
    return chosen


def fig_frontier(df):
    base = df[df.variant == "base"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for ax, tk in zip(axes, sorted(df.ticker.unique())):
        g = base[base.ticker == tk].groupby(["family", "param", "strategy"], dropna=False).pnl_net.agg(["mean", "std"]).reset_index()
        for fam, lab in [("CJ", "Cartea-Jaimungal"), ("AS", "Avellaneda-Stoikov"), ("naive", "Naïf (join)")]:
            h = g[g.family == fam].sort_values("param")
            ax.plot(h["std"], h["mean"], "-o" if len(h) > 1 else "o", color=COL[fam], ms=8, label=lab,
                    mec="#fcfcfb", mew=2)
            if fam == "CJ":
                for _, r in h.iloc[[0, -1]].iterrows():
                    ax.annotate(f"γ={r.param:g}", (r["std"], r["mean"]), textcoords="offset points",
                                xytext=(6, -12), color=INK2, fontsize=9)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_title(f"{tk} — risque / rendement (net de rebate {REBATE*100:.2f} c)", loc="left")
        ax.set_xlabel("écart-type du PnL journalier ($)")
        ax.set_ylabel("PnL journalier moyen ($)")
    axes[0].legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(R / "frontiere.png", dpi=140)
    plt.close(fig)


def fig_cumul(df, chosen):
    oos = df[(df["sample"] == "OOS") & (df.variant == "base")]
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), sharex="col")
    for j, tk in enumerate(sorted(df.ticker.unique())):
        for i, col in enumerate(["pnl", "pnl_net"]):
            ax = axes[i, j]
            for fam, lab in [("CJ", "CJ"), ("AS", "AS"), ("naive", "Naïf")]:
                s = chosen["naive"] if fam == "naive" else chosen[(tk, fam)]
                g = oos[(oos.ticker == tk) & (oos.strategy == s)].sort_values("date")
                ax.plot(pd.to_datetime(g.date), g[col].cumsum(), color=COL[fam],
                        label=f"{lab} ({s})" if fam != "naive" else lab)
            ax.axhline(0, color=INK2, lw=0.8)
            ax.set_title(f"{tk} — PnL cumulé hors échantillon, {'brut' if col == 'pnl' else 'net de rebate'}", loc="left", fontsize=10)
            ax.set_ylabel("$")
            if i == 0:
                ax.legend(fontsize=8, loc="lower left")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(R / "pnl_cumule_oos.png", dpi=140)
    plt.close(fig)


def fig_decomp(df, chosen):
    oos = df[(df["sample"] == "OOS") & (df.variant == "base")]
    rows = []
    for tk in sorted(df.ticker.unique()):
        for fam in ["naive", "AS", "CJ"]:
            s = chosen["naive"] if fam == "naive" else chosen[(tk, fam)]
            g = oos[(oos.ticker == tk) & (oos.strategy == s)]
            sh = g.shares.sum()
            rows.append(dict(lab=f"{tk}\n{fam}", fam=fam,
                             spread=100 * g.spread_pnl.sum() / sh,
                             invent=100 * (g.inventory_pnl.sum()) / sh,
                             liq=-100 * (g.liq_cost.sum() + TAKER_FEE * g.inv_close.abs().sum()) / sh,
                             rebate=100 * REBATE))
    d = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(11, 4.6))
    x = np.arange(len(d))
    w = 0.2
    for k, (c, lab, colr) in enumerate([("spread", "spread capturé vs mid", "#2a78d6"),
                                        ("invent", "sélection adverse + inventaire", "#e34948"),
                                        ("liq", "liquidation au close", "#6250d6"),
                                        ("rebate", f"rebate maker ({REBATE*100:.2f} c)", "#1baf7a")]):
        ax.bar(x + (k - 1.5) * w, d[c], w - 0.02, color=colr, label=lab)
    tot = d.spread + d.invent + d.liq + d.rebate
    ax.scatter(x, tot, color=INK, zorder=5, s=36, marker="D", label="total net")
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xticks(x, d.lab)
    ax.set_ylabel("cents par action exécutée")
    ax.set_title("D'où vient le PnL ? (hors échantillon)", loc="left")
    ax.legend(ncol=5, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(R / "decomposition_pnl.png", dpi=140)
    plt.close(fig)


def fig_calibration(df):
    c = df[(df.strategy == "naive_join") & (df.variant == "base")].sort_values("date")
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.6))
    for tk, ls in [("AAPL", "-"), ("NVDA", "--")]:
        g = c[c.ticker == tk]
        x = pd.to_datetime(g.date)
        axes[0].plot(x, g.kappa, ls, color=COL["CJ"], lw=1.5, label=tk)
        axes[1].plot(x, 0.5 * (g.A_ask + g.A_bid), ls, color=COL["CJ"], lw=1.5, label=tk)
        axes[2].plot(x, 100 * g.sigma, ls, color=COL["CJ"], lw=1.5, label=tk)
    for ax, t in zip(axes, ["κ ($⁻¹) — décroissance de l'exécution", "A (lots/s) — intensité à δ=0", "σ (c/√s) — vol du mid"]):
        ax.set_title(t, loc="left", fontsize=10)
        ax.legend(fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(R / "calibration.png", dpi=140)
    plt.close(fig)


def fig_policy_and_day(chosen):
    tk = "AAPL"
    ds = lister_dates_disponibles(1000, tk)
    veille, jour = ds[69], ds[70]
    df_v, tr_v = charger_et_nettoyer(veille, tk)
    params = estimate_as_parameters(tr_v, df_v.attrs["T"], L)
    sigma = estimate_sigma(df_v)
    df_j, _ = charger_et_nettoyer(jour, tk)
    T = df_j.attrs["T"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
    n = np.arange(-10, 11) * L
    ramp = ["#9ec5f4", "#5598e7", "#256abf", "#0d366b"]
    for colr, g in zip(ramp, [0.0, 0.1, 1.0, 3.0]):
        cj = CarteaJaimungalStrategy(g)
        cj.calibrer(params, sigma)
        dA, dB = cj.tables(T)
        axes[0].plot(n, 100 * dA[0], color=colr, label=f"ask, γ={g:g}")
        axes[0].plot(n, 100 * dB[0], color=colr, ls="--")
    axes[0].axhline(0, color=INK2, lw=0.8)
    axes[0].set_xlabel("inventaire (actions)")
    axes[0].set_ylabel("distance au mid δ (cents)")
    axes[0].set_title(f"Politique CJ calibrée ({tk}, {veille}) — trait plein ask, pointillé bid", loc="left", fontsize=10)
    axes[0].legend(fontsize=8)

    sel = chosen[(tk, "CJ")]
    cj = CarteaJaimungalStrategy(float(sel.split("_g")[1]))
    cj.calibrer(params, sigma)
    for lab, strat, fam in [("Naïf (join)", NaiveStrategy(), "naive"), (f"CJ ({sel})", cj, "CJ")]:
        res = simuler_journee(df_j, strat)
        ft, fs, _, _ = res["fills"]
        axes[1].step(np.r_[0, ft] / 60, np.r_[0, np.cumsum(fs) * L], where="post", color=COL[fam], lw=1.2,
                     label=f"{lab} : PnL brut {res['pnl']:+,.0f} $")
    axes[1].set_xlabel("minutes depuis le début des données")
    axes[1].set_ylabel("inventaire (actions)")
    axes[1].set_title(f"Inventaire intraday, {tk} {jour}", loc="left", fontsize=10)
    axes[1].legend(fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(R / "politique_et_inventaire.png", dpi=140)
    plt.close(fig)


def realized_spread_table():
    """Realized spread d'un ordre limite à delta du mid, sur TOUS les ordres au marché
    (indépendant de toute stratégie) : delta - mouvement du mid après h secondes."""
    out = []
    for tk in ["AAPL", "NVDA"]:
        acc = []
        for dt in lister_dates_disponibles(1000, tk)[::5]:
            df, tr = charger_et_nettoyer(dt, tk)
            mo = regrouper_ordres_marche(tr)
            t, mid = df["t"].to_numpy(), df["Mid"].to_numpy()
            j0 = np.clip(np.searchsorted(t, mo.t.values, side="left") - 1, 0, None)
            for h in [1, 10, 60]:
                j = np.searchsorted(t, mo.t.values + h, side="right") - 1
                mo[f"mv{h}"] = mo.s.values * (mid[j] - mid[j0])
            acc.append(mo)
        mo = pd.concat(acc)
        for dl in [0.005, 0.01, 0.015, 0.02]:
            m = mo[mo.dep >= dl - 1e-9]
            r = {"ticker": tk, "δ (c)": dl * 100, "part des MO": f"{100*len(m)/len(mo):.0f} %"}
            for h in [1, 10, 60]:
                r[f"RS {h}s (c)"] = round(100 * (dl - np.average(m[f"mv{h}"], weights=m.vol)), 2)
            out.append(r)
    return pd.DataFrame(out)


def plot_backtest_results(df=None, chosen=None):
    """Tableau de bord interactif (plotly) : PnL cumulé net hors échantillon et inventaire
    moyen par jour, pour la stratégie retenue de chaque famille."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    if df is None:
        df = load()
    if chosen is None:
        chosen = select(df)
    oos = df[(df["sample"] == "OOS") & (df.variant == "base")]
    tickers = sorted(df.ticker.unique())
    fig = make_subplots(rows=2, cols=len(tickers), shared_xaxes=True, vertical_spacing=0.1,
                        subplot_titles=[f"{tk} — PnL cumulé net ($)" for tk in tickers]
                        + [f"{tk} — |inventaire| moyen (actions)" for tk in tickers])
    for j, tk in enumerate(tickers, 1):
        for fam in ["naive", "AS", "CJ"]:
            s = chosen["naive"] if fam == "naive" else chosen[(tk, fam)]
            g = oos[(oos.ticker == tk) & (oos.strategy == s)].sort_values("date")
            fig.add_trace(go.Scatter(x=g.date, y=g.pnl_net.cumsum(), mode="lines", name=f"{tk} {s}",
                                     line=dict(color=COL[fam], width=2), legendgroup=s), row=1, col=j)
            fig.add_trace(go.Scatter(x=g.date, y=g.mean_abs_inv, mode="lines", name=f"{tk} {s}",
                                     line=dict(color=COL[fam], width=1), legendgroup=s, showlegend=False),
                          row=2, col=j)
    fig.update_layout(title_text="Market making : naïf vs Avellaneda-Stoikov vs Cartea-Jaimungal (hors échantillon)",
                      height=800, template="plotly_white", hovermode="x unified")
    fig.show()


def load_multijours():
    """Résultats du mode multi-jours (stock reporté + financement SOFR), ou None."""
    f = ROOT / "resultats_multijours.csv"
    if not f.exists():
        return None
    df = pd.read_csv(f)
    df["variant"] = "base"
    df["shares"] = df["n_fills"] * L
    # net = rebate - financement de la nuit - fee taker seulement si on a liquidé
    df["pnl_net"] = (df["pnl"] - df["funding"] + REBATE * df["shares"]
                     - TAKER_FEE * df["inv_close"].abs() * df["liquide"].astype(float))
    dates = {tk: sorted(g.date.unique()) for tk, g in df.groupby("ticker")}
    df["sample"] = [("IS" if dates[t].index(d) < N_IS else "OOS") for t, d in zip(df.ticker, df.date)]
    return df


def comparer_modes(df_intra, df_mj):
    """Pour chaque ticker et famille : stratégie choisie in-sample dans CHAQUE mode,
    puis comparaison hors échantillon intraday vs multi-jours."""
    ch_i, ch_m = select(df_intra), select(df_mj)
    lignes = []
    for tk in sorted(df_mj.ticker.unique()):
        for fam in ["naive", "AS", "CJ"]:
            for mode, d, ch in [("intraday", df_intra, ch_i), ("multi-jours", df_mj, ch_m)]:
                s = ch["naive"] if fam == "naive" else ch[(tk, fam)]
                g = d[(d.ticker == tk) & (d.strategy == s) & (d.variant == "base") & (d["sample"] == "OOS")]
                pn = g.pnl_net.values
                cum = np.cumsum(pn)
                lignes.append({
                    "ticker": tk, "famille": fam, "mode": mode, "stratégie": s,
                    "PnL net $/j": pn.mean(), "écart-type $/j": pn.std(ddof=1),
                    "Sharpe annualisé": pn.mean() / pn.std(ddof=1) * np.sqrt(252),
                    "max drawdown $": (np.maximum.accumulate(cum) - cum).max(),
                    "PnL de nuit $/j": g["pnl_nuit"].mean() if "pnl_nuit" in g else 0.0,
                    "financement $/j": g["funding"].mean() if "funding" in g else 0.0,
                    "coût liquidation $/j": (g.liq_cost + TAKER_FEE * g.inv_close.abs()
                                             * (g["liquide"].astype(float) if "liquide" in g else 1.0)).mean(),
                    "|stock du soir| moyen": g.inv_close.abs().mean(),
                })
    return pd.DataFrame(lignes), ch_i, ch_m


def fig_modes(df_intra, df_mj, ch_i, ch_m):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for ax, tk in zip(axes, sorted(df_mj.ticker.unique())):
        for fam in ["naive", "AS", "CJ"]:
            for mode, d, ch, ls in [("intraday", df_intra, ch_i, "--"), ("multi-jours", df_mj, ch_m, "-")]:
                s = ch["naive"] if fam == "naive" else ch[(tk, fam)]
                g = d[(d.ticker == tk) & (d.strategy == s) & (d.variant == "base") & (d["sample"] == "OOS")].sort_values("date")
                ax.plot(pd.to_datetime(g.date), g.pnl_net.cumsum(), ls, color=COL[fam], lw=1.8,
                        label=f"{fam} {mode}")
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_title(f"{tk} — PnL net cumulé hors échantillon (plein = multi-jours, tirets = intraday)",
                     loc="left", fontsize=9)
        ax.set_ylabel("$")
    axes[0].legend(fontsize=8, loc="lower left", ncol=2)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(R / "intraday_vs_multijours.png", dpi=140)
    plt.close(fig)


CIBLES = [50, 100, 200]   # cible de risque : |stock| moyen maximum, en actions


def selection_cible_risque(df):
    """
    Choix de γ par une cible de risque (au lieu du meilleur Sharpe) :
    pour chaque cible, on prend le PLUS PETIT γ (= le moins contraint, celui qui trade le plus)
    dont le |stock| moyen sur les 40 jours in-sample reste sous la cible.
    On vérifie ensuite hors échantillon que la cible est tenue, et on regarde le PnL.
    Avantage : le choix ne regarde pas le PnL, donc pas de sur-apprentissage sur le rendement,
    et AS / CJ sont comparés à risque égal.
    """
    base = df[df.variant == "base"]
    rows = []
    for tk in sorted(df.ticker.unique()):
        for cible in CIBLES:
            for fam in ["AS", "CJ"]:
                g = base[(base.ticker == tk) & (base.family == fam)]
                inv_is = g[g["sample"] == "IS"].groupby("strategy").agg(param=("param", "first"),
                                                                      inv=("mean_abs_inv", "mean"))
                ok = inv_is[inv_is.inv <= cible].sort_values("param")
                if ok.empty:
                    continue
                s = ok.index[0]
                o = g[(g["sample"] == "OOS") & (g.strategy == s)].sort_values("date")
                cum = o.pnl_net.cumsum().values
                inv_oos = o.mean_abs_inv.mean()
                rows.append({"ticker": tk, "cible |stock| moyen": cible, "famille": fam, "γ choisi": s,
                             "|stock| IS": ok.inv.iloc[0], "|stock| OOS": inv_oos,
                             "cible tenue OOS": "oui" if inv_oos <= cible * 1.1 else "non",
                             "PnL net OOS $/j": o.pnl_net.mean(), "écart-type $/j": o.pnl_net.std(),
                             "max drawdown $": (np.maximum.accumulate(cum) - cum).max()})
    return pd.DataFrame(rows)


def fig_cible_risque(df):
    """PnL net hors échantillon en fonction du |stock| moyen : comparaison à risque égal."""
    oos = df[(df.variant == "base") & (df["sample"] == "OOS")]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    for ax, tk in zip(axes, sorted(df.ticker.unique())):
        g = oos[oos.ticker == tk].groupby(["family", "param", "strategy"], dropna=False).agg(
            inv=("mean_abs_inv", "mean"), pnl=("pnl_net", "mean")).reset_index()
        for c in CIBLES:
            ax.axvline(c, color=INK2, lw=0.8, ls=":")
            ax.text(c, 1.0, f" cible {c}", transform=ax.get_xaxis_transform(), fontsize=8,
                    color=INK2, va="top")
        for fam, lab in [("CJ", "Cartea-Jaimungal"), ("AS", "Avellaneda-Stoikov"), ("naive", "Naïf (join)")]:
            h = g[g.family == fam].sort_values("inv")
            ax.plot(h.inv, h.pnl, "-o" if len(h) > 1 else "o", color=COL[fam], ms=8, label=lab,
                    mec="#fcfcfb", mew=2)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_xscale("log")
        ax.set_title(f"{tk} — PnL net selon le risque d'inventaire (hors échantillon)", loc="left", fontsize=10)
        ax.set_xlabel("|stock| moyen (actions, échelle log)")
        ax.set_ylabel("PnL net moyen $/j")
    axes[0].legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    fig.savefig(R / "cible_risque.png", dpi=140)
    plt.close(fig)


def md(df, fmt="{:,.2f}"):
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        cells = [fmt.format(v) if isinstance(v, (float, np.floating)) else str(v) for v in r.values]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    R.mkdir(exist_ok=True)
    df = load()
    chosen = select(df)
    fig_frontier(df); fig_cumul(df, chosen); fig_decomp(df, chosen)
    fig_calibration(df); fig_policy_and_day(chosen)

    oos = df[df["sample"] == "OOS"]
    tabs = []
    for tk in sorted(df.ticker.unique()):
        rows = []
        for fam in ["naive", "AS", "CJ"]:
            s = chosen["naive"] if fam == "naive" else chosen[(tk, fam)]
            g = oos[(oos.ticker == tk) & (oos.strategy == s) & (oos.variant == "base")]
            rows.append(stats(g).rename(s))
        tabs.append((tk, pd.DataFrame(rows).T))
    allgrid = (df[df.variant == "base"].groupby(["ticker", "strategy"]).apply(stats)
               [["PnL brut moyen $/j", "PnL net moyen $/j", "écart-type net $/j", "Sharpe net annualisé",
                 "actions exécutées/j", "PnL brut c/action", "|inventaire| moyen"]].reset_index())
    sens = []
    for tk in sorted(df.ticker.unique()):
        for s in [chosen["naive"], chosen[(tk, "CJ")]]:
            for v in ["lat0", "lat1ms", "base", "lat50ms", "q3"]:
                g = oos[(oos.ticker == tk) & (oos.strategy == s) & (oos.variant == v)]
                st = stats(g)
                sens.append({"ticker": tk, "stratégie": s, "variante": v,
                             "PnL brut $/j": st["PnL brut moyen $/j"], "PnL net $/j": st["PnL net moyen $/j"],
                             "actions/j": st["actions exécutées/j"], "PnL brut c/action": st["PnL brut c/action"]})
    sens = pd.DataFrame(sens)
    rs = realized_spread_table()

    with open(R / "RESULTATS.md", "w", encoding="utf-8") as f:
        f.write("# Résultats — market making Cartea-Jaimungal\n\n")
        f.write(f"Walk-forward : paramètres calibrés sur J-1, appliqués à J. In-sample = {N_IS} premiers jours "
                f"(choix de γ au meilleur Sharpe net), hors échantillon = le reste. Latence 5 ms. Lot = {L} actions, inventaire max ±{10*L}. "
                f"Net = rebate maker {REBATE*100:.2f} c/action − fee taker {TAKER_FEE*100:.2f} c sur la liquidation.\n\n")
        f.write("Paramètres choisis in-sample : " + ", ".join(f"{k[0]} {k[1]} → `{v}`" for k, v in chosen.items() if isinstance(k, tuple)) + "\n\n")
        for tk, t in tabs:
            f.write(f"## {tk} — hors échantillon\n\n")
            t = t.reset_index().rename(columns={"index": "métrique"})
            f.write(md(t) + "\n\n")
        f.write("## Realized spread selon la profondeur (tous les MO lit, pondéré volume)\n\n")
        f.write("RS = δ − mouvement du mid dans le sens du MO après h. Négatif = un ordre limite à cette profondeur perd en moyenne.\n\n")
        f.write(md(rs) + "\n\n")
        f.write("## Sensibilité de l'exécution (hors échantillon)\n\n")
        f.write("base = latence 5 ms ; lat0 / lat1ms / lat50ms = autres latences ; q3 = file d'attente ×3 (latence 5 ms).\n\n")
        f.write(md(sens) + "\n\n")
        fig_cible_risque(df)
        f.write("## Choix de γ par une cible de risque\n\n")
        f.write("Au lieu du meilleur Sharpe, on fixe un risque maximum : |stock| moyen ≤ cible (en actions). "
                f"Pour chaque cible on prend le plus petit γ qui la respecte sur les {N_IS} jours in-sample "
                "(le moins contraint), puis on vérifie hors échantillon. Le choix ne regarde pas le PnL, "
                "et AS / CJ sont comparés à risque égal. « cible tenue » = |stock| OOS ≤ cible + 10 %.\n\n")
        f.write(md(selection_cible_risque(df)) + "\n\n")
        df_mj = load_multijours()
        if df_mj is not None:
            comp, ch_i, ch_m = comparer_modes(df, df_mj)
            fig_modes(df, df_mj, ch_i, ch_m)
            f.write("## Intraday vs multi-jours (stock reporté + financement SOFR)\n\n")
            f.write("Multi-jours : pas de liquidation le soir, le stock est repris le lendemain ; chaque nuit on paie "
                    "le SOFR du jour (Rates.xlsx) en ACT/360 sur le nombre réel de nuits, plus 0,25 %/an de frais "
                    "d'emprunt sur les positions courtes. « PnL de nuit » = variation de prix du stock reporté entre "
                    "16h00 et le début des données du lendemain (nuit + matinée). γ choisi in-sample dans chaque mode.\n\n")
            f.write(md(comp) + "\n\n")
        f.write("## Grille complète (tous les jours)\n\n")
        f.write(md(allgrid) + "\n")
    print("->", R / "RESULTATS.md")
    if "--show" in sys.argv:
        plot_backtest_results(df, chosen)


if __name__ == "__main__":
    main()
