"""Zaman ağırlıklı Dixon-Coles (1997) modeli.

log λ (ev sahibinin gol beklentisi)  = γ + α_ev  − β_dep
log μ (deplasmanın gol beklentisi)   =     α_dep − β_ev
α: hücum gücü, β: savunma gücü (büyük = iyi savunma), γ: iç saha avantajı,
ρ: düşük skorlar (0-0, 1-0, 0-1, 1-1) için bağımlılık düzeltmesi.
Maç ağırlığı: w = exp(−ξ · gün), ξ = ln2 / yarı_ömür.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson

DEFAULT_HALF_LIFE_DAYS = 180.0
RIDGE = 1e-3          # takım parametreleri için küçük L2 (az maçlı takımlar patlamasın)
MAX_GOALS = 10


class _Data:
    def __init__(self, h, a, x, y, w, n):
        self.h, self.a, self.x, self.y, self.w, self.n = h, a, x, y, w, n
        self.m00, self.m01 = (x == 0) & (y == 0), (x == 0) & (y == 1)
        self.m10, self.m11 = (x == 1) & (y == 0), (x == 1) & (y == 1)


def objective(theta, d):
    """Ağırlıklı negatif log-olabilirlik + ridge + Σα=0 cezası. Dönüş: (değer, gradyan)."""
    h, a, x, y, w, n = d.h, d.a, d.x, d.y, d.w, d.n
    m00, m01, m10, m11 = d.m00, d.m01, d.m10, d.m11
    alpha, beta = theta[:n], theta[n:2 * n]
    gamma, rho = theta[2 * n], theta[2 * n + 1]
    ll_ = gamma + alpha[h] - beta[a]
    lm_ = alpha[a] - beta[h]
    lam, mu = np.exp(ll_), np.exp(lm_)
    tau = np.ones_like(lam)
    tau[m00] = 1 - lam[m00] * mu[m00] * rho
    tau[m01] = 1 + lam[m01] * rho
    tau[m10] = 1 + mu[m10] * rho
    tau[m11] = 1 - rho
    if (tau <= 0).any():
        return 1e12, np.zeros_like(theta)
    ll = np.log(tau) + x * ll_ - lam + y * lm_ - mu
    # log λ, log μ ve ρ'ya göre türevler
    g_l = x - lam
    g_m = y - mu
    g_r = np.zeros_like(lam)
    t = tau[m00]
    g_l[m00] += -lam[m00] * mu[m00] * rho / t
    g_m[m00] += -lam[m00] * mu[m00] * rho / t
    g_r[m00] = -lam[m00] * mu[m00] / t
    g_l[m01] += lam[m01] * rho / tau[m01]
    g_r[m01] = lam[m01] / tau[m01]
    g_m[m10] += mu[m10] * rho / tau[m10]
    g_r[m10] = mu[m10] / tau[m10]
    g_r[m11] = -1 / (1 - rho)
    wl, wm = w * g_l, w * g_m
    g_alpha = np.bincount(h, wl, n) + np.bincount(a, wm, n)
    g_beta = -np.bincount(a, wl, n) - np.bincount(h, wm, n)
    s = alpha.sum()
    f = -(w * ll).sum() + RIDGE * (alpha @ alpha + beta @ beta) + s * s
    grad = np.concatenate([
        -g_alpha + 2 * RIDGE * alpha + 2 * s,
        -g_beta + 2 * RIDGE * beta,
        [-wl.sum(), -(w * g_r).sum()],
    ])
    return f, grad


class DixonColes:
    def __init__(self, half_life_days: float = DEFAULT_HALF_LIFE_DAYS):
        self.half_life_days = half_life_days
        self.teams = []
        self.params = None

    def fit(self, train: pd.DataFrame, ref_date) -> "DixonColes":
        ref_date = pd.Timestamp(ref_date)
        if (train["date"] >= ref_date).any():
            raise ValueError("Eğitim verisinde referans tarihten sonraki maç var (sızıntı)")
        self.teams = sorted(set(train["home"]) | set(train["away"]))
        idx = {t: i for i, t in enumerate(self.teams)}
        n = len(self.teams)
        days = (ref_date - train["date"]).dt.days.to_numpy(float)
        data = _Data(
            train["home"].map(idx).to_numpy(), train["away"].map(idx).to_numpy(),
            train["home_goals"].to_numpy(float), train["away_goals"].to_numpy(float),
            np.exp(-np.log(2) / self.half_life_days * days), n)
        self._data = data
        theta0 = np.zeros(2 * n + 2)
        theta0[2 * n] = 0.25
        bounds = [(None, None)] * (2 * n) + [(-1, 1), (-0.3, 0.3)]
        res = minimize(objective, theta0, args=(data,), jac=True, method="L-BFGS-B",
                       bounds=bounds, options={"maxiter": 2000})
        self.params = res.x
        self.converged = res.success
        return self

    @property
    def home_adv(self):
        return self.params[2 * len(self.teams)]

    @property
    def rho(self):
        return self.params[2 * len(self.teams) + 1]

    def _strength(self, team):
        n = len(self.teams)
        if team in self.teams:
            i = self.teams.index(team)
            return self.params[i], self.params[n + i]
        return 0.0, 0.0  # hiç görülmemiş takım (lige yeni çıkan) → lig ortalaması

    def score_matrix(self, home, away):
        ah, bh = self._strength(home)
        aa, ba = self._strength(away)
        lam = np.exp(self.home_adv + ah - ba)
        mu = np.exp(aa - bh)
        g = np.arange(MAX_GOALS + 1)
        m = np.outer(poisson.pmf(g, lam), poisson.pmf(g, mu))
        r = self.rho
        m[0, 0] *= 1 - lam * mu * r
        m[0, 1] *= 1 + lam * r
        m[1, 0] *= 1 + mu * r
        m[1, 1] *= 1 - r
        return m / m.sum()

    def predict_1x2(self, home, away):
        """Skor matrisinden [P(ev), P(beraberlik), P(deplasman)]."""
        m = self.score_matrix(home, away)
        return np.array([np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum()])

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return np.array([self.predict_1x2(h, a) for h, a in zip(df["home"], df["away"])])
