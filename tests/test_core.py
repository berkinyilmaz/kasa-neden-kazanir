import numpy as np
from scipy.optimize import approx_fprime

from src import evaluate, market
from src.model import DixonColes, objective
from tests.test_leakage import synthetic_matches


def test_market_probs_sum_to_one_and_margin():
    probs, margin = market.implied_probs(np.array([[2.0, 3.5, 4.0], [1.5, 4.0, 7.0]]))
    np.testing.assert_allclose(probs.sum(axis=1), 1)
    np.testing.assert_allclose(margin, [1 / 2 + 1 / 3.5 + 1 / 4 - 1, 1 / 1.5 + 1 / 4 + 1 / 7 - 1])


def test_model_probs_valid_and_gradient_correct():
    df = synthetic_matches(n_weeks=30)
    m = DixonColes().fit(df, df["date"].max() + np.timedelta64(1, "D"))
    p = m.predict(df.head(20))
    np.testing.assert_allclose(p.sum(axis=1), 1, atol=1e-9)
    assert (p > 0).all()
    th = np.random.default_rng(0).normal(0, 0.2, len(m.params))
    th[-1] = -0.05
    g = objective(th, m._data)[1]
    gn = approx_fprime(th, lambda t: objective(t, m._data)[0], 1e-6)
    np.testing.assert_allclose(g, gn, rtol=1e-3, atol=1e-3)


def test_bootstrap_is_seeded():
    profit = np.random.default_rng(1).normal(0, 1, 200)
    assert evaluate.bootstrap_roi(profit) == evaluate.bootstrap_roi(profit)


def test_bets_profit():
    import pandas as pd
    df = pd.DataFrame({"match_id": [0], "date": [pd.Timestamp("2024-01-01")], "season": ["x"],
                       "p_h": [0.6], "p_d": [0.2], "p_a": [0.2],
                       "close_h": [2.0], "close_d": [3.0], "close_a": [4.0], "y": [0]})
    b = evaluate.bets(df, 0.05)
    assert list(b["pick"]) == ["H"] and b["profit"].iloc[0] == 1.0
