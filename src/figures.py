"""README görselleri: rapordaki kalibrasyon ve kümülatif kâr/zarar grafiklerini PNG olarak docs/img/ altına yazar.

Çalıştırma (önce python -m src.run_all): python -m src.figures
Çizim kodu report.py'dekiyle aynıdır; yalnızca çıktı SVG yerine PNG'dir.
"""
import pandas as pd

from . import evaluate, phase2, report
from .data import ROOT, SEASONS

IMG = ROOT / "docs" / "img"


def _png_writer(name):
    def save(fig):
        fig.savefig(IMG / name, format="png", dpi=160, bbox_inches="tight", facecolor="white")
        report.plt.close(fig)
        return ""
    return save


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    processed = ROOT / "data" / "processed"
    res = evaluate.evaluate(pd.read_parquet(processed / "predictions.parquet"), SEASONS[0])
    r2 = phase2.evaluate(pd.read_parquet(processed / "phase2_predictions.parquet"), SEASONS[0])
    original = report._svg
    try:
        for name, fn, arg in [
            ("faz1-kalibrasyon.png", report.calibration_chart, res["calibration"]),
            ("faz1-kar-zarar.png", report.pnl_chart, res["curves"]),
            ("faz2-kalibrasyon.png", report.calibration_chart_p2, r2["calibration"]),
            ("faz2-kar-zarar.png", report.pnl_chart_p2, r2["curves"]),
        ]:
            report._svg = _png_writer(name)
            fn(arg)
            print(f"✅ {IMG / name}")
    finally:
        report._svg = original


if __name__ == "__main__":
    main()
