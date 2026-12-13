"""Faz 2b kontrolü: özelliksiz M2'yi Pinnacle yerine PİYASA ORTALAMASI (Avg) açılış oranlarıyla eğit.

Tarayıcı yalnızca fixtures.csv'deki Avg oranlarını görebileceği için, Avg ile avantaj yoksa
tarayıcı kurulmaz. Aynı walk-forward (stack.walk_forward, haftalık, yalnızca geçmiş haftalar).
"""
import numpy as np
import pandas as pd

from . import evaluate as E
from . import market, stack
from .data import SEASONS, TEAM_NAMES, read_raw

AVG_OPEN = ["avg_open_h", "avg_open_d", "avg_open_a"]
AVG_CLOSE = ["avg_close_h", "avg_close_d", "avg_close_a"]
P_OPEN = ["avgp_open_h", "avgp_open_d", "avgp_open_a"]
P_CLOSE = ["avgp_close_h", "avgp_close_d", "avgp_close_a"]
M2A = ["m2a_h", "m2a_d", "m2a_a"]


def avg_odds_table() -> pd.DataFrame:
    frames = []
    for s in SEASONS:
        r = read_raw(s)
        frames.append(pd.DataFrame({
            "season": s,
            "home": r["HomeTeam"].str.strip().replace(TEAM_NAMES),
            "away": r["AwayTeam"].str.strip().replace(TEAM_NAMES),
            **{c: pd.to_numeric(r[src], errors="coerce") for c, src in zip(
                AVG_OPEN + AVG_CLOSE, ["AvgH", "AvgD", "AvgA", "AvgCH", "AvgCD", "AvgCA"])},
        }))
    return pd.concat(frames, ignore_index=True)


def build(matches: pd.DataFrame, pred: pd.DataFrame) -> pd.DataFrame:
    """pred: faz 1 walk-forward çıktısı (week_start, y, season, match_id…)."""
    odds = matches[["match_id", "season", "home", "away"]].merge(avg_odds_table(), on=["season", "home", "away"])
    df = pred[["match_id", "week_start", "date", "season", "y"]].merge(odds.drop(columns=["season", "home", "away"]),
                                                                       on="match_id")
    ok = df[AVG_OPEN + AVG_CLOSE].notna().all(axis=1) & (df[AVG_OPEN + AVG_CLOSE] > 1).all(axis=1)
    df = df[ok].sort_values(["week_start", "match_id"]).reset_index(drop=True)
    po, _ = market.implied_probs(df[AVG_OPEN].to_numpy())
    pc, _ = market.implied_probs(df[AVG_CLOSE].to_numpy())
    df[P_OPEN], df[P_CLOSE] = po, pc
    df[M2A] = stack.walk_forward(df, P_OPEN, [])
    return df


def evaluate(df: pd.DataFrame, warmup_season: str) -> dict:
    ev = df[df["season"] != warmup_season].reset_index(drop=True)
    y = ev["y"].to_numpy()
    ll = {k: E.row_logloss(ev[c].to_numpy(), y) for k, c in
          {"M2-Avg": M2A, "Avg açılış": P_OPEN, "Avg kapanış": P_CLOSE}.items()}
    comp = pd.DataFrame([{"model": k, "logloss": v.mean(), "brier": E.brier(ev[c].to_numpy(), y),
                          "vs_close": E.paired_diff_ci(v, ll["Avg kapanış"]),
                          "vs_open": E.paired_diff_ci(v, ll["Avg açılış"])}
                         for (k, v), c in zip(ll.items(), [M2A, P_OPEN, P_CLOSE])])
    betting = E.betting_table(ev, M2A, AVG_OPEN, AVG_CLOSE)
    best = betting.loc[betting["roi"].idxmax()]
    return {"n": len(ev), "comparison": comp, "betting": betting, "best": best,
            "passes": bool(best["clv_ci_lo"] > 0)}


def main():
    from .data import load_matches
    matches = market.add_market_probs(load_matches())
    pred = pd.read_parquet(E.__file__.replace("src/evaluate.py", "data/processed/predictions.parquet"))
    r = evaluate(build(matches, pred), SEASONS[0])
    print(f"Maç: {r['n']}")
    print(r["comparison"].to_string(index=False))
    print(r["betting"].round(4).to_string(index=False))
    b = r["best"]
    print(f"En iyi eşik {b['threshold']:.2f}: ROI {b['roi']*100:+.2f}% [{b['roi_ci_lo']*100:+.2f}, {b['roi_ci_hi']*100:+.2f}] · "
          f"CLV {b['clv']*100:+.2f}% [{b['clv_ci_lo']*100:+.2f}, {b['clv_ci_hi']*100:+.2f}] · geçti: {r['passes']}")
    return r


if __name__ == "__main__":
    main()


def report_section(r: dict) -> str:
    """Faz 2 raporuna eklenen 'Avg oranlarla avantaj yok' bölümü (mevcut tasarım sınıflarıyla)."""
    import html as _h
    from .report import _ci, _f, _pct
    c = r["comparison"].set_index("model")
    b = r["best"]
    comp_rows = "".join(
        f"<tr><td>{_h.escape(k)}</td><td>{_f(x['logloss'])}</td><td>{_f(x['brier'])}</td>"
        f"<td class='{'win' if x['vs_close'][2] < 0 else ''}'>{'—' if k == 'Avg kapanış' else _ci(x['vs_close'])}</td>"
        f"<td class='{'win' if x['vs_open'][2] < 0 else ''}'>{'—' if k == 'Avg açılış' else _ci(x['vs_open'])}</td></tr>"
        for k, x in c.iterrows())
    bet_rows = "".join(
        f"<tr><td>{t.threshold:.2f}</td><td>{int(t.bets)}</td><td>{_pct(t.hit_rate, 1).lstrip('+')}</td>"
        f"<td>{t.profit:+.1f}</td><td>{_pct(t.roi)}</td><td>[{_pct(t.roi_ci_lo)}, {_pct(t.roi_ci_hi)}]</td>"
        f"<td>{_pct(t.clv, 2)} <span class='ci'>[{_pct(t.clv_ci_lo, 2)}, {_pct(t.clv_ci_hi, 2)}]</span></td></tr>"
        for t in r["betting"].itertuples())
    verdict = ("Avg oranlarla avantaj yok: özelliksiz M2 piyasa ortalamasının açılış oranlarıyla eğitildiğinde "
               f"en iyi eşikte ({b['threshold']:.2f}) CLV {_pct(b['clv'], 2)} ve %95 GA "
               f"[{_pct(b['clv_ci_lo'], 2)}, {_pct(b['clv_ci_hi'], 2)}] sıfırı içeriyor; tarayıcı kurulmadı.")
    return f"""
<section class="panel" aria-labelledby="avgcheck"><h2 id="avgcheck">Avg oranlarla avantaj yok</h2>
<p>Faz 2b kontrolü. Canlı veride (football-data fixtures.csv) Pinnacle oranı olmadığı için özelliksiz M2 — açılış ihtimallerinin yeniden kalibrasyonu — bu kez <strong>piyasa ortalamasının</strong> açılış oranlarıyla (AvgH/AvgD/AvgA) aynı haftalık walk-forward düzeniyle eğitildi; bahisler Avg açılış oranından, CLV Avg kapanışa (AvgCH…) göre. {r['n']} maç, ısınma hariç.</p>
<p class="verdict" style="color:var(--bad);font-size:16px">{_h.escape(verdict)}</p>
<table><thead><tr><th>Model</th><th>Log loss</th><th>Brier</th><th>Fark · Avg kapanış</th><th>Fark · Avg açılış</th></tr></thead>
<tbody>{comp_rows}</tbody></table>
<p style="margin-top:18px">Yeniden kalibrasyon Avg açılışı anlamlı biçimde iyileştiriyor ama Avg kapanıştan ayırt edilemiyor. Sanal bahis (p × Avg açılış oranı &gt; 1 + eşik → 1 birim; aralıklar 1000 tekrarlı bootstrap, seed 42):</p>
<table><thead><tr><th>Eşik</th><th>Bahis</th><th>İsabet</th><th>Kâr</th><th>ROI</th><th>%95 GA</th><th>CLV · Avg kapanış</th></tr></thead>
<tbody>{bet_rows}</tbody></table>
<p style="margin-top:14px">0.10 eşiğinde CLV aralığı sıfırın üstünde ama yalnızca {int(r['betting'].iloc[-1]['bets'])} bahis var; bu, geriye dönük seçilmiş küçük bir alt küme olduğundan kanıt sayılmadı. Faz 2a'daki +%2,02'lik CLV Pinnacle ara görüntüsüne aitti ve piyasa ortalamasına taşınmadı.</p>
</section>
"""
