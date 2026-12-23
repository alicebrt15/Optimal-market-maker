import numpy as np
from typing import List, Dict


class MarketMakerPnL:
    """
    Comptabilité du market maker : cash, inventaire, décomposition du PnL.

    Le PnL total valorise TOUT l'inventaire au prix courant :
        PnL = cash cumulé (tous les jours) + inventaire total * mid - financement
    Le cash dépensé pour acheter le stock de la veille est dans historical_cash, donc la
    valeur de ce stock (inv_veille * mid) doit être comptée en entier.
    """

    def __init__(self, inv_veille: float = 0.0, prix_cloture_veille: float = 0.0):
        self.inv_veille = inv_veille
        self.prix_cloture_veille = prix_cloture_veille

        self.cash = 0.0                 # cash du jour
        self.inventory_intraday = 0.0   # variation d'inventaire du jour
        self.historical_cash = 0.0      # cash des jours précédents (net de financement)
        self.funding_total = 0.0

        self.spread_pnl = 0.0           # somme des (prix - mid) * qté signée : gain instantané
        self.liquidation_cost = 0.0
        self.trades: List[Dict] = []

    def update_on_trade(self, side: str, quantity: float, price: float, mid: float, t: float = np.nan):
        side = side.upper()
        if side == 'BUY':
            self.cash -= quantity * price
            self.inventory_intraday += quantity
            edge = mid - price
        elif side == 'SELL':
            self.cash += quantity * price
            self.inventory_intraday -= quantity
            edge = price - mid
        else:
            raise ValueError("Side doit être 'BUY' ou 'SELL'.")
        self.spread_pnl += edge * quantity
        self.trades.append({'t': t, 'side': side, 'qty': quantity, 'price': price,
                            'mid': mid, 'edge': quantity * edge})

    def liquidate(self, bid: float, ask: float):
        """Ferme l'inventaire au close en traversant le spread (ordre au marché)."""
        q = self.inv_veille + self.inventory_intraday
        if q == 0:
            return
        mid = 0.5 * (bid + ask)
        px = bid if q > 0 else ask
        self.cash += q * px
        self.inventory_intraday -= q
        self.liquidation_cost += abs(q) * abs(px - mid)

    def reset_for_new_day(self, current_mid: float, sofr_rate: float = 0.053,
                          nb_jours: int = 1, borrow_fee: float = 0.0025) -> float:
        """
        Bascule l'inventaire en 'veille' et applique le coût de financement jusqu'au
        prochain jour de bourse (convention ACT/360, nb_jours calendaires : 3 le vendredi).
          * position longue  : on emprunte le cash -> on paie SOFR sur la valeur du stock ;
          * position courte  : le produit de la vente rapporte SOFR, mais on paie des
            frais d'emprunt des titres (borrow_fee, ~0.25 %/an pour AAPL / NVDA).
        sofr_rate et borrow_fee en décimal (0.043 = 4.3 %). Renvoie le coût (> 0 = coût).
        """
        total_inv = self.inv_veille + self.inventory_intraday
        valeur = total_inv * current_mid
        funding_cost = valeur * sofr_rate * nb_jours / 360
        if total_inv < 0:
            funding_cost += abs(valeur) * borrow_fee * nb_jours / 360
        self.funding_total += funding_cost
        self.historical_cash += self.cash - funding_cost
        self.inv_veille = total_inv
        self.prix_cloture_veille = current_mid
        self.cash = 0.0
        self.inventory_intraday = 0.0
        self.spread_pnl = 0.0
        self.liquidation_cost = 0.0
        self.trades = []
        return funding_cost

    def get_pnl_report(self, current_mid: float) -> Dict:
        total_inv = self.inv_veille + self.inventory_intraday
        # PnL du jour = cash du jour + valeur de fin - valeur de début de l'inventaire
        pnl_jour = self.cash + total_inv * current_mid - self.inv_veille * self.prix_cloture_veille
        pnl_total = self.historical_cash + self.cash + total_inv * current_mid
        return {
            'pnl_jour': round(pnl_jour, 2),
            'spread_pnl': round(self.spread_pnl, 2),                       # gain instantané vs mid
            'inventory_pnl': round(pnl_jour - self.spread_pnl + self.liquidation_cost, 2),  # sélection adverse + risque
            'liquidation_cost': round(self.liquidation_cost, 2),
            'funding_total': round(self.funding_total, 2),
            'pnl_total': round(pnl_total, 2),
            'total_inventory': total_inv,
        }
