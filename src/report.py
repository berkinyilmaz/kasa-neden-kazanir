"""reports/index.html — tek dosyalık, statik pano (grafikler gömülü SVG)."""
import html
import io
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache" / "matplotlib"))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

REPORT = ROOT / "reports" / "index.html"
ACCENT = "#0071e3"
GRAY = "#86868b"
INK = "#1d1d1f"
THR_COLORS = {0.02: "#0071e3", 0.05: "#34a853", 0.10: "#ff9500"}

plt.rcParams.update({
    "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 10, "axes.edgecolor": "#d2d2d7", "axes.labelcolor": INK,
    "xtick.color": GRAY, "ytick.color": GRAY, "axes.spines.top": False,
    "axes.spines.right": False, "svg.fonttype": "none",
})


def _svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", transparent=True)
    plt.close(fig)
    s = buf.getvalue()
    return s[s.index("<svg"):]


def calibration_chart(cal) -> str:
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    ax.plot([0, 1], [0, 1], color="#d2d2d7", lw=1, ls="--", label="Mükemmel kalibrasyon")
    for name, color, marker in [("piyasa", GRAY, "s"), ("model", ACCENT, "o")]:
        c = cal[name].dropna()
        ax.plot(c["predicted"], c["observed"], marker=marker, color=color, lw=1.6, ms=5,
                label=name.capitalize())
    ax.set_xlabel("Tahmin edilen ihtimal")
    ax.set_ylabel("Gerçekleşen oran")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.legend(frameon=False, loc="upper left")
    ax.grid(color="#f0f0f2", lw=0.8)
    return _svg(fig)


def pnl_chart(curves) -> str:
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.axhline(0, color="#d2d2d7", lw=1)
    for t, c in curves.items():
        if len(c):
            ax.plot(c["date"], c["cum"], color=THR_COLORS.get(t, INK), lw=1.6,
                    label=f"Eşik {t:.2f} ({len(c)} bahis)")
    ax.set_ylabel("Kümülatif kâr/zarar (birim)")
    ax.legend(frameon=False, loc="lower left")
    ax.grid(color="#f0f0f2", lw=0.8)
    fig.autofmt_xdate()
    return _svg(fig)


def _f(x, d=4):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def _pct(x, d=1):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:+.{d}f}%"


def verdict(res) -> str:
    o, b = res["overall"], res["best"]
    beat = o["model_logloss"] < o["piyasa_logloss"]
    s = "Model piyasayı geçti" if beat else "Model piyasayı geçemedi"
    s += (f": log loss {o['model_logloss']:.4f} (model) / {o['piyasa_logloss']:.4f} (piyasa)")
    if b["roi_ci_lo"] > 0:
        s += f", en iyi eşikte ROI'nin güven aralığı tamamen pozitif."
    else:
        s += (f"; sanal bahiste en iyi eşiğin ROI'si {_pct(b['roi'])} ve güven aralığı "
              f"[{_pct(b['roi_ci_lo'])}, {_pct(b['roi_ci_hi'])}] sıfırı {'içeriyor' if b['roi_ci_hi'] >= 0 else 'içermiyor (zarar)'}.")
    return s


P2_COLORS = {"M1": "#0071e3", "M2": "#34a853", "piyasa": GRAY}


def calibration_chart_p2(cal) -> str:
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    ax.plot([0, 1], [0, 1], color="#d2d2d7", lw=1, ls="--", label="Mükemmel kalibrasyon")
    for name, marker in [("piyasa", "s"), ("M1", "o"), ("M2", "^")]:
        c = cal[name].dropna()
        ax.plot(c["predicted"], c["observed"], marker=marker, color=P2_COLORS[name], lw=1.6, ms=5,
                label="Kapanış piyasası" if name == "piyasa" else name)
    ax.set_xlabel("Tahmin edilen ihtimal")
    ax.set_ylabel("Gerçekleşen oran")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.legend(frameon=False, loc="upper left")
    ax.grid(color="#f0f0f2", lw=0.8)
    return _svg(fig)


def pnl_chart_p2(curves) -> str:
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.axhline(0, color="#d2d2d7", lw=1)
    for label, c in curves.items():
        if len(c):
            ax.plot(c["date"], c["cum"], color=P2_COLORS[label.split(" ")[0]], lw=1.6,
                    label=f"{label} ({len(c)} bahis)")
    ax.set_ylabel("Kümülatif kâr/zarar (birim)")
    ax.legend(frameon=False, loc="lower left")
    ax.grid(color="#f0f0f2", lw=0.8)
    fig.autofmt_xdate()
    return _svg(fig)


def _ci(t, d=4):
    return f"{t[0]:+.{d}f} <span class='ci'>[{t[1]:+.{d}f}, {t[2]:+.{d}f}]</span>"


GROUP_NAMES = {"a": "a · şut tabanlı güç", "b": "b · eksik oyuncu", "c": "c · dinlenme/yoğunluk",
               "hepsi": "tüm gruplar (yalnızca çapa + kalibrasyon)"}


def phase2_section(r2, verdict2: str, meta2: str) -> str:
    c = r2["comparison"].set_index("model")
    b2 = r2["best"]["M2"]
    mov = r2["movement"]
    cards = [
        ("Log loss · M1", _f(c.loc["M1", "logloss"]), f"Dixon-Coles + özellikler · Brier {_f(c.loc['M1', 'brier'])}"),
        ("Log loss · M2", _f(c.loc["M2", "logloss"]), f"Açılış çapalı · Brier {_f(c.loc['M2', 'brier'])}"),
        ("Log loss · kapanış piyasası", _f(c.loc["Kapanış piyasası", "logloss"]),
         f"Açılış piyasası {_f(c.loc['Açılış piyasası', 'logloss'])}"),
        (f"M2 en iyi eşik ROI · {b2['threshold']:.2f}", _pct(b2["roi"]),
         f"%95 GA [{_pct(b2['roi_ci_lo'])}, {_pct(b2['roi_ci_hi'])}] · CLV {_pct(b2['clv'], 2)}"),
    ]
    card_html = "".join(
        f'<div class="card"><div class="label">{html.escape(l)}</div>'
        f'<div class="value">{html.escape(v)}</div><div class="sub">{html.escape(s)}</div></div>'
        for l, v, s in cards)

    comp_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{_f(r['logloss'])}</td><td>{_f(r['brier'])}</td>"
        f"<td class='{'win' if r['vs_close'][2] < 0 else ''}'>{'—' if k == 'Kapanış piyasası' else _ci(r['vs_close'])}</td>"
        f"<td class='{'win' if r['vs_open'][2] < 0 else ''}'>{'—' if k == 'Açılış piyasası' else _ci(r['vs_open'])}</td></tr>"
        for k, r in c.iterrows())

    names = ["Faz 1 (Dixon-Coles)", "M1", "M2", "Açılış piyasası", "Kapanış piyasası"]
    season_rows = ""
    for s in r2["seasons"].to_dict("records"):
        best = min(names, key=lambda k: s[k])
        season_rows += (f"<tr><td>{s['season'][:2]}/{s['season'][2:]}</td><td>{s['n']}</td>"
                        + "".join(f"<td class='{'win' if k == best else ''}'>{_f(s[k])}</td>" for k in names)
                        + "</tr>")

    abl_rows = "".join(
        f"<tr><td>{r['model']}</td><td>{html.escape(GROUP_NAMES[r['group']])}</td><td>{_f(r['full'])}</td>"
        f"<td>{_f(r['without'])}</td><td class='{'win' if r['delta'] > 0 else ''}'>{r['delta']:+.4f}</td></tr>"
        for r in r2["ablation"].to_dict("records"))

    bet_rows = ""
    labels = {"M1": "M1 · kapanış oranında", "M2": "M2 · açılış oranında",
              "Faz 1 · açılışta (referans)": "Faz 1 · açılış oranında (referans)"}
    for k, t in r2["betting"].items():
        for r in t.itertuples():
            clv = "≡ 0 (kapanışta oynuyor)" if k == "M1" else \
                f"{_pct(r.clv, 2)} <span class='ci'>[{_pct(r.clv_ci_lo, 2)}, {_pct(r.clv_ci_hi, 2)}]</span>"
            bet_rows += (f"<tr><td>{html.escape(labels[k])}</td><td>{r.threshold:.2f}</td><td>{int(r.bets)}</td>"
                         f"<td>{_pct(r.hit_rate, 1).lstrip('+')}</td><td>{r.profit:+.1f}</td><td>{_pct(r.roi)}</td>"
                         f"<td>[{_pct(r.roi_ci_lo)}, {_pct(r.roi_ci_hi)}]</td><td>{clv}</td></tr>")

    any_win = c.loc[["M1", "M2"], "vs_close"].map(lambda t: t[2] < 0).any()
    return f"""
<hr class="sep" aria-hidden="true">
<section aria-labelledby="faz2">
<div class="eyebrow">Faz 2a · yeni bilgi: şutlar, eksik oyuncular, fikstür yoğunluğu</div>
<h1 id="faz2">Yeni özellikler farkı kapattı mı?</h1>
<p class="verdict" style="color:{'var(--good)' if any_win else 'var(--bad)'}">{html.escape(verdict2)}</p>
<p class="meta">{html.escape(meta2)}</p>

<section class="cards" aria-label="Faz 2 özeti">{card_html}</section>

<section class="panel"><h2>Kıyas</h2>
<p>Fark = model log loss − piyasa log loss (negatif = model daha iyi); köşeli parantez maç bazında 1000 tekrarlı eşleştirilmiş bootstrap %95 aralığı. Yeşil: aralığın tamamı sıfırın altında.</p>
<table><thead><tr><th>Model</th><th>Log loss</th><th>Brier</th><th>Fark · kapanış</th><th>Fark · açılış</th></tr></thead>
<tbody>{comp_rows}</tbody></table></section>

<div class="grid2">
<section class="panel"><h2>Kalibrasyon</h2>
<p>M1, M2 ve kapanış piyasası; 10 eşit kova.</p>
{calibration_chart_p2(r2["calibration"])}</section>
<section class="panel"><h2>Kümülatif sanal kâr/zarar</h2>
<p>M1 kapanış oranında, M2 açılış oranında oynar; her biri kendi en iyi eşiğinde. Gerçek para yok.</p>
{pnl_chart_p2(r2["curves"])}</section>
</div>

<section class="panel"><h2>Ablation</h2>
<p>Grup çıkarılınca log loss ne kadar değişiyor. Pozitif (yeşil) = grup yardımcı oluyor; negatif = grup modeli kötüleştiriyor.</p>
<table><thead><tr><th>Model</th><th>Çıkarılan grup</th><th>Tam model</th><th>Grupsuz</th><th>Δ</th></tr></thead>
<tbody>{abl_rows}</tbody></table></section>

<section class="panel"><h2>Sanal bahis ve CLV</h2>
<p>p × oran &gt; 1 + eşik → 1 birim. CLV = alınan oran / kapanış oranı − 1 (aynı bahisçi). ROI ve CLV aralıkları 1000 tekrarlı bootstrap (seed 42). "En iyi eşik" geriye dönük seçildiği için iyimserdir.</p>
<table><thead><tr><th>Model</th><th>Eşik</th><th>Bahis</th><th>İsabet</th><th>Kâr</th><th>ROI</th><th>%95 GA</th><th>CLV</th></tr></thead>
<tbody>{bet_rows}</tbody></table></section>

<section class="panel"><h2>Sezon sezon log loss</h2>
<p>Yeşil: o sezonun en düşük log loss'u.</p>
<table><thead><tr><th>Sezon</th><th>Maç</th><th>Faz 1</th><th>M1</th><th>M2</th><th>Açılış</th><th>Kapanış</th></tr></thead>
<tbody>{season_rows}</tbody></table></section>

<section class="panel"><h2>Deney (d): kapanış anında oran hareketi</h2>
<p>Hareket (açılış→kapanış) kapanış bilinmeden hesaplanamadığı için tahmin özelliği olarak kullanılmadı. Yalnızca şu soru soruldu: kapanış piyasasına hareket bilgisini eklemek onu geçiriyor mu?</p>
<table><thead><tr><th>Kapanış piyasası</th><th>Kapanış + hareket</th><th>Fark</th></tr></thead>
<tbody><tr><td>{_f(mov['close'])}</td><td>{_f(mov['with_move'])}</td><td class="{'win' if mov['diff'][2] < 0 else ''}">{_ci(mov['diff'])}</td></tr></tbody></table></section>

<section class="panel"><h2>Bilinen sınırlar</h2>
<ul class="limits">
<li>xG yok: ücretsiz ve izinli bir Süper Lig xG kaynağı bulunamadı; yerine football-data şut/isabetli şut sayıları kullanıldı.</li>
<li>Sakatlık listesi yok: eksik oyuncu etkisi, açıklanan kadroda olmayan düzenli oyuncular ve kart kurallarından öngörülen cezalarla yaklaşık hesaplandı.</li>
<li>Türkiye Kupası ve Süper Kupa maçları fikstür yoğunluğunda yok (yalnızca lig + Avrupa).</li>
<li>"Açılış" oranı gerçek açılış değil, football-data'nın maçtan 1–3 gün önceki ara görüntüsü.</li>
<li>Kadrolar maçtan ~60 dk önce açıklandığı için yalnızca M1'de kullanıldı; M1 bu yüzden kapanış oranında oynatıldı (CLV ≡ 0).</li>
<li>Ceza parametresi λ = 10 önceden sabitlendi, ayarlanmadı.</li>
</ul></section>
</section>
"""


def build(res, meta, phase2_html: str = "") -> Path:
    o, b = res["overall"], res["best"]
    blend_beats = o["karışım_logloss"] < o["piyasa_logloss"]
    cards = [
        ("Log loss · model", _f(o["model_logloss"]), f"Brier {_f(o['model_brier'])}"),
        ("Log loss · piyasa", _f(o["piyasa_logloss"]), f"Brier {_f(o['piyasa_brier'])}"),
        (f"En iyi eşik ROI · {b['threshold']:.2f}", _pct(b["roi"]),
         f"%95 GA [{_pct(b['roi_ci_lo'])}, {_pct(b['roi_ci_hi'])}] · {int(b['bets'])} bahis"),
        ("Karışım log loss", _f(o["karışım_logloss"]),
         "Piyasayı geçiyor" if blend_beats else "Piyasayı geçemiyor"),
    ]
    card_html = "".join(
        f'<div class="card"><div class="label">{html.escape(l)}</div>'
        f'<div class="value">{html.escape(v)}</div><div class="sub">{html.escape(s)}</div></div>'
        for l, v, s in cards)

    bet_rows = "".join(
        f"<tr><td>{r.threshold:.2f}</td><td>{int(r.bets)}</td><td>{_pct(r.hit_rate, 1).lstrip('+')}</td>"
        f"<td>{r.profit:+.1f}</td><td>{_pct(r.roi)}</td><td>[{_pct(r.roi_ci_lo)}, {_pct(r.roi_ci_hi)}]</td></tr>"
        for r in res["betting"].itertuples())

    season_rows = "".join(
        f"<tr><td>{s['season'][:2]}/{s['season'][2:]}</td><td>{s['n']}</td>"
        f"<td class='{'win' if s['model_logloss'] < s['piyasa_logloss'] else ''}'>{_f(s['model_logloss'])}</td>"
        f"<td>{_f(s['piyasa_logloss'])}</td><td>{_f(s['karışım_logloss'])}</td>"
        f"<td>{_f(s['model_brier'])}</td><td>{_f(s['piyasa_brier'])}</td><td>{s['blend_w_mean']:.2f}</td>"
        f"<td>{int(s[f'bets_{b.threshold}'])}</td><td>{_pct(s[f'roi_{b.threshold}'])}</td></tr>"
        for s in res["by_season"].to_dict("records"))

    beat = o["model_logloss"] < o["piyasa_logloss"]
    page = f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Süper Lig Model vs Piyasa</title>
<style>
:root {{ --bg:#ffffff; --surface:#fbfbfd; --ink:{INK}; --muted:{GRAY}; --line:#e8e8ed;
  --accent:{ACCENT}; --good:#1e8e3e; --bad:#d93025; --radius:20px;
  --shadow:0 1px 2px rgba(0,0,0,.04),0 6px 24px rgba(0,0,0,.05); }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink);
  font:15px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro Text","Helvetica Neue",Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased; }}
main {{ max-width:1080px; margin:0 auto; padding:56px 16px 40px; }}
.eyebrow {{ color:var(--muted); font-size:13px; letter-spacing:.02em; }}
h1 {{ font-size:34px; line-height:1.15; letter-spacing:-.02em; margin:6px 0 10px; }}
.verdict {{ font-size:19px; font-weight:600; margin:0 0 6px; color:{'var(--good)' if beat else 'var(--bad)'}; }}
.meta {{ color:var(--muted); font-size:13px; margin:0 0 36px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:16px; margin-bottom:40px; }}
.card, .panel {{ background:var(--surface); border:1px solid var(--line); border-radius:var(--radius); box-shadow:var(--shadow); }}
.card {{ padding:20px 22px; }}
.label {{ color:var(--muted); font-size:13px; }}
.value {{ font-size:30px; font-weight:600; letter-spacing:-.02em; margin:4px 0 2px; font-variant-numeric:tabular-nums; }}
.sub {{ color:var(--muted); font-size:13px; }}
h2 {{ font-size:21px; letter-spacing:-.01em; margin:0 0 4px; }}
.panel {{ padding:24px; margin-bottom:24px; overflow-x:auto; }}
.panel p {{ color:var(--muted); font-size:13px; margin:0 0 14px; }}
.grid2 {{ display:grid; grid-template-columns:minmax(0,5fr) minmax(0,7fr); gap:24px; }}
@media (max-width:820px) {{ .grid2 {{ grid-template-columns:1fr; }} h1 {{ font-size:28px; }} }}
svg {{ width:100%; height:auto; }}
table {{ width:100%; border-collapse:collapse; font-size:14px; font-variant-numeric:tabular-nums; }}
th {{ text-align:right; color:var(--muted); font-weight:500; font-size:12px; padding:8px 10px; border-bottom:1px solid var(--line); white-space:nowrap; }}
td {{ text-align:right; padding:9px 10px; border-bottom:1px solid var(--line); white-space:nowrap; }}
th:first-child, td:first-child {{ text-align:left; }}
td.win {{ color:var(--good); font-weight:600; }}
.ci {{ color:var(--muted); font-size:12px; }}
.sep {{ border:0; border-top:1px solid var(--line); margin:56px 0 40px; }}
.limits {{ margin:0; padding-left:18px; color:var(--ink); font-size:14px; }}
.limits li {{ margin:4px 0; }}
footer {{ text-align:center; color:var(--muted); font-size:12px; margin-top:32px; }}
footer a {{ color:var(--muted); text-decoration:none; }}
footer a:hover, footer a:focus-visible {{ color:var(--accent); text-decoration:underline; }}
</style></head>
<body><main>
<div class="eyebrow">Türkiye Süper Lig · Dixon-Coles vs kapanış oranları · walk-forward geriye dönük test</div>
<h1>Basit bir model piyasadan isabetli olabilir mi?</h1>
<p class="verdict">{html.escape(verdict(res))}</p>
<p class="meta">{html.escape(meta)}</p>

<section class="cards" aria-label="Özet">{card_html}</section>

<div class="grid2">
<section class="panel"><h2>Kalibrasyon</h2>
<p>Tüm 1-X-2 ihtimalleri 10 eşit kovada; nokta, kovadaki ortalama tahmin ve gerçekleşen oran.</p>
{calibration_chart(res["calibration"])}</section>
<section class="panel"><h2>Kümülatif sanal kâr/zarar</h2>
<p>Model ihtimali × kapanış oranı &gt; 1 + eşik olduğunda 1 birim. Gerçek para yok.</p>
{pnl_chart(res["curves"])}</section>
</div>

<section class="panel"><h2>Sanal bahis simülasyonu</h2>
<p>%95 güven aralığı: bahisler üzerinden 1000 tekrarlı bootstrap (seed 42). "En iyi eşik" geriye dönük seçildiği için iyimser bir tahmindir.</p>
<table><thead><tr><th>Eşik</th><th>Bahis</th><th>İsabet</th><th>Kâr (birim)</th><th>ROI</th><th>%95 GA</th></tr></thead>
<tbody>{bet_rows}</tbody></table></section>

<section class="panel"><h2>Sezon sezon</h2>
<p>Yeşil: model o sezon piyasadan düşük log loss aldı. Karışım ağırlığı w = modelin payı (yalnızca geçmiş haftalarla seçildi). Bahis kolonları en iyi eşik ({b['threshold']:.2f}) için.</p>
<table><thead><tr><th>Sezon</th><th>Maç</th><th>LL model</th><th>LL piyasa</th><th>LL karışım</th>
<th>Brier model</th><th>Brier piyasa</th><th>Ort. w</th><th>Bahis</th><th>ROI</th></tr></thead>
<tbody>{season_rows}</tbody></table></section>
{phase2_html}
<footer>Coded by <a href="https://www.instagram.com/berkindev/" aria-label="berkindev Instagram">@berkindev</a></footer>
</main></body></html>
"""
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(page, encoding="utf-8")
    return REPORT
