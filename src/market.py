"""Kapanış oranlarından marjı çıkarılmış piyasa ihtimalleri."""
import numpy as np
import pandas as pd


def implied_probs(odds: np.ndarray):
    """odds: (n,3) H/D/A. Orantılı normalizasyon. Dönüş: (probs (n,3), margin (n,))."""
    raw = 1.0 / np.asarray(odds, float)
    total = raw.sum(axis=1)
    return raw / total[:, None], total - 1.0


def add_market_probs(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    probs, margin = implied_probs(df[["close_h", "close_d", "close_a"]].to_numpy())
    df["mkt_h"], df["mkt_d"], df["mkt_a"] = probs[:, 0], probs[:, 1], probs[:, 2]
    df["margin"] = margin
    return df


def add_open_probs(df: pd.DataFrame) -> pd.DataFrame:
    """Açılış (football-data'nın kapanış öncesi ara görüntüsü) oranlarından marjsız ihtimal."""
    df = df.copy()
    probs, margin = implied_probs(df[["open_h", "open_d", "open_a"]].to_numpy())
    df["open_mkt_h"], df["open_mkt_d"], df["open_mkt_a"] = probs[:, 0], probs[:, 1], probs[:, 2]
    df["open_margin"] = margin
    return df
