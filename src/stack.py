"""Çapalı (anchored) çok sınıflı lojistik regresyon ve walk-forward.

Beraberlik referans sınıf:
    η_H = b_H + c·ℓ_H + x·β_H
    η_A = b_A + c·ℓ_A + x·β_A        η_D = 0
ℓ = çapa ihtimallerinin log(p_H/p_D), log(p_A/p_D) değeri (M1: faz 1 Dixon-Coles, M2: açılış piyasası).
Ceza: λ·(‖β‖² + (c−1)² + ‖b‖²) — az veride model çapaya geri döner.
Özellikler her fit'te yalnızca eğitim satırlarının ortalama/standart sapmasıyla ölçeklenir.
λ önceden sabitlendi (test verisiyle ayarlanmadı).
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize

LAMBDA = 10.0
MIN_TRAIN = 200


def anchor_logits(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-9, 1)
    return np.column_stack([np.log(p[:, 0] / p[:, 1]), np.log(p[:, 2] / p[:, 1])])


class AnchoredLogit:
    def __init__(self, lam: float = LAMBDA):
        self.lam = lam

    def _unpack(self, th, k):
        return th[0:2], th[2], th[3:].reshape(k, 2) if k else np.zeros((0, 2))

    def fit(self, anchor_p, X, y):
        L = anchor_logits(anchor_p)
        X = np.asarray(X, float)
        self.mu = np.nanmean(X, axis=0) if X.shape[1] else np.zeros(0)
        self.sd = np.nanstd(X, axis=0) if X.shape[1] else np.ones(0)
        self.sd[~(self.sd > 0)] = 1.0
        Z = np.nan_to_num((X - self.mu) / self.sd)
        k = Z.shape[1]
        Y = np.eye(3)[y]

        def f(th):
            b, c, B = self._unpack(th, k)
            eta = np.column_stack([b[0] + c * L[:, 0] + Z @ B[:, 0], np.zeros(len(L)),
                                   b[1] + c * L[:, 1] + Z @ B[:, 1]])
            eta -= eta.max(axis=1, keepdims=True)
            P = np.exp(eta)
            P /= P.sum(axis=1, keepdims=True)
            nll = -(Y * np.log(np.clip(P, 1e-15, 1))).sum()
            R = P - Y                                   # dNLL/dη
            gb = np.array([R[:, 0].sum(), R[:, 2].sum()])
            gc = (R[:, 0] * L[:, 0] + R[:, 2] * L[:, 1]).sum()
            gB = np.column_stack([Z.T @ R[:, 0], Z.T @ R[:, 2]])
            pen = self.lam * (b @ b + (c - 1) ** 2 + (B ** 2).sum())
            g = np.concatenate([gb + 2 * self.lam * b, [gc + 2 * self.lam * (c - 1)],
                                (gB + 2 * self.lam * B).ravel()])
            return nll + pen, g

        th0 = np.zeros(3 + 2 * k)
        th0[2] = 1.0
        res = minimize(f, th0, jac=True, method="L-BFGS-B")
        self.theta, self.k = res.x, k
        return self

    def predict(self, anchor_p, X):
        L = anchor_logits(anchor_p)
        Z = np.nan_to_num((np.asarray(X, float) - self.mu) / self.sd)
        b, c, B = self._unpack(self.theta, self.k)
        eta = np.column_stack([b[0] + c * L[:, 0] + Z @ B[:, 0], np.zeros(len(L)),
                               b[1] + c * L[:, 1] + Z @ B[:, 1]])
        eta -= eta.max(axis=1, keepdims=True)
        P = np.exp(eta)
        return P / P.sum(axis=1, keepdims=True)


def walk_forward(df: pd.DataFrame, anchor_cols, feature_cols, lam: float = LAMBDA,
                 min_train: int = MIN_TRAIN) -> np.ndarray:
    """df: week_start, y, çapa ve özellik kolonları. Her hafta yalnızca ÖNCEKİ haftaların satırlarıyla
    fit edilir. Yeterli geçmiş yoksa çapa olduğu gibi döner."""
    df = df.reset_index(drop=True)
    A = df[anchor_cols].to_numpy(float)
    X = df[feature_cols].to_numpy(float) if feature_cols else np.zeros((len(df), 0))
    y = df["y"].to_numpy()
    out = A.copy()
    for ws in sorted(df["week_start"].unique()):
        cur = (df["week_start"] == ws).to_numpy()
        past = (df["week_start"] < ws).to_numpy()
        if past.sum() < min_train:
            continue
        model = AnchoredLogit(lam).fit(A[past], X[past], y[past])
        out[cur] = model.predict(A[cur], X[cur])
    return out
