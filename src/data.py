"""Ham football-data.co.uk CSV'lerini tek temiz tabloya çevirir."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed" / "matches.parquet"

SEASONS = ["1920", "2021", "2122", "2223", "2324", "2425", "2526"]

# football-data kısaltmaları -> okunur, sezonlar arası tek ad
TEAM_NAMES = {
    "Ad. Demirspor": "Adana Demirspor",
    "Ankaragucu": "Ankaragücü",
    "Besiktas": "Beşiktaş",
    "Buyuksehyr": "Başakşehir",
    "Erzurum BB": "Erzurumspor",
    "Eyupspor": "Eyüpspor",
    "Fenerbahce": "Fenerbahçe",
    "Genclerbirligi": "Gençlerbirliği",
    "Goztep": "Göztepe",
    "Istanbulspor": "İstanbulspor",
    "Karagumruk": "Karagümrük",
    "Kasimpasa": "Kasımpaşa",
    "Rizespor": "Çaykur Rizespor",
    "Umraniyespor": "Ümraniyespor",
}

# (açılış H/D/A, kapanış H/D/A) — öncelik sırasıyla
ODDS_SOURCES = [
    ("pinnacle", ("PSH", "PSD", "PSA"), ("PSCH", "PSCD", "PSCA")),
    ("average", ("AvgH", "AvgD", "AvgA"), ("AvgCH", "AvgCD", "AvgCA")),
]


def read_raw(season: str) -> pd.DataFrame:
    path = RAW_DIR / f"T1_{season}.csv"
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="latin-1")
    df.columns = [c.strip() for c in df.columns]
    return df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])


def _pick_odds(df: pd.DataFrame, which: int):
    """Her satır için ilk tam (3 oranı da dolu) kaynağı seçer. which: 1=açılış, 2=kapanış."""
    out = np.full((len(df), 3), np.nan)
    src = np.array([None] * len(df), dtype=object)
    for spec in ODDS_SOURCES:
        name, cols = spec[0], spec[which]
        if not all(c in df.columns for c in cols):
            continue
        vals = df[list(cols)].apply(pd.to_numeric, errors="coerce").to_numpy(float)
        ok = np.isfinite(vals).all(axis=1) & (vals > 1).all(axis=1) & np.isnan(out).any(axis=1)
        out[ok] = vals[ok]
        src[ok] = name
    return out, src


def clean_season(df: pd.DataFrame, season: str) -> pd.DataFrame:
    open_, open_src = _pick_odds(df, 1)
    close, close_src = _pick_odds(df, 2)
    hg = df["FTHG"].astype(int).to_numpy()
    ag = df["FTAG"].astype(int).to_numpy()
    out = pd.DataFrame({
        "season": season,
        "date": pd.to_datetime(df["Date"], dayfirst=True, format="mixed"),
        "home": df["HomeTeam"].str.strip().replace(TEAM_NAMES),
        "away": df["AwayTeam"].str.strip().replace(TEAM_NAMES),
        "home_goals": hg,
        "away_goals": ag,
        "result": df["FTR"].str.strip(),
        "open_h": open_[:, 0], "open_d": open_[:, 1], "open_a": open_[:, 2],
        "open_source": open_src,
        "close_h": close[:, 0], "close_d": close[:, 1], "close_a": close[:, 2],
        "close_source": close_src,
    })
    # Hükmen maçlar: hiç oran yok, şut istatistiği yok ve skor 3-0 / 0-3.
    no_stats = df["HS"].isna().to_numpy() if "HS" in df.columns else np.zeros(len(df), bool)
    no_odds = np.isnan(close).any(axis=1) & np.isnan(open_).any(axis=1)
    awarded = ((hg == 3) & (ag == 0)) | ((hg == 0) & (ag == 3))
    out["forfeit"] = no_stats & no_odds & awarded
    return out


def build_matches() -> pd.DataFrame:
    frames = [clean_season(read_raw(s), s) for s in SEASONS]
    df = pd.concat(frames, ignore_index=True)
    expected = np.where(df.home_goals > df.away_goals, "H",
                        np.where(df.home_goals < df.away_goals, "A", "D"))
    if (expected != df.result).any():
        raise ValueError("FTR ile skor uyuşmuyor")
    df = df.sort_values(["date", "home"], kind="mergesort").reset_index(drop=True)
    df.insert(0, "match_id", np.arange(len(df)))
    return df


def load_matches(rebuild: bool = False) -> pd.DataFrame:
    if rebuild or not PROCESSED.exists():
        df = build_matches()
        PROCESSED.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(PROCESSED, index=False)
    return pd.read_parquet(PROCESSED)
