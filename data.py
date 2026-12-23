import numpy as np
import pandas as pd
from pathlib import Path

# --- 1. CONFIGURATION ---
# Les données sont dans le projet : ticker=AAPL_US_Equity/date=YYYY-MM-DD/ticks.parquet
import os
chemin_dossier_parent = Path(__file__).resolve().parent
# Cache HORS de OneDrive : la synchronisation peut verrouiller / réécrire les fichiers
# pendant que plusieurs processus les lisent (observé : journées lues corrompues).
CACHE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Projet_SG_Marketmaking_cache"


def lister_dates_disponibles(nb_jours=130, ticker="AAPL"):
    """
    Parcourt le dossier des données et retourne une liste des N premières dates disponibles.
    """
    chemin_base = chemin_dossier_parent / f"ticker={ticker}_US_Equity"
    if not chemin_base.exists():
        print(f"❌ Dossier de base introuvable : {chemin_base}")
        return []

    dossiers = sorted(d.name.split('=')[1] for d in chemin_base.iterdir()
                      if d.is_dir() and d.name.startswith('date=')
                      and (d / "ticks.parquet").exists())
    return dossiers[:nb_jours]


def _construire_journee(date_voulue, ticker):
    """
    Lit le parquet brut et construit le flux d'événements utilisé par la simulation.

    Choix de nettoyage :
      * séance régulière uniquement (avant 16:00 New York) : pas d'after-hours ;
      * carnet (meilleur bid/ask + tailles) propagé en avant ;
      * tailles BID/ASK en round lots (x100) jusqu'au 31/10/2025 puis en actions :
        l'unité est détectée jour par jour ;
      * trades hors-bourse (exchange 'D' = TRF / dark pools) exclus : ils ne peuvent
        pas exécuter un ordre limite affiché sur un marché lit ;
      * chaque trade est signé avec la cotation qui précède :
        prix >= Ask -> acheteur agressif (+1), prix <= Bid -> vendeur agressif (-1).
    """
    chemin_fichier = chemin_dossier_parent / f"ticker={ticker}_US_Equity" / f"date={date_voulue}" / "ticks.parquet"
    df = pd.read_parquet(chemin_fichier, columns=["time", "event_type", "value", "volume", "exchange"])
    df = df.sort_values('time', kind="stable").reset_index(drop=True)

    et = df["time"].dt.tz_convert("America/New_York")
    cloture = et.dt.normalize() + pd.Timedelta(hours=16)
    df = df[et < cloture].reset_index(drop=True)
    cloture = cloture.iloc[0]
    et = et.iloc[:len(df)]

    ev = df["event_type"].to_numpy()
    is_bid, is_ask = ev == "BID", ev == "ASK"
    is_trade = (ev == "TRADE") & (df["exchange"].to_numpy() != "D")
    val = df["value"].to_numpy(float)
    vol = df["volume"].to_numpy(float)
    lot_quote = 100.0 if np.median(vol[is_bid | is_ask]) < 50 else 1.0

    bid = pd.Series(np.where(is_bid, val, np.nan)).ffill().to_numpy()
    ask = pd.Series(np.where(is_ask, val, np.nan)).ffill().to_numpy()
    bsz = pd.Series(np.where(is_bid, vol, np.nan)).ffill().to_numpy() * lot_quote
    asz = pd.Series(np.where(is_ask, vol, np.nan)).ffill().to_numpy() * lot_quote

    garde = ~np.isnan(bid) & ~np.isnan(ask) & (is_bid | is_ask | is_trade)
    side = np.zeros(len(df), np.int8)
    side[is_trade & (val >= ask - 1e-9)] = 1
    side[is_trade & (val <= bid + 1e-9)] = -1
    side[is_trade & (bid >= ask)] = 0   # carnet locké / croisé : sens indéterminé

    t0 = et.iloc[0]
    t = (et - t0).dt.total_seconds().to_numpy()
    return dict(t=t[garde], is_trade=is_trade[garde], price=val[garde], vol=vol[garde],
                bid=bid[garde], ask=ask[garde], bsz=bsz[garde], asz=asz[garde], side=side[garde],
                T=np.array((cloture - t0).total_seconds()), start=np.array(str(t0)))


def charger_evenements(date_voulue, ticker="AAPL", use_cache=True):
    """Flux d'événements sous forme de tableaux numpy (mis en cache dans _cache/)."""
    CACHE.mkdir(exist_ok=True)
    fc = CACHE / f"{ticker}_{date_voulue}.npz"
    if use_cache and fc.exists():
        try:
            with np.load(fc) as z:
                d = {k: z[k] for k in z.files}
            n = len(d["t"])
            # contrôle d'intégrité : tous les tableaux ont la même longueur, temps croissant
            if all(len(d[k]) == n for k in ("price", "vol", "bid", "ask", "bsz", "asz", "side")) \
                    and n > 0 and np.all(np.diff(d["t"]) >= 0):
                return d
        except Exception:
            pass  # cache illisible : on le reconstruit
    d = _construire_journee(date_voulue, ticker)
    import os, uuid
    tmp = CACHE / f".{fc.stem}.{uuid.uuid4().hex}.npz"
    np.savez(tmp, **d)
    os.replace(tmp, fc)  # écriture atomique (plusieurs processus en parallèle)
    return d


def charger_sofr(fichier="Rates.xlsx"):
    """
    Taux SOFR quotidien (onglet 'Rates' de Rates.xlsx, colonnes Date / SOFR en %).
    Renvoie une série en décimal (0.043 = 4.3 %) indexée par date, triée.
    """
    df = pd.read_excel(chemin_dossier_parent / fichier, sheet_name="Rates", usecols=[0, 1])
    df.columns = ["Date", "SOFR"]
    df = df.dropna()
    df["Date"] = pd.to_datetime(df["Date"])
    return (df.set_index("Date")["SOFR"].astype(float) / 100).sort_index()


def taux_du_jour(sofr, date_str):
    """SOFR publié pour ce jour (ou le dernier connu avant : jours fériés)."""
    return float(sofr.asof(pd.Timestamp(date_str)))


def charger_et_nettoyer(date_voulue="2025-09-10", ticker="AAPL"):
    """
    Renvoie (df_nbbo, df_trades_enriched).
      df_nbbo            : tous les événements avec le carnet (Bid, Ask, tailles, Mid, Spread)
      df_trades_enriched : trades agressifs (side BUY / SELL) avec le Mid au moment du trade
    La colonne 't' est le temps en secondes depuis le début des données ; la durée de la
    séance (jusqu'au close) est dans df_nbbo.attrs['T'].
    """
    try:
        d = charger_evenements(date_voulue, ticker)
    except FileNotFoundError:
        print(f"❌ Fichier introuvable : {ticker} {date_voulue}")
        return None

    df_nbbo = pd.DataFrame({
        't': d['t'], 'is_trade': d['is_trade'], 'value': d['price'], 'volume': d['vol'],
        'Bid': d['bid'], 'Ask': d['ask'], 'BidSize': d['bsz'], 'AskSize': d['asz'],
        'side_num': d['side'],
    })
    df_nbbo['Mid'] = (df_nbbo['Bid'] + df_nbbo['Ask']) / 2
    df_nbbo['Spread'] = df_nbbo['Ask'] - df_nbbo['Bid']
    df_nbbo.attrs['T'] = float(d['T'])
    df_nbbo.attrs['start'] = str(d['start'])

    df_trades_enriched = df_nbbo[df_nbbo['is_trade'] & (df_nbbo['side_num'] != 0)].copy()
    df_trades_enriched['side'] = np.where(df_trades_enriched['side_num'] > 0, 'BUY', 'SELL')
    return df_nbbo, df_trades_enriched
