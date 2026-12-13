"""Faz 2: yeni özelliklerin ve çapalı modelin gelecekten bilgi almadığını kanıtlayan testler."""
import numpy as np
import pandas as pd

from src import features as F
from src import stack
from tests.test_leakage import synthetic_matches

SEED = 11
OUTCOME_COLS = ["sot_diff", "shots_diff", "susp_diff", "miss_min_diff", "miss_val_diff"]
M2_ONLY = F.M2_FEATURES


def synthetic_world(seed=SEED):
    rng = np.random.default_rng(seed)
    m = synthetic_matches(n_weeks=40)
    m["game_id"] = m["match_id"] + 1000
    teams = sorted(set(m.home) | set(m.away))
    roster = {t: [i * 100 + k for k in range(22)] for i, t in enumerate(teams)}
    tg = pd.concat([
        pd.DataFrame({"game_id": m.game_id, "date": m.date, "competition_id": "TR1", "team": m.home}),
        pd.DataFrame({"game_id": m.game_id, "date": m.date, "competition_id": "TR1", "team": m.away}),
    ])
    # birkaç Avrupa maçı (hafta ortası)
    euro = m.sample(30, random_state=seed)
    tg = pd.concat([tg, pd.DataFrame({"game_id": 900000 + np.arange(30), "date": euro.date + pd.Timedelta(days=3),
                                      "competition_id": "EL", "team": euro.home.to_numpy()})], ignore_index=True)
    ap, gl, cards = [], [], []
    for r in tg.itertuples():
        players = rng.choice(roster[r.team], 14, replace=False)
        for p in players:
            ap.append((r.game_id, r.date, r.team, p, int(rng.integers(1, 91))))
        if r.competition_id == "TR1":
            for p in rng.choice(roster[r.team], 18, replace=False):
                gl.append((r.game_id, r.team, p, "starting_lineup"))
            if rng.random() < 0.3:
                cards.append((r.game_id, r.date, r.team, int(rng.choice(players))))
    vals = []
    for t, ps in roster.items():
        for p in ps:
            for d in pd.date_range("2019-06-01", "2021-01-01", freq="90D"):
                vals.append((p, d, float(rng.integers(1, 50)) * 1e5))
    tm = {
        "team_games": tg,
        "appearances": pd.DataFrame(ap, columns=["game_id", "date", "team", "player_id", "minutes_played"]),
        "lineups": pd.DataFrame(gl, columns=["game_id", "team", "player_id", "type"]),
        "cards": pd.DataFrame(cards, columns=["game_id", "date", "team", "player_id"]),
        "valuations": pd.DataFrame(vals, columns=["player_id", "date", "value"]),
    }
    shots = pd.DataFrame({"match_id": m.match_id, "hs": rng.integers(3, 25, len(m)),
                          "as_": rng.integers(3, 25, len(m)), "hst": rng.integers(0, 10, len(m)),
                          "ast": rng.integers(0, 10, len(m))})
    return m, tm, shots


def _perturb_after(m, tm, shots, cutoff, seed=SEED + 1):
    """cutoff ve sonrasındaki tüm SONUÇ verilerini (dakika, kadro, kart, değer, şut) değiştirir.
    Fikstür tarihleri değişmez: onlar maç öncesinden ilan edilen bilgidir."""
    rng = np.random.default_rng(seed)
    tm2 = {k: v.copy() for k, v in tm.items()}
    a = tm2["appearances"]
    fut = a.date >= cutoff
    a.loc[fut, "minutes_played"] = rng.integers(1, 91, fut.sum())
    a.loc[fut, "player_id"] = rng.integers(0, 3000, fut.sum())
    fut_games = set(m.loc[m.date >= cutoff, "game_id"])
    lu = tm2["lineups"]
    lf = lu.game_id.isin(fut_games)
    lu.loc[lf, "player_id"] = rng.integers(0, 3000, lf.sum())
    c = tm2["cards"]
    tm2["cards"] = pd.concat([c[c.date < cutoff], c[c.date >= cutoff].sample(frac=0.5, random_state=1)])
    v = tm2["valuations"]
    vf = v.date >= cutoff
    v.loc[vf, "value"] = rng.integers(1, 500, vf.sum()) * 1e6
    s2 = shots.copy()
    sf = s2.match_id.isin(m.loc[m.date >= cutoff, "match_id"])
    for col in ["hs", "as_", "hst", "ast"]:
        s2.loc[sf, col] = rng.integers(0, 40, sf.sum())
    return tm2, s2


def test_features_use_only_past_outcomes():
    m, tm, shots = synthetic_world()
    cutoff = m.date.iloc[len(m) * 2 // 3]
    f1 = F.build_features(m, tm, shots).set_index("match_id")
    tm2, shots2 = _perturb_after(m, tm, shots, cutoff)
    f2 = F.build_features(m, tm2, shots2).set_index("match_id")
    past = m.loc[m.date < cutoff, "match_id"]
    pd.testing.assert_frame_equal(f1.loc[past], f2.loc[past])
    fut = m.loc[m.date > cutoff, "match_id"]
    assert not np.allclose(f1.loc[fut, "sot_diff"], f2.loc[fut, "sot_diff"])  # test boş değil


def test_m2_features_ignore_own_lineup_and_own_shots():
    """M2 özellikleri maçın kendi kadrosunu ve kendi şut istatistiğini kullanmamalı."""
    m, tm, shots = synthetic_world()
    target = m.iloc[len(m) // 2]
    f1 = F.build_features(m, tm, shots).set_index("match_id")
    tm2 = {k: v.copy() for k, v in tm.items()}
    lu = tm2["lineups"]
    lu.loc[lu.game_id == target.game_id, "player_id"] = 99999
    s2 = shots.copy()
    s2.loc[s2.match_id == target.match_id, ["hs", "as_", "hst", "ast"]] = 99
    f2 = F.build_features(m, tm2, s2).set_index("match_id")
    np.testing.assert_array_equal(f1.loc[target.match_id, M2_ONLY].to_numpy(float),
                                  f2.loc[target.match_id, M2_ONLY].to_numpy(float))
    # kadro özelliği (yalnızca M1) gerçekten maçın kendi kadrosuna bakıyor
    assert f1.loc[target.match_id, "miss_min_diff"] != f2.loc[target.match_id, "miss_min_diff"]


def test_own_match_minutes_and_cards_change_nothing():
    """Maçın kendi oynanan dakikaları, kendi kartları ve aynı gün dahil sonrasındaki değerlemeler
    hiçbir özelliği (M1 dahil) değiştirmemeli: bunlar maç bittikten sonra bilinir."""
    m, tm, shots = synthetic_world()
    target = m.iloc[len(m) // 2]
    f1 = F.build_features(m, tm, shots).set_index("match_id")
    tm2 = {k: v.copy() for k, v in tm.items()}
    a = tm2["appearances"]
    own = a.game_id == target.game_id
    a.loc[own, "minutes_played"] = 90
    a.loc[own, "player_id"] = 77777
    tm2["cards"] = pd.concat([tm2["cards"], pd.DataFrame(
        {"game_id": [target.game_id] * 3, "date": [target.date] * 3, "team": [target.home] * 3,
         "player_id": tm["lineups"].loc[tm["lineups"].game_id == target.game_id, "player_id"].head(3)})])
    v = tm2["valuations"]
    tm2["valuations"] = pd.concat([v, pd.DataFrame({"player_id": v.player_id.unique(), "date": target.date,
                                                    "value": 1e9})])
    f2 = F.build_features(m, tm2, shots).set_index("match_id")
    pd.testing.assert_series_equal(f1.loc[target.match_id], f2.loc[target.match_id])


def test_lineup_features_not_in_m2():
    assert not set(F.GROUPS["b_lineup"]) & set(F.M2_FEATURES)
    assert "mov_h" not in F.M1_FEATURES + F.M2_FEATURES


def test_stack_walk_forward_uses_only_past_weeks():
    rng = np.random.default_rng(SEED)
    n = 900
    weeks = pd.date_range("2020-01-06", periods=60, freq="7D")
    df = pd.DataFrame({"week_start": np.sort(rng.choice(weeks, n)), "y": rng.integers(0, 3, n),
                       "x1": rng.normal(size=n), "x2": rng.normal(size=n)})
    p = rng.dirichlet([4, 3, 3], n)
    df[["a_h", "a_d", "a_a"]] = p
    p1 = stack.walk_forward(df, ["a_h", "a_d", "a_a"], ["x1", "x2"])
    cutoff = weeks[40]
    df2 = df.copy()
    fut = df2.week_start >= cutoff
    df2.loc[fut, "y"] = (df2.loc[fut, "y"] + 1) % 3
    df2.loc[fut, ["x1", "x2"]] = rng.normal(size=(fut.sum(), 2)) * 5
    p2 = stack.walk_forward(df2, ["a_h", "a_d", "a_a"], ["x1", "x2"])
    before = (df.week_start < cutoff).to_numpy()
    np.testing.assert_array_equal(p1[before], p2[before])
    # cutoff haftasının kendi özellikleri değişti ama model ağırlıkları değişmemeli:
    # aynı özelliklerle tahmin edilseydi aynı sonuç çıkmalıydı → yalnızca y değişirse cutoff haftası aynı kalır
    df3 = df.copy()
    df3.loc[fut, "y"] = (df3.loc[fut, "y"] + 1) % 3
    p3 = stack.walk_forward(df3, ["a_h", "a_d", "a_a"], ["x1", "x2"])
    at = (df.week_start == cutoff).to_numpy()
    np.testing.assert_array_equal(p1[at], p3[at])


def test_anchored_logit_falls_back_to_anchor_without_history():
    rng = np.random.default_rng(SEED)
    df = pd.DataFrame({"week_start": pd.Timestamp("2020-01-06"), "y": rng.integers(0, 3, 50)})
    df[["a_h", "a_d", "a_a"]] = rng.dirichlet([4, 3, 3], 50)
    out = stack.walk_forward(df, ["a_h", "a_d", "a_a"], [])
    np.testing.assert_array_equal(out, df[["a_h", "a_d", "a_a"]].to_numpy())
