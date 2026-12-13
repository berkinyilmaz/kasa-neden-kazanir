"""Log loss, Brier, kalibrasyon, sanal bahis simülasyonu ve bootstrap."""
import numpy as np
import pandas as pd

SEED = 42
N_BOOT = 1000
THRESHOLDS = [0.02, 0.05, 0.10]
SETS = {"model": ["p_h", "p_d", "p_a"], "piyasa": ["mkt_h", "mkt_d", "mkt_a"],
        "karışım": ["bl_h", "bl_d", "bl_a"]}


def log_loss(p: np.ndarray, y: np.ndarray) -> float:
    return float(-np.log(np.clip(p[np.arange(len(y)), y], 1e-15, 1)).mean())


def brier(p: np.ndarray, y: np.ndarray) -> float:
    onehot = np.eye(3)[y]
    return float(((p - onehot) ** 2).sum(axis=1).mean())


def scores(df: pd.DataFrame) -> dict:
    y = df["y"].to_numpy()
    out = {"n": len(df)}
    for name, cols in SETS.items():
        p = df[cols].to_numpy()
        out[f"{name}_logloss"] = log_loss(p, y)
        out[f"{name}_brier"] = brier(p, y)
    return out


def calibration(df: pd.DataFrame, cols, n_bins: int = 10) -> pd.DataFrame:
    """Üç sonucun ihtimallerini birlikte 10 eşit genişlikte kovaya ayırır."""
    p = df[cols].to_numpy().ravel()
    hit = np.eye(3)[df["y"].to_numpy()].ravel()
    bins = np.minimum((p * n_bins).astype(int), n_bins - 1)
    rows = []
    for b in range(n_bins):
        m = bins == b
        rows.append({"bin": b, "lo": b / n_bins, "hi": (b + 1) / n_bins, "n": int(m.sum()),
                     "predicted": float(p[m].mean()) if m.any() else np.nan,
                     "observed": float(hit[m].mean()) if m.any() else np.nan})
    return pd.DataFrame(rows)


def bets(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Model ihtimali × kapanış oranı > 1 + eşik olan her sonuca 1 birim."""
    pm = df[["p_h", "p_d", "p_a"]].to_numpy()
    odds = df[["close_h", "close_d", "close_a"]].to_numpy()
    y = df["y"].to_numpy()
    rows = []
    for k, lab in enumerate("HDA"):
        sel = pm[:, k] * odds[:, k] > 1 + threshold
        won = y[sel] == k
        rows.append(pd.DataFrame({
            "match_id": df["match_id"].to_numpy()[sel], "date": df["date"].to_numpy()[sel],
            "season": df["season"].to_numpy()[sel], "pick": lab, "odds": odds[sel, k],
            "won": won, "profit": np.where(won, odds[sel, k] - 1, -1.0)}))
    return pd.concat(rows, ignore_index=True).sort_values(["date", "match_id"]).reset_index(drop=True)


def bootstrap_roi(profit: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED):
    if len(profit) == 0:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(profit), size=(n_boot, len(profit)))
    rois = profit[idx].mean(axis=1)
    return float(np.percentile(rois, 2.5)), float(np.percentile(rois, 97.5))


def betting_summary(df: pd.DataFrame, thresholds=THRESHOLDS) -> pd.DataFrame:
    rows = []
    for t in thresholds:
        b = bets(df, t)
        lo, hi = bootstrap_roi(b["profit"].to_numpy())
        rows.append({"threshold": t, "bets": len(b), "hit_rate": b["won"].mean() if len(b) else np.nan,
                     "profit": b["profit"].sum(), "roi": b["profit"].mean() if len(b) else np.nan,
                     "roi_ci_lo": lo, "roi_ci_hi": hi})
    return pd.DataFrame(rows)


def evaluate(pred: pd.DataFrame, warmup_season: str) -> dict:
    """pred: walk-forward çıktısı + piyasa + karışım. Isınma sezonu ve piyasa oranı
    olmayan maçlar değerlendirme dışı."""
    ev = pred[(pred["season"] != warmup_season)
              & pred[["mkt_h", "mkt_d", "mkt_a"]].notna().all(axis=1)].copy()
    overall = scores(ev)
    by_season = []
    for s, g in ev.groupby("season"):
        row = {"season": s, **scores(g), "blend_w_mean": g["blend_w"].mean()}
        for t in THRESHOLDS:
            b = bets(g, t)
            row[f"bets_{t}"] = len(b)
            row[f"roi_{t}"] = b["profit"].mean() if len(b) else np.nan
        by_season.append(row)
    betting = betting_summary(ev)
    best = betting.loc[betting["roi"].idxmax()]
    curves = {t: bets(ev, t)[["date", "profit"]].assign(cum=lambda d: d["profit"].cumsum())
              for t in THRESHOLDS}
    return {
        "eval": ev,
        "overall": overall,
        "by_season": pd.DataFrame(by_season),
        "calibration": {"model": calibration(ev, SETS["model"]),
                        "piyasa": calibration(ev, SETS["piyasa"])},
        "betting": betting,
        "best": best,
        "curves": curves,
    }


# ---------------------------------------------------------------- Faz 2 eklemeleri
def bets_at(df: pd.DataFrame, prob_cols, odds_cols, threshold: float, close_cols=None) -> pd.DataFrame:
    """Genel sanal bahis: p × oran > 1 + eşik → 1 birim, verilen oranla sonuçlanır.
    close_cols verilirse CLV = alınan oran / kapanış oranı − 1."""
    p = df[prob_cols].to_numpy()
    odds = df[odds_cols].to_numpy()
    close = df[close_cols].to_numpy() if close_cols else odds
    y = df["y"].to_numpy()
    rows = []
    for k, lab in enumerate("HDA"):
        sel = p[:, k] * odds[:, k] > 1 + threshold
        won = y[sel] == k
        rows.append(pd.DataFrame({
            "match_id": df["match_id"].to_numpy()[sel], "date": df["date"].to_numpy()[sel],
            "season": df["season"].to_numpy()[sel], "pick": lab, "odds": odds[sel, k],
            "won": won, "profit": np.where(won, odds[sel, k] - 1, -1.0),
            "clv": odds[sel, k] / close[sel, k] - 1}))
    return pd.concat(rows, ignore_index=True).sort_values(["date", "match_id"]).reset_index(drop=True)


def bootstrap_mean(x: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED):
    if len(x) == 0:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    m = x[rng.integers(0, len(x), size=(n_boot, len(x)))].mean(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def betting_table(df, prob_cols, odds_cols, close_cols=None, thresholds=THRESHOLDS) -> pd.DataFrame:
    rows = []
    for t in thresholds:
        b = bets_at(df, prob_cols, odds_cols, t, close_cols)
        lo, hi = bootstrap_mean(b["profit"].to_numpy())
        clo, chi = bootstrap_mean(b["clv"].to_numpy()) if close_cols else (np.nan, np.nan)
        rows.append({"threshold": t, "bets": len(b), "hit_rate": b["won"].mean() if len(b) else np.nan,
                     "profit": b["profit"].sum(), "roi": b["profit"].mean() if len(b) else np.nan,
                     "roi_ci_lo": lo, "roi_ci_hi": hi,
                     "clv": b["clv"].mean() if (close_cols and len(b)) else np.nan,
                     "clv_ci_lo": clo, "clv_ci_hi": chi})
    return pd.DataFrame(rows)


def row_logloss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-15, 1))


def paired_diff_ci(la: np.ndarray, lb: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED):
    """Maç bazında log loss farkı (a − b) ortalaması ve %95 bootstrap aralığı."""
    d = la - lb
    lo, hi = bootstrap_mean(d, n_boot, seed)
    return float(d.mean()), lo, hi
