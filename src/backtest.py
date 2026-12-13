"""Walk-forward geriye dönük test. Her hafta için model yalnızca o haftanın
başlangıcından (Pazartesi 00:00) ÖNCE oynanmış maçlarla yeniden fit edilir."""
import numpy as np
import pandas as pd

from .model import DixonColes, DEFAULT_HALF_LIFE_DAYS

MIN_TRAIN_MATCHES = 150
BLEND_GRID = np.round(np.arange(0, 1.0001, 0.05), 2)
MIN_BLEND_HISTORY = 200


def week_start(dates: pd.Series) -> pd.Series:
    d = pd.to_datetime(dates).dt.normalize()
    return d - pd.to_timedelta(d.dt.day_of_week, unit="D")


def walk_forward(matches: pd.DataFrame, half_life_days: float = DEFAULT_HALF_LIFE_DAYS,
                 model_factory=DixonColes, min_train: int = MIN_TRAIN_MATCHES,
                 verbose: bool = False) -> pd.DataFrame:
    df = matches[~matches["forfeit"]].copy()
    df["week_start"] = week_start(df["date"])
    rows = []
    weeks = sorted(df["week_start"].unique())
    for k, ws in enumerate(weeks):
        ws = pd.Timestamp(ws)
        train = df[df["date"] < ws]
        test = df[df["week_start"] == ws]
        if len(train) < min_train or test.empty:
            continue
        model = model_factory(half_life_days).fit(train, ref_date=ws)
        p = model.predict(test)
        rows.append(pd.DataFrame({
            "match_id": test["match_id"].to_numpy(),
            "week_start": ws,
            "train_n": len(train),
            "train_max_date": train["date"].max(),
            "p_h": p[:, 0], "p_d": p[:, 1], "p_a": p[:, 2],
        }))
        if verbose and k % 25 == 0:
            print(f"   hafta {ws.date()} · eğitim {len(train)} maç")
    return pd.concat(rows, ignore_index=True)


def _logloss_rows(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-15, 1))


def add_blend(pred: pd.DataFrame) -> pd.DataFrame:
    """Karışım: w·model + (1−w)·piyasa. w her hafta yalnızca O HAFTADAN ÖNCEKİ
    tahminler (ve sonuçları) üzerinde log loss en küçük olacak şekilde seçilir."""
    pred = pred.sort_values(["week_start", "match_id"]).reset_index(drop=True)
    pm = pred[["p_h", "p_d", "p_a"]].to_numpy()
    pk = pred[["mkt_h", "mkt_d", "mkt_a"]].to_numpy()
    y = pred["y"].to_numpy()
    has_mkt = np.isfinite(pk).all(axis=1)
    # her w için satır bazında log loss (önceden hesapla)
    losses = np.stack([_logloss_rows(w * pm + (1 - w) * np.nan_to_num(pk), y) for w in BLEND_GRID])
    weights = np.zeros(len(pred))
    for ws in pred["week_start"].unique():
        cur = (pred["week_start"] == ws).to_numpy()
        past = (pred["week_start"] < ws).to_numpy() & has_mkt
        if past.sum() < MIN_BLEND_HISTORY:
            w = 0.0
        else:
            w = BLEND_GRID[np.argmin(losses[:, past].mean(axis=1))]
        weights[cur] = w
    pred["blend_w"] = weights
    bl = weights[:, None] * pm + (1 - weights[:, None]) * pk
    pred["bl_h"], pred["bl_d"], pred["bl_a"] = bl[:, 0], bl[:, 1], bl[:, 2]
    return pred


def attach(pred: pd.DataFrame, matches: pd.DataFrame) -> pd.DataFrame:
    cols = ["match_id", "season", "date", "home", "away", "home_goals", "away_goals", "result",
            "close_h", "close_d", "close_a", "close_source", "mkt_h", "mkt_d", "mkt_a", "margin"]
    out = pred.merge(matches[cols], on="match_id", how="left")
    out["y"] = out["result"].map({"H": 0, "D": 1, "A": 2}).astype(int)
    return out
