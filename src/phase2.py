"""Faz 2a: yeni özelliklerle M1 (Dixon-Coles çapalı) ve M2 (açılış piyasası çapalı) modelleri."""
import numpy as np
import pandas as pd

from . import evaluate as E
from . import features as F
from . import market, stack

P1 = ["p_h", "p_d", "p_a"]
OPEN = ["open_mkt_h", "open_mkt_d", "open_mkt_a"]
CLOSE = ["mkt_h", "mkt_d", "mkt_a"]
OPEN_ODDS = ["open_h", "open_d", "open_a"]
CLOSE_ODDS = ["close_h", "close_d", "close_a"]

MODELS = {  # ad: (çapa, özellikler)
    "M1": (P1, F.M1_FEATURES),
    "M2": (OPEN, F.M2_FEATURES),
}


def build_frame(matches: pd.DataFrame, pred: pd.DataFrame, tm=None) -> pd.DataFrame:
    """Faz 1 walk-forward tahminleri + açılış ihtimalleri + as-of özellikler."""
    tm = tm if tm is not None else F.load_tm()
    m = market.add_open_probs(matches[~matches["forfeit"]])
    m = F.attach_game_ids(m, tm["tr_games"])
    shots = F.raw_shots_table()
    shots = m[["match_id", "season", "home", "away"]].merge(
        shots.drop(columns="date"), on=["season", "home", "away"])[["match_id", "hs", "as_", "hst", "ast"]]
    feats = F.build_features(m, tm, shots)
    df = pred.merge(m[["match_id", "open_h", "open_d", "open_a", "open_source"] + OPEN], on="match_id")
    df = df.merge(feats, on="match_id", how="left")
    df = df.merge(F.movement_features(df), on="match_id")
    # açılış ve kapanış aynı kaynaktan olmalı (Pinnacle↔Pinnacle ya da ortalama↔ortalama);
    # yoksa CLV ve hareket, kaynak farkından yapay olarak oluşur
    ok = df[OPEN + CLOSE].notna().all(axis=1) & (df["open_source"] == df["close_source"])
    return df[ok].sort_values(["week_start", "match_id"]).reset_index(drop=True)


def fit_all(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for name, (anchor, feats) in MODELS.items():
        p = stack.walk_forward(df, anchor, feats)
        df[[f"{name}_h", f"{name}_d", f"{name}_a"]] = p
        for g, cols in list(F.ABLATION.items()) + [("hepsi", feats)]:
            keep = [c for c in feats if c not in cols]
            if len(keep) == len(feats):
                continue
            p = stack.walk_forward(df, anchor, keep)
            df[[f"{name}-{g}_h", f"{name}-{g}_d", f"{name}-{g}_a"]] = p
    # (d) deneyi: kapanış anında hareket bilgisi kapanış piyasasını geçiriyor mu?
    p = stack.walk_forward(df, CLOSE, ["mov_h", "mov_a"])
    df[["MOV_h", "MOV_d", "MOV_a"]] = p
    return df


def _cols(name):
    return [f"{name}_h", f"{name}_d", f"{name}_a"]


def evaluate(df: pd.DataFrame, warmup_season: str) -> dict:
    ev = df[df["season"] != warmup_season].reset_index(drop=True)
    y = ev["y"].to_numpy()
    sets = {"Faz 1 (Dixon-Coles)": P1, "M1": _cols("M1"), "M2": _cols("M2"),
            "Açılış piyasası": OPEN, "Kapanış piyasası": CLOSE}
    ll = {k: E.row_logloss(ev[c].to_numpy(), y) for k, c in sets.items()}
    comp = []
    for k, c in sets.items():
        p = ev[c].to_numpy()
        d_close = E.paired_diff_ci(ll[k], ll["Kapanış piyasası"])
        d_open = E.paired_diff_ci(ll[k], ll["Açılış piyasası"])
        comp.append({"model": k, "logloss": ll[k].mean(), "brier": E.brier(p, y),
                     "vs_close": d_close, "vs_open": d_open})
    comp = pd.DataFrame(comp)

    seasons = []
    for s, g in ev.groupby("season"):
        yy = g["y"].to_numpy()
        seasons.append({"season": s, "n": len(g),
                        **{k: E.log_loss(g[c].to_numpy(), yy) for k, c in sets.items()}})
    seasons = pd.DataFrame(seasons)

    abl = []
    for name in MODELS:
        base = E.log_loss(ev[_cols(name)].to_numpy(), y)
        for g in list(F.ABLATION) + ["hepsi"]:
            col = f"{name}-{g}"
            if f"{col}_h" not in ev:
                continue
            without = E.log_loss(ev[_cols(col)].to_numpy(), y)
            abl.append({"model": name, "group": g, "full": base, "without": without, "delta": without - base})
    abl = pd.DataFrame(abl)

    mov_ll = E.row_logloss(ev[_cols("MOV")].to_numpy(), y)
    movement = {"close": ll["Kapanış piyasası"].mean(), "with_move": mov_ll.mean(),
                "diff": E.paired_diff_ci(mov_ll, ll["Kapanış piyasası"])}

    betting = {
        "M1": E.betting_table(ev, _cols("M1"), CLOSE_ODDS),              # kapanışta oynar → CLV ≡ 0
        "M2": E.betting_table(ev, _cols("M2"), OPEN_ODDS, CLOSE_ODDS),   # açılışta oynar → CLV anlamlı
    }
    best = {k: t.loc[t["roi"].idxmax()] for k, t in betting.items()}
    # referans: faz 1 modeli aynı kuralla açılışta oynasaydı (CLV'nin mekanik olup olmadığını görmek için)
    betting["Faz 1 · açılışta (referans)"] = E.betting_table(ev, P1, OPEN_ODDS, CLOSE_ODDS)
    curves = {}
    for k, (pc, oc, cc) in {"M1": (_cols("M1"), CLOSE_ODDS, None),
                            "M2": (_cols("M2"), OPEN_ODDS, CLOSE_ODDS)}.items():
        b = E.bets_at(ev, pc, oc, best[k]["threshold"], cc)
        curves[f"{k} · eşik {best[k]['threshold']:.2f}"] = b.assign(cum=b["profit"].cumsum())
    calib = {"M1": E.calibration(ev, _cols("M1")), "M2": E.calibration(ev, _cols("M2")),
             "piyasa": E.calibration(ev, CLOSE)}
    return {"eval": ev, "n": len(ev), "comparison": comp, "seasons": seasons, "ablation": abl,
            "movement": movement, "betting": betting, "best": best, "curves": curves,
            "calibration": calib}


def verdict(r: dict) -> str:
    c = r["comparison"].set_index("model")
    m1, m2 = c.loc["M1"], c.loc["M2"]
    close, opn = c.loc["Kapanış piyasası", "logloss"], c.loc["Açılış piyasası", "logloss"]
    beat_close = [k for k in ("M1", "M2") if c.loc[k, "vs_close"][2] < 0]
    m2_open_sig = m2["vs_open"][2] < 0
    if beat_close:
        head = f"{' ve '.join(beat_close)} kapanış piyasasını istatistiksel olarak geçti"
    else:
        head = "Yeni özelliklerle de hiçbir model kapanış piyasasını geçemedi"
    return (f"{head}: log loss M1 {m1['logloss']:.4f}, M2 {m2['logloss']:.4f}, "
            f"kapanış {close:.4f}, açılış {opn:.4f}; M2 açılış piyasasını "
            f"{'anlamlı biçimde iyileştirdi' if m2_open_sig else 'anlamlı biçimde iyileştiremedi'} "
            f"(fark {m2['vs_open'][0]:+.4f}, %95 GA [{m2['vs_open'][1]:+.4f}, {m2['vs_open'][2]:+.4f}]).")
