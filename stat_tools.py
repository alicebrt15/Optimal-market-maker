"""
Les stratégies de cotation.

Chaque stratégie répond à la même question : à quelle distance delta du mid placer
mon ask (delta_ask) et mon bid (delta_bid), selon mon inventaire et le temps restant ?

  * NaiveStrategy       : on se place toujours au meilleur bid / ask du marché
  * OptimalStrategy     : Avellaneda-Stoikov (2008)
  * CarteaJaimungalStrategy : Cartea-Jaimungal (CJP 2015, §10.2), solution exacte

Pour que la simulation soit rapide, chaque stratégie pré-calcule une table
delta[seconde, inventaire] avec .tables(T) ; get_quotes() reste disponible pour
calculer un couple bid/ask à la main.
Inventaire : n lots de L actions, n dans [-N, N]. NaN = on ne cote pas ce côté.
"""
import numpy as np
from scipy.linalg import expm


class NaiveStrategy:
    """Benchmark : rejoint le meilleur bid/ask, sans tenir compte de l'inventaire
    (sauf la limite d'inventaire)."""
    join = True
    nom = "naive_join"

    def calibrer(self, params, sigma):
        pass

    def tables(self, T, N=10, L=100):
        nT = int(np.ceil(T)) + 2
        dA = np.zeros((nT, 2 * N + 1))
        dB = np.zeros((nT, 2 * N + 1))
        dA[:, 0] = np.nan    # inventaire minimum : plus de vente
        dB[:, -1] = np.nan   # inventaire maximum : plus d'achat
        return dA, dB


class OptimalStrategy:
    """
    Avellaneda-Stoikov (2008) :
        prix de réservation  r = s - q * gamma * sigma^2 * (T - t)
        spread               gamma * sigma^2 * (T - t) + 2/gamma * ln(1 + gamma/kappa)
    Unités : sigma en $/sqrt(s), temps restant T - t en secondes, inventaire q en actions,
    gamma en 1/$ ; ainsi le terme d'inventaire a un ordre de grandeur cohérent.
    """
    join = False

    def __init__(self, gamma=1e-4, kappa=100.0):
        self.gamma = gamma   # Aversion au risque (1/$)
        self.kappa = kappa   # Décroissance de l'intensité d'exécution (1/$)
        self.sigma = 0.01    # Volatilité du mid ($/sqrt(s))
        self.nom = f"AS_g{gamma:g}"

    def calibrer(self, params, sigma):
        self.kappa = params['kappa']
        self.sigma = sigma

    def get_quotes(self, mid_price, current_inventory, time_left):
        """Bid et ask optimaux. current_inventory en actions, time_left en secondes."""
        g, s2 = self.gamma, self.sigma ** 2
        reservation_price = mid_price - current_inventory * g * s2 * time_left
        spread = g * s2 * time_left + (2 / g) * np.log(1 + g / self.kappa)
        return reservation_price - spread / 2, reservation_price + spread / 2

    def tables(self, T, N=10, L=100):
        nT = int(np.ceil(T)) + 2
        tau = np.maximum(T - np.arange(nT), 0.0)[:, None]
        q = (np.arange(-N, N + 1) * L)[None, :]
        g, s2 = self.gamma, self.sigma ** 2
        demi = 0.5 * (g * s2 * tau + (2 / g) * np.log(1 + g / self.kappa))
        skew = q * g * s2 * tau
        dA, dB = demi - skew, demi + skew
        dA[:, 0] = np.nan
        dB[:, -1] = np.nan
        return dA, dB


class CarteaJaimungalStrategy:
    """
    Cartea-Jaimungal (Cartea, Jaimungal & Penalva 2015, §10.2).
    Le market maker maximise
        E[ X_T + q_T (S_T - alpha q_T) - phi * int q_t^2 dt ]
      alpha : pénalité terminale (finir la journée avec du stock coûte)
      phi   : pénalité courante (porter du stock pendant la journée est risqué),
              écrite phi = gamma * sigma^2 / 2 pour s'adapter à la vol du jour.
    Solution exacte : h(t,q) = (L/kappa) ln omega, avec  d omega / d tau = M omega,
        M[n,n]   = -kappa * phi * L * n^2
        M[n,n-1] = lambda_ask * e^-1      (exécution à l'ask : n -> n-1)
        M[n,n+1] = lambda_bid * e^-1      (exécution au bid  : n -> n+1)
        omega(T, n) = exp(-kappa * alpha * L * n^2)
    Profondeurs optimales :
        delta_ask(t,n) = 1/kappa + (1/kappa) ln( omega(t,n) / omega(t,n-1) )
        delta_bid(t,n) = 1/kappa + (1/kappa) ln( omega(t,n) / omega(t,n+1) )
    """
    join = False

    def __init__(self, gamma=1.0, alpha=1e-4):
        self.gamma = gamma
        self.alpha = alpha
        self.kappa, self.lam_ask, self.lam_bid, self.sigma = 100.0, 1.0, 1.0, 0.01
        self.nom = f"CJ_g{gamma:g}"
        self._cache = None

    def calibrer(self, params, sigma):
        self.kappa = params['kappa']
        self.lam_ask, self.lam_bid = params['A_ask'], params['A_bid']
        self.sigma = sigma
        self._cache = None

    def tables(self, T, N=10, L=100, dt=1.0):
        kappa, phi = self.kappa, self.gamma * self.sigma ** 2 / 2
        n = np.arange(-N, N + 1).astype(float)
        K = len(n)
        M = np.diag(-kappa * phi * L * n ** 2)
        for i in range(K):
            if i > 0:
                M[i, i - 1] = self.lam_ask * np.exp(-1)
            if i < K - 1:
                M[i, i + 1] = self.lam_bid * np.exp(-1)
        pas = expm(M * dt)

        # On part de la condition terminale (tau = 0, t = T) et on remonte le temps
        # seconde par seconde. omega est renormalisé à chaque pas (on garde son log).
        nT = int(np.ceil(T)) + 2
        tau_ligne = np.maximum(T - np.arange(nT), 0.0)
        logw = np.empty((nT, K))
        w = np.exp(-kappa * self.alpha * L * n ** 2)
        log_echelle, tau = 0.0, 0.0
        for r in np.argsort(tau_ligne):
            while tau + dt <= tau_ligne[r] + 1e-9:
                w = pas @ w
                m = w.max()
                w, log_echelle, tau = w / m, log_echelle + np.log(m), tau + dt
            logw[r] = np.log(np.maximum(w, 1e-300)) + log_echelle

        dA = np.full((nT, K), np.nan)
        dB = np.full((nT, K), np.nan)
        dA[:, 1:] = (1 + logw[:, 1:] - logw[:, :-1]) / kappa
        dB[:, :-1] = (1 + logw[:, :-1] - logw[:, 1:]) / kappa
        self._cache = (T, N, L, dA, dB)
        return dA, dB

    def get_quotes(self, mid_price, current_inventory, t, T, N=10, L=100):
        """Bid et ask optimaux à l'instant t (s) pour un inventaire en actions."""
        if self._cache is None or self._cache[:3] != (T, N, L):
            self.tables(T, N, L)
        dA, dB = self._cache[3], self._cache[4]
        r, k = min(int(t), dA.shape[0] - 1), int(round(current_inventory / L)) + N
        return mid_price - dB[r, k], mid_price + dA[r, k]
