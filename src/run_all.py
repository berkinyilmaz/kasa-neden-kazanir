"""Tüm hattı çalıştırır: python -m src.run_all [--half-life 180]"""
import argparse

import numpy as np

from . import avg_check, backtest, data, evaluate, market, phase2, report
from .model import DEFAULT_HALF_LIFE_DAYS

WARMUP_SEASON = data.SEASONS[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--half-life", type=float, default=DEFAULT_HALF_LIFE_DAYS,
                    help="Üstel azalmanın yarı ömrü (gün)")
    args = ap.parse_args()
    np.random.seed(evaluate.SEED)

    matches = market.add_market_probs(data.load_matches(rebuild=True))
    has_close = matches["close_h"].notna().mean()
    print(f"✅ Veri: {matches.season.nunique()} sezon, {len(matches)} maç "
          f"({int(matches.forfeit.sum())} hükmen), %{has_close * 100:.0f}'ında kapanış oranı var")
    print(f"✅ Piyasa ihtimali: ortalama marj %{matches.margin.mean() * 100:.2f}")

    print(f"… Walk-forward (yarı ömür {args.half_life:.0f} gün)")
    pred = backtest.walk_forward(matches, half_life_days=args.half_life, verbose=True)
    pred = backtest.add_blend(backtest.attach(pred, matches))
    leaks = (pred["train_max_date"] >= pred["date"]).sum()
    assert leaks == 0, "sızıntı"
    print(f"✅ Model + backtest: {pred.week_start.nunique()} haftalık yeniden fit, "
          f"{len(pred)} tahmin, sızıntı ihlali {leaks}")

    res = evaluate.evaluate(pred, WARMUP_SEASON)
    o, b = res["overall"], res["best"]
    print(f"✅ Değerlendirme: {o['n']} maç · log loss model {o['model_logloss']:.4f} / "
          f"piyasa {o['piyasa_logloss']:.4f} / karışım {o['karışım_logloss']:.4f}")
    print(res["betting"].to_string(index=False))

    meta = (f"Değerlendirme: {o['n']} maç ({', '.join(s[:2] + '/' + s[2:] for s in sorted(res['eval'].season.unique()))}); "
            f"{WARMUP_SEASON[:2]}/{WARMUP_SEASON[2:]} ısınma. Yarı ömür {args.half_life:.0f} gün. "
            f"Veri: football-data.co.uk.")
    pred.to_parquet(data.ROOT / "data" / "processed" / "predictions.parquet", index=False)

    # ---------------- Faz 2a
    print("… Faz 2: özellikler (transfermarkt-datasets + şutlar), M1, M2, ablation")
    frame = phase2.build_frame(matches, pred, tm=phase2.F.load_tm(rebuild=True))
    frame = phase2.fit_all(frame)
    r2 = phase2.evaluate(frame, WARMUP_SEASON)
    c2 = r2["comparison"].set_index("model")
    print(f"✅ Faz 2 değerlendirme: {r2['n']} maç · log loss M1 {c2.loc['M1', 'logloss']:.4f} / "
          f"M2 {c2.loc['M2', 'logloss']:.4f} / açılış {c2.loc['Açılış piyasası', 'logloss']:.4f} / "
          f"kapanış {c2.loc['Kapanış piyasası', 'logloss']:.4f}")
    print(r2["ablation"].round(4).to_string(index=False))
    v2 = phase2.verdict(r2)
    meta2 = (f"Değerlendirme: {r2['n']} maç (ısınma hariç; açılış ve kapanış oranı aynı kaynaktan olan maçlar). "
             f"Veri: football-data.co.uk + transfermarkt-datasets (CC0, kişisel araştırma).")
    # ---------------- Faz 2b kontrolü: piyasa ortalaması (Avg) oranlarıyla özelliksiz M2
    ra = avg_check.evaluate(avg_check.build(matches, pred), WARMUP_SEASON)
    ba = ra["best"]
    print(f"✅ Faz 2b Avg kontrolü: {ra['n']} maç · eşik {ba['threshold']:.2f} · ROI {ba['roi'] * 100:+.2f}% · "
          f"CLV {ba['clv'] * 100:+.2f}% [{ba['clv_ci_lo'] * 100:+.2f}, {ba['clv_ci_hi'] * 100:+.2f}] · "
          f"{'GEÇTİ' if ra['passes'] else 'avantaj yok'}")
    path = report.build(res, meta, report.phase2_section(r2, v2, meta2) + avg_check.report_section(ra))
    print(f"✅ Rapor: {path}")
    frame.to_parquet(data.ROOT / "data" / "processed" / "phase2_predictions.parquet", index=False)

    print("\n— Özet —")
    print(f"Maç sayısı (ısınma sonrası): {o['n']}")
    print(f"Log loss: model {o['model_logloss']:.4f} · piyasa {o['piyasa_logloss']:.4f}")
    print(f"En iyi eşik {b['threshold']:.2f}: ROI {b['roi'] * 100:+.2f}% "
          f"(%95 GA {b['roi_ci_lo'] * 100:+.2f}% / {b['roi_ci_hi'] * 100:+.2f}%), {int(b['bets'])} bahis")
    print(report.verdict(res))
    b2 = r2["best"]["M2"]
    print("\n— Faz 2 özeti —")
    print(f"Maç sayısı: {r2['n']}")
    print(f"Log loss: M1 {c2.loc['M1', 'logloss']:.4f} · M2 {c2.loc['M2', 'logloss']:.4f} · "
          f"açılış {c2.loc['Açılış piyasası', 'logloss']:.4f} · kapanış {c2.loc['Kapanış piyasası', 'logloss']:.4f}")
    print(f"M2 en iyi eşik {b2['threshold']:.2f}: ROI {b2['roi'] * 100:+.2f}% "
          f"(%95 GA {b2['roi_ci_lo'] * 100:+.2f}% / {b2['roi_ci_hi'] * 100:+.2f}%), "
          f"CLV {b2['clv'] * 100:+.2f}% (%95 GA {b2['clv_ci_lo'] * 100:+.2f}% / {b2['clv_ci_hi'] * 100:+.2f}%)")
    print(v2)


if __name__ == "__main__":
    main()
