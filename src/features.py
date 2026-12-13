"""Faz 2 özellikleri. Her özellik maç tarihinden ÖNCE bilinen bilgiyle (as-of) hesaplanır.

Gruplar
  a  şut tabanlı güç (xG vekili; football-data HS/HST, yalnızca geçmiş maçlar)
  b  eksik oyuncu etkisi
       pre:     kart kurallarından öngörülen cezalılar (önceki lig maçından bilinir)
       lineup:  açıklanan 18'de olmayan düzenli oyuncular (maçtan ~60 dk önce bilinir → yalnızca M1)
  c  dinlenme günü ve fikstür yoğunluğu (lig + Avrupa; Türkiye Kupası yok)
  d  açılış→kapanış oran hareketi (YALNIZCA kapanış anı deneyi; tahmin özelliği değil)
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TM_DIR = ROOT / "data" / "raw" / "transfermarkt"
TM_CACHE = ROOT / "data" / "processed" / "tm"

SHOT_HALF_LIFE_DAYS = 180.0
SHOT_PRIOR_MATCHES = 3.0      # yeni takımlar için lig ortalamasına doğru büzme
REGULAR_WINDOW = 5            # "düzenli oyuncu": takımın son 5 resmi maçındaki dakika payı
EURO_COMPS = ["CL", "CLQ", "EL", "ELQ", "UCOL", "ECLQ", "USC"]
TM_FIRST_SEASON = 2018        # 2019/20'nin ilk haftaları için bir sezon geriden başla

TM_TO_FD = {
    "Altay SK": "Altay", "Basaksehir FK": "Başakşehir", "Beşiktaş Jimnastik Kulübü": "Beşiktaş",
    "Bodrum FK": "Bodrumspor", "Caykur Rizespor": "Çaykur Rizespor", "Erzurumspor FK": "Erzurumspor",
    "Fatih Karagümrük": "Karagümrük", "Fenerbahce": "Fenerbahçe", "Gaziantep FK": "Gaziantep",
    "Gençlerbirliği Spor Kulübü": "Gençlerbirliği", "Istanbulspor": "İstanbulspor",
    "Kasimpasa": "Kasımpaşa", "MKE Ankaragücü": "Ankaragücü",
}

GROUPS = {
    "a": ["sot_diff", "shots_diff"],
    "b_pre": ["susp_diff"],
    "b_lineup": ["miss_min_diff", "miss_val_diff"],
    "c": ["rest_diff", "n14_diff", "next_diff"],
}
M1_FEATURES = GROUPS["a"] + GROUPS["b_pre"] + GROUPS["b_lineup"] + GROUPS["c"]
M2_FEATURES = GROUPS["a"] + GROUPS["b_pre"] + GROUPS["c"]
ABLATION = {"a": GROUPS["a"], "b": GROUPS["b_pre"] + GROUPS["b_lineup"], "c": GROUPS["c"]}


# ---------------------------------------------------------------- yükleme
def _read(name, **kw):
    return pd.read_csv(TM_DIR / f"{name}.csv.gz", low_memory=False, **kw)


def load_tm(rebuild: bool = False) -> dict:
    """transfermarkt-datasets'ten yalnızca gereken satırlar; takım adları football-data adlarına çevrilir."""
    tables = ["team_games", "tr_games", "appearances", "lineups", "cards", "valuations"]
    if not rebuild and all((TM_CACHE / f"{t}.parquet").exists() for t in tables):
        return {t: pd.read_parquet(TM_CACHE / f"{t}.parquet") for t in tables}

    g = _read("games", parse_dates=["date"])
    league = g[(g.competition_id == "TR1") & (g.season >= TM_FIRST_SEASON)]
    names = pd.concat([league[["home_club_id", "home_club_name"]].set_axis(["club_id", "name"], axis=1),
                       league[["away_club_id", "away_club_name"]].set_axis(["club_id", "name"], axis=1)])
    names = names.drop_duplicates("club_id").set_index("club_id")["name"].replace(TM_TO_FD)
    clubs = set(names.index)
    euro = g[g.competition_id.isin(EURO_COMPS) & (g.season >= TM_FIRST_SEASON)
             & (g.home_club_id.isin(clubs) | g.away_club_id.isin(clubs))]
    games = pd.concat([league, euro])

    # takım-maç satırları (yalnızca Türk kulüplerinin tarafı)
    sides = []
    for side in ["home", "away"]:
        s = games[["game_id", "date", "season", "competition_id", f"{side}_club_id"]].rename(
            columns={f"{side}_club_id": "club_id"})
        s = s[s.club_id.isin(clubs)]
        sides.append(s.assign(side=side))
    team_games = pd.concat(sides)
    team_games["team"] = team_games["club_id"].map(names)

    tr_games = league.assign(home=league.home_club_id.map(names), away=league.away_club_id.map(names))[
        ["game_id", "date", "season", "home", "away"]]

    ap = _read("appearances", usecols=["game_id", "player_id", "player_club_id", "date", "minutes_played"],
               parse_dates=["date"])
    ap = ap[ap.game_id.isin(games.game_id) & ap.player_club_id.isin(clubs)]
    ap = ap.assign(team=ap.player_club_id.map(names))[["game_id", "date", "team", "player_id", "minutes_played"]]

    gl = _read("game_lineups", usecols=["game_id", "player_id", "club_id", "type"])
    gl = gl[gl.game_id.isin(league.game_id) & gl.club_id.isin(clubs)]
    gl = gl.assign(team=gl.club_id.map(names))[["game_id", "team", "player_id", "type"]]

    ev = _read("game_events", usecols=["game_id", "date", "type", "club_id", "player_id", "description"],
               parse_dates=["date"])
    ev = ev[(ev.type == "Cards") & ev.game_id.isin(league.game_id) & ev.club_id.isin(clubs)].copy()
    k = ev.description.str.extract(r"^(\d+)\. Yellow")[0].astype(float)
    # Süper Lig kuralı (veride de doğrulandı): 4., 8., 12. sarı, kırmızı veya ikinci sarı → 1 maç ceza
    ev["ban"] = ((k % 4 == 0) & k.notna()) | ev.description.str.startswith(("Red card", "Second yellow"))
    cards = ev[ev.ban].assign(team=ev.club_id.map(names))[["game_id", "date", "team", "player_id"]]

    pv = _read("player_valuations", usecols=["player_id", "date", "market_value_in_eur"], parse_dates=["date"])
    pv = pv[pv.player_id.isin(ap.player_id)].rename(columns={"market_value_in_eur": "value"})

    out = {"team_games": team_games[["game_id", "date", "competition_id", "team"]],
           "tr_games": tr_games, "appearances": ap, "lineups": gl, "cards": cards, "valuations": pv}
    TM_CACHE.mkdir(parents=True, exist_ok=True)
    for k, v in out.items():
        v.reset_index(drop=True).to_parquet(TM_CACHE / f"{k}.parquet", index=False)
    return out


def attach_game_ids(matches: pd.DataFrame, tr_games: pd.DataFrame) -> pd.DataFrame:
    """football-data maçlarını transfermarkt game_id'leriyle eşler: (sezon, ev, deplasman) tekildir."""
    t = tr_games.assign(season=(tr_games.season % 100).astype(int).map(lambda y: f"{y:02d}{(y + 1) % 100:02d}"))
    m = matches.merge(t[["season", "home", "away", "game_id", "date"]].rename(columns={"date": "tm_date"}),
                      on=["season", "home", "away"], how="left")
    return m


# ---------------------------------------------------------------- (a) şutlar
def shot_features(matches: pd.DataFrame, raw_shots: pd.DataFrame) -> pd.DataFrame:
    """raw_shots: match_id, hs, as_, hst, ast. Her maç için yalnızca TARİHİ DAHA ÖNCE olan maçlardan
    zaman ağırlıklı şut üretme/yeme ortalaması; az verili takımlar lig ortalamasına büzülür."""
    s = matches[["match_id", "date", "home", "away"]].merge(raw_shots, on="match_id", how="left")
    long = pd.concat([
        pd.DataFrame({"date": s.date, "team": s.home, "sf": s.hs, "sa": s.as_, "tf": s.hst, "ta": s.ast}),
        pd.DataFrame({"date": s.date, "team": s.away, "sf": s.as_, "sa": s.hs, "tf": s.ast, "ta": s.hst}),
    ]).dropna().sort_values("date")
    xi = np.log(2) / SHOT_HALF_LIFE_DAYS
    t_days = (long.date - pd.Timestamp("2000-01-01")).dt.days.to_numpy(float)
    long = long.assign(t=t_days)
    out = {}
    cols = ["sf", "sa", "tf", "ta"]
    for date in sorted(s.date.unique()):
        past = long[long.date < date]
        if past.empty:
            continue
        tnow = (pd.Timestamp(date) - pd.Timestamp("2000-01-01")).days
        w = np.exp(-xi * (tnow - past.t.to_numpy()))
        league_mean = {c: np.average(past[c], weights=w) for c in cols}
        wsum = pd.Series(w, index=past.index).groupby(past.team).sum()
        for c in cols:
            num = (past[c] * w).groupby(past.team).sum()
            est = (num + SHOT_PRIOR_MATCHES * league_mean[c]) / (wsum + SHOT_PRIOR_MATCHES)
            out[(date, c)] = (est, league_mean[c])
    rows = []
    for r in s.itertuples():
        if (r.date, "sf") not in out:
            rows.append((np.nan, np.nan))
            continue
        get = lambda c, team: out[(r.date, c)][0].get(team, out[(r.date, c)][1])
        # ev sahibinin beklenen isabetli şutu − deplasmanınki (hücum + rakibin yediği)
        sot = (get("tf", r.home) + get("ta", r.away)) - (get("tf", r.away) + get("ta", r.home))
        shots = (get("sf", r.home) + get("sa", r.away)) - (get("sf", r.away) + get("sa", r.home))
        rows.append((sot, shots))
    return pd.DataFrame(rows, columns=["sot_diff", "shots_diff"], index=s.match_id).reset_index()


# ---------------------------------------------------------------- (b) eksikler
def _regulars(team_games, appearances):
    """Her (takım, game_id) için: o maçtan ÖNCEKİ son REGULAR_WINDOW resmi maçtaki dakika payları."""
    tg = team_games.sort_values(["team", "date", "game_id"]).reset_index(drop=True)
    mins = appearances.groupby(["team", "game_id"]).apply(
        lambda d: dict(zip(d.player_id, d.minutes_played)), include_groups=False).to_dict()
    reg = {}
    for team, g in tg.groupby("team"):
        ids, dates = g.game_id.to_list(), g.date.to_list()
        for i, gid in enumerate(ids):
            prev = [j for j in range(max(0, i - REGULAR_WINDOW), i) if dates[j] < dates[i]]
            w = {}
            for j in prev:
                for p, m in mins.get((team, ids[j]), {}).items():
                    w[p] = w.get(p, 0.0) + m
            n = max(len(prev), 1)
            reg[(team, gid)] = {p: m / (90.0 * n) for p, m in w.items() if m > 0}
    return reg


def _value_asof(pairs: pd.DataFrame, valuations: pd.DataFrame) -> np.ndarray:
    """pairs: player_id, date → maç tarihinden önceki son piyasa değeri (yoksa 0)."""
    p = pairs.reset_index().sort_values("date")
    v = valuations.sort_values("date")
    m = pd.merge_asof(p, v, on="date", by="player_id", allow_exact_matches=False)
    return m.sort_values("index")["value"].fillna(0).to_numpy()


def player_features(matches: pd.DataFrame, tm: dict) -> pd.DataFrame:
    """matches: match_id, date, home, away, game_id."""
    tg = tm["team_games"]
    reg = _regulars(tg, tm["appearances"])
    squad = tm["lineups"].groupby(["game_id", "team"]).player_id.apply(set).to_dict()
    # önceki lig maçında ceza getiren kart: o takımın bir sonraki lig maçında cezalı
    league_tg = tg[tg.competition_id == "TR1"].sort_values(["team", "date"])
    league_tg = league_tg.assign(prev_game=league_tg.groupby("team").game_id.shift(1))
    prev_game = league_tg.set_index(["team", "game_id"])["prev_game"].to_dict()
    banned = tm["cards"].groupby(["game_id", "team"]).player_id.apply(set).to_dict()

    recs, val_pairs = [], []
    for r in matches.itertuples():
        for side, team in (("h", r.home), ("a", r.away)):
            gid = r.game_id
            if pd.isna(gid):
                recs.append(dict(match_id=r.match_id, side=side, susp=np.nan, miss_min=np.nan, missing=set(), regs={}))
                continue
            regs = reg.get((team, gid), {})
            pg = prev_game.get((team, gid))
            susp_players = banned.get((pg, team), set()) if pg is not None and not pd.isna(pg) else set()
            susp = sum(regs.get(p, 0.0) for p in susp_players)
            sq = squad.get((gid, team))
            missing = {p for p in regs if sq is not None and p not in sq}
            miss_min = sum(regs[p] for p in missing) if sq is not None else np.nan
            recs.append(dict(match_id=r.match_id, side=side, susp=susp, miss_min=miss_min,
                             missing=missing, regs=regs))
            for p in regs:
                val_pairs.append((p, r.date))
    vp = pd.DataFrame(val_pairs, columns=["player_id", "date"]).drop_duplicates()
    vp["value"] = _value_asof(vp[["player_id", "date"]], tm["valuations"]) if len(vp) else []
    vmap = {(p, d): v for p, d, v in vp.itertuples(index=False)}
    date_of = matches.set_index("match_id").date.to_dict()
    for rec in recs:
        d = date_of[rec["match_id"]]
        tot = sum(w * vmap.get((p, d), 0.0) for p, w in rec["regs"].items())
        miss = sum(rec["regs"][p] * vmap.get((p, d), 0.0) for p in rec["missing"])
        rec["miss_val"] = (miss / tot) if (tot > 0 and not np.isnan(rec["miss_min"])) else np.nan
    df = pd.DataFrame(recs).drop(columns=["missing", "regs"])
    wide = df.pivot(index="match_id", columns="side", values=["susp", "miss_min", "miss_val"])
    out = pd.DataFrame({
        "susp_diff": wide[("susp", "h")] - wide[("susp", "a")],
        "miss_min_diff": wide[("miss_min", "h")] - wide[("miss_min", "a")],
        "miss_val_diff": wide[("miss_val", "h")] - wide[("miss_val", "a")],
    })
    return out.reset_index()


# ---------------------------------------------------------------- (c) yoğunluk
def schedule_features(matches: pd.DataFrame, team_games: pd.DataFrame) -> pd.DataFrame:
    """Dinlenme günü (≤14), son 14 günde maç sayısı, bir sonraki resmi maça gün (≤7).
    Fikstür önceden ilan edildiği için gelecekteki maçın TARİHİ maç öncesi bilgidir (sonucu değil)."""
    cal = {t: np.sort(g.date.dt.normalize().unique()) for t, g in team_games.groupby("team")}
    rows = []
    for r in matches.itertuples():
        d = np.datetime64(pd.Timestamp(r.date).normalize())
        vals = []
        for team in (r.home, r.away):
            ds = cal.get(team, np.array([], dtype="datetime64[ns]"))
            prev = ds[ds < d]
            nxt = ds[ds > d]
            rest = min((d - prev[-1]) / np.timedelta64(1, "D"), 14) if len(prev) else 14
            n14 = int(((ds < d) & (ds >= d - np.timedelta64(14, "D"))).sum())
            nd = min((nxt[0] - d) / np.timedelta64(1, "D"), 7) if len(nxt) else 7
            vals.append((rest, n14, nd))
        rows.append((r.match_id, vals[0][0] - vals[1][0], vals[0][1] - vals[1][1], vals[0][2] - vals[1][2]))
    return pd.DataFrame(rows, columns=["match_id", "rest_diff", "n14_diff", "next_diff"])


# ---------------------------------------------------------------- (d) hareket
def movement_features(df: pd.DataFrame) -> pd.DataFrame:
    """log(kapanış ihtimali / açılış ihtimali) — kapanış bilinmeden hesaplanamaz."""
    return pd.DataFrame({
        "match_id": df.match_id,
        "mov_h": np.log(df.mkt_h / df.open_mkt_h),
        "mov_a": np.log(df.mkt_a / df.open_mkt_a),
    })


# ---------------------------------------------------------------- hepsi
def raw_shots_table() -> pd.DataFrame:
    from .data import SEASONS, read_raw, clean_season
    frames = []
    for s in SEASONS:
        raw = read_raw(s)
        c = clean_season(raw, s)
        frames.append(pd.DataFrame({"season": s, "date": c.date, "home": c.home, "away": c.away,
                                    "hs": raw.HS.to_numpy(), "as_": raw.AS.to_numpy(),
                                    "hst": raw.HST.to_numpy(), "ast": raw.AST.to_numpy()}))
    return pd.concat(frames, ignore_index=True)


def build_features(matches: pd.DataFrame, tm: dict, shots: pd.DataFrame) -> pd.DataFrame:
    """matches: faz 1 tablosu (forfeit hariç) + game_id. shots: match_id, hs, as_, hst, ast."""
    m = matches[["match_id", "date", "home", "away", "game_id"]]
    f = shot_features(m, shots)
    f = f.merge(player_features(m, tm), on="match_id", how="left")
    f = f.merge(schedule_features(m, tm["team_games"]), on="match_id", how="left")
    return f
