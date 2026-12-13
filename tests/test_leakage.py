"""Gelecekten bilgi sızmadığını kanıtlayan testler."""
import numpy as np
import pandas as pd
import pytest

from src import backtest
from src.model import DixonColes

SEED = 7


def synthetic_matches(n_weeks=60, n_teams=10, seed=SEED):
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(n_teams)]
    strength = rng.normal(0, 0.3, n_teams)
    rows, start = [], pd.Timestamp("2020-01-04")  # Cumartesi
    for w in range(n_weeks):
        order = rng.permutation(n_teams)
        for k in range(0, n_teams, 2):
            h, a = order[k], order[k + 1]
            hg = rng.poisson(np.exp(0.2 + strength[h] - strength[a] * 0.5))
            ag = rng.poisson(np.exp(strength[a] - strength[h] * 0.5))
            d = start + pd.Timedelta(days=7 * w + int(rng.integers(0, 3)))
            rows.append((d, teams[h], teams[a], hg, ag))
    df = pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals"])
    df["result"] = np.where(df.home_goals > df.away_goals, "H",
                            np.where(df.home_goals < df.away_goals, "A", "D"))
    df["season"] = np.where(df.date < "2020-08-01", "s1", "s2")
    df["forfeit"] = False
    odds = 1 / rng.dirichlet([4, 3, 3], len(df)) * 0.95
    df[["close_h", "close_d", "close_a"]] = odds
    df["mkt_h"], df["mkt_d"], df["mkt_a"] = 1 / odds.T / (1 / odds).sum(axis=1)
    df["margin"] = 0.05
    df["close_source"] = "synthetic"
    df = df.sort_values("date").reset_index(drop=True)
    df.insert(0, "match_id", np.arange(len(df)))
    return df


class RecordingModel(DixonColes):
    calls = []

    def fit(self, train, ref_date):
        RecordingModel.calls.append((pd.Timestamp(ref_date), train["date"].max(), set(train["match_id"])))
        return super().fit(train, ref_date)


def test_each_fit_sees_only_past_matches():
    df = synthetic_matches()
    RecordingModel.calls = []
    pred = backtest.walk_forward(df, model_factory=RecordingModel, min_train=50)
    assert len(RecordingModel.calls) > 30
    dates = df.set_index("match_id")["date"]
    for ref, train_max, ids in RecordingModel.calls:
        assert train_max < ref
        assert (dates.loc[list(ids)] < ref).all()
    # her tahmin edilen maç, kendi fit tarihinden sonra (veya aynı hafta içinde) oynanmış
    merged = pred.merge(df[["match_id", "date"]], on="match_id")
    assert (merged["train_max_date"] < merged["date"]).all()
    assert (merged["week_start"] <= merged["date"]).all()
    # tahmin edilen hiçbir maç kendi eğitim setinde yok
    for ws, g in merged.groupby("week_start"):
        ids = next(c[2] for c in RecordingModel.calls if c[0] == ws)
        assert not (set(g["match_id"]) & ids)


def test_fit_refuses_future_rows():
    df = synthetic_matches(n_weeks=10)
    with pytest.raises(ValueError):
        DixonColes().fit(df, ref_date=df["date"].iloc[len(df) // 2])


def test_future_results_do_not_change_past_predictions():
    """Bir tarihten sonraki tüm skorları değiştirince o tarihe kadarki tahminler BİREBİR aynı kalmalı."""
    df = synthetic_matches()
    cutoff = backtest.week_start(df["date"]).iloc[len(df) * 2 // 3]
    df2 = df.copy()
    fut = df2["date"] >= cutoff
    rng = np.random.default_rng(SEED + 1)
    df2.loc[fut, "home_goals"] = rng.integers(0, 7, fut.sum())
    df2.loc[fut, "away_goals"] = rng.integers(0, 7, fut.sum())
    df2["result"] = np.where(df2.home_goals > df2.away_goals, "H",
                             np.where(df2.home_goals < df2.away_goals, "A", "D"))

    p1 = backtest.add_blend(backtest.attach(backtest.walk_forward(df, min_train=50), df))
    p2 = backtest.add_blend(backtest.attach(backtest.walk_forward(df2, min_train=50), df2))
    before = p1["week_start"] <= cutoff
    assert before.sum() > 100
    cols = ["p_h", "p_d", "p_a", "blend_w", "bl_h", "bl_d", "bl_a"]
    np.testing.assert_array_equal(p1.loc[before, cols].to_numpy(), p2.loc[before, cols].to_numpy())
    # sağlamlık: sonraki haftalarda gerçekten fark oluşuyor (test boş değil)
    assert not np.allclose(p1.loc[~before, "p_h"].to_numpy(), p2.loc[~before, "p_h"].to_numpy())


def test_blend_weight_uses_only_past_weeks(monkeypatch):
    df = synthetic_matches()
    monkeypatch.setattr(backtest, "MIN_BLEND_HISTORY", 50)
    pred = backtest.add_blend(backtest.attach(backtest.walk_forward(df, min_train=50), df))
    # bir haftanın kendi sonuçlarını tersine çevirmek o haftanın ağırlığını değiştirmemeli
    weeks = sorted(pred["week_start"].unique())
    target = weeks[len(weeks) // 2]
    pred2 = pred.drop(columns=["blend_w", "bl_h", "bl_d", "bl_a"]).copy()
    m = pred2["week_start"] >= target
    pred2.loc[m, "y"] = (pred2.loc[m, "y"] + 1) % 3
    pred2 = backtest.add_blend(pred2)
    w1 = pred.loc[pred.week_start == target, "blend_w"].unique()
    w2 = pred2.loc[pred2.week_start == target, "blend_w"].unique()
    np.testing.assert_array_equal(w1, w2)
