# Kasa neden kazanır?

### Basit bir istatistik modeli bahis oranlarını geçebilir mi?

📄 Sunum: [docs/kasa-neden-kazanir.pdf](docs/kasa-neden-kazanir.pdf)

Türkiye Süper Lig'i üzerinde dürüst bir veri bilimi deneyi. **Para kazanmak amaçlanmadı**: hiçbir bahis sitesine bağlanılmadı, hesap açılmadı, para yatırılmadı. Bütün "bahisler" sanal ve geriye dönük. Soru tek: model mi daha isabetli, piyasa mı?

**Kısa cevap: piyasa.** Üç aşamada denedim, hiçbirinde kapanış oranlarını geçemedim.

| Aşama | Ne denendi | Log loss (model / kapanış piyasası) | Sonuç |
|---|---|---|---|
| Faz 1 | Zaman ağırlıklı Dixon-Coles | 1,0104 / 0,9695 | Açık ara kötü; sanal ROI −%13,5 |
| Faz 2a | Şut, eksik oyuncu, dinlenme günü; piyasa çapalı model | 0,9733 / 0,9698 | Fark kapanmadı; Pinnacle'a karşı CLV +%2,02 |
| Faz 2b | Aynı fikir, erişilebilen oranlarla (piyasa ortalaması) | 0,9717 / 0,9713 | CLV +%0,98 [−%0,38, +%2,29]: avantaj yok |

---

## 1. Soru

Futbolda bahis oranları aslında bir tahmindir: bahisçi her sonuca bir olasılık biçer ve üstüne kendi payını ekler. Bu deney şunu ölçüyor: maç sonuçlarından öğrenen basit bir istatistik modeli, piyasanın biçtiği olasılıklardan daha isabetli olabilir mi?

"İsabet" iki şekilde ölçüldü:
- **Log loss ve Brier skoru:** Gerçekleşen sonuca ne kadar olasılık verildiğine bakar. Düşük olan daha iyi.
- **Sanal bahis ve CLV:** Model "bu oran fazla yüksek" dediğinde 1 birim sanal bahis. CLV (closing line value), alınan oranın kapanış oranından ne kadar iyi olduğudur. Piyasayı gerçekten yenen biri, uzun vadede kapanıştan daha iyi oran alır.

## 2. Oranlar nasıl çalışır: olasılık + marj

Bir maç için 1-X-2 oranları **2,10 / 3,20 / 3,40** olsun. Her oranın tersi, ima edilen olasılıktır:

| Sonuç | Oran | 1 / oran |
|---|---|---|
| Ev sahibi (1) | 2,10 | %47,6 |
| Beraberlik (X) | 3,20 | %31,3 |
| Deplasman (2) | 3,40 | %29,4 |
| **Toplam** | | **%108,3** |

Olasılıkların toplamı %100 değil **%108,3**. Aradaki %8,3 bahisçinin marjı, yani kasanın payı. Adil olasılığı bulmak için her biri toplama bölünür (orantılı normalizasyon): %44,0 / %28,9 / %27,2. Bu projede "piyasa ihtimali" hep bu marjsız olasılık.

Marj bahisçiye göre değişir. Pinnacle gibi düşük marjlı bahisçilerde %2–4 civarında; bu veri setinde Pinnacle kapanışlarının ortalama marjı %3,3, piyasa ortalaması kapanışlarınınki %6,5. Marj ne kadar yüksekse, sanal bahiste kâr etmek için model o kadar isabetli olmalı.

## 3. Faz 1 — Dixon-Coles

**Veri.** [football-data.co.uk](https://www.football-data.co.uk) Süper Lig dosyaları: 2019/20–2025/26, 7 sezon, 2.476 maç. Her maç için skor, şutlar ve birçok bahisçinin açılış ve kapanış oranları var. Kapanış oranı olarak öncelik Pinnacle, yoksa piyasa ortalaması.
- 2022/23'te depremden sonra hükmen tescil edilen 29 maç gerçek maç olmadığı için çıkarıldı.

**Model.** Dixon-Coles (1997):
- Her takımın bir hücum ve bir savunma gücü var, artı iç saha avantajı. Goller Poisson dağılımıyla modelleniyor; 0-0, 1-0, 0-1, 1-1 gibi düşük skorlar için küçük bir düzeltme uygulanıyor.
- Eski maçların ağırlığı üstel olarak azalıyor (yarı ömür 180 gün).
- Skor matrisinden 1-X-2 olasılıkları çıkıyor.

**Walk-forward test.**
- Maçlar haftalara bölündü. Her hafta model **yalnızca o haftadan önce oynanmış maçlarla** sıfırdan eğitildi, sonra o haftanın maçları tahmin edildi.
- İlk sezon yalnızca ısınma. Değerlendirmeye 2.141 maç girdi.

**Sonuç.**

| | Log loss | Brier |
|---|---|---|
| Dixon-Coles | 1,0104 | 0,5992 |
| Kapanış piyasası (marjsız) | **0,9695** | **0,5759** |

- Model altı sezonun hiçbirinde piyasayı geçemedi.
- Sanal bahiste en iyi eşik (model olasılığı × oran > 1,02) **ROI −%13,5** verdi; %95 güven aralığı [−%19,5, −%7,4], yani açık zarar.
- Model ile piyasanın karışımı da piyasayı geçmedi: yalnızca geçmiş veriyle seçilen karışım ağırlığı neredeyse her hafta 0'a gitti.

![Faz 1 kalibrasyon](docs/img/faz1-kalibrasyon.png)
![Faz 1 kümülatif sanal kâr/zarar](docs/img/faz1-kar-zarar.png)

## 4. Faz 2a — Yeni bilgi eklemek

Faz 1'deki model yalnızca skorları görüyordu. Piyasa ise kadroları, sakatlıkları ve yorgunluğu da fiyatlıyor. Faz 2a'da modele maç öncesi bilinen yeni bilgiler eklendi. Hangi kaynağın neden seçildiği `docs/data-sources.md` dosyasında.

**Özellikler.** Hepsi maç başlamadan önce bilinen bilgiyle hesaplandı.
- **(a) Şut tabanlı güç.** Süper Lig için ücretsiz ve kullanımına izin verilen bir xG kaynağı bulunamadı; FBref, FotMob ve SofaScore'un kullanım şartları kazımayı yasaklıyor ya da erişim engelli, Understat bu ligi kapsamıyor. Bunun yerine geçmiş maçlardaki şut ve isabetli şut sayılarından zaman ağırlıklı "şut üretme / şut yeme" gücü hesaplandı.
- **(b) Eksik oyuncu.** Kaynak: [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) (CC0).
  - Önceki maçlarda görülen kartlardan öngörülen cezalılar. Kural (4., 8. ve 12. sarı kart, kırmızı kart, ikinci sarı) veride de doğrulandı.
  - Açıklanan maç kadrosunda olmayan "düzenli" oyuncuların dakika ve piyasa değeri payı. Kadrolar maçtan yaklaşık 60 dakika önce açıklandığı için bu özellik yalnızca M1'de kullanıldı.
- **(c) Dinlenme ve yoğunluk.** Son maçtan bu yana geçen gün, son 14 gündeki maç sayısı ve bir sonraki maça kalan gün. Lig ve Avrupa maçları dahil.

**İki model.** İkisi de "çapalı" çok sınıflı lojistik regresyon: bir başlangıç olasılığını alıp özelliklerle düzeltir. Az veri olduğunda başlangıç olasılığına geri döner.
- **M1:** Başlangıç olasılığı Faz 1 Dixon-Coles. Piyasadan tamamen bağımsız.
- **M2:** Başlangıç olasılığı **açılış piyasası**. Amaç, açılış oranının yanlış fiyatladığı maçları bulmak.

**Sonuç.** Ortak örneklem: 2.134 maç. Köşeli parantezler maç bazında eşleştirilmiş bootstrap ile hesaplanan %95 güven aralığı; negatif fark modelin daha iyi olduğu anlamına geliyor.

| | Log loss | Fark · kapanış |
|---|---|---|
| Faz 1 Dixon-Coles | 1,0109 | +0,0411 [+0,0272, +0,0537] |
| M1 (Dixon-Coles + özellikler) | 0,9976 | +0,0277 [+0,0184, +0,0378] |
| M2 (açılış çapalı) | 0,9733 | +0,0035 [−0,0018, +0,0090] |
| Açılış piyasası | 0,9743 | +0,0045 [+0,0004, +0,0082] |
| Kapanış piyasası | **0,9698** | — |

- **M1 Faz 1'e göre belirgin iyileşti**, ama kapanış piyasasından hâlâ açık ara kötü.
- **M2 açılış piyasasından ayırt edilemiyor:** fark −0,0010 [−0,0052, +0,0032].

**Ablation.** Bir grup çıkarılınca log loss ne kadar değişiyor? Pozitif değer, grubun yardımcı olduğu anlamına geliyor.

| Çıkarılan grup | M1 | M2 |
|---|---|---|
| (a) şutlar | **+0,0161** | −0,0002 |
| (b) eksik oyuncu | +0,0019 | −0,0001 |
| (c) dinlenme/yoğunluk | −0,0019 | −0,0016 |
| hepsi | +0,0157 | −0,0022 |

- M1'deki iyileşmenin neredeyse tamamı şut verisinden geliyor.
- M2'de ise özellikleri tamamen çıkarmak sonucu **iyileştiriyor**. Yani yeni bilgi piyasa çapalı modele bir şey katmadı. Küçük kazancın kaynağı açılış oranlarının yeniden kalibrasyonu.

**İlginç bulgu: Pinnacle'a karşı CLV +%2,02.**
- M2, açılış oranlarında en iyi eşikte (0,05) 764 sanal bahis seçti. Bu oranlar kapanışa doğru düştü: **CLV +%2,02 [+%1,29, +%2,70]**.
- Faz 1 modeli aynı kuralla oynatıldığında CLV ≈ 0 çıktığı için bu tamamen bir seçim mekaniği değil.
- Ama ROI −%4,8 [−%15,6, +%6,3]: pozitif CLV kâra dönüşmedi.

Ayrıca açılıştan kapanışa oran hareketinin bilgi taşıyıp taşımadığına bakıldı. Bu bilgi kapanış anında kapanış piyasasına eklendiğinde onu anlamlı biçimde geçirmedi: −0,0019 [−0,0053, +0,0017].

![Faz 2 kalibrasyon](docs/img/faz2-kalibrasyon.png)
![Faz 2 kümülatif sanal kâr/zarar](docs/img/faz2-kar-zarar.png)

## 5. Faz 2b — Kontrol: erişilebilen oranlarla

Faz 2a'daki CLV, Pinnacle oranlarına karşı ölçülmüştü. İleriye dönük test için kullanılabilecek güncel oran dosyasında (football-data `fixtures.csv`) Pinnacle yok, yalnızca piyasa ortalaması var. Türk bahis sitesi Nesine'nin oranları ise sitenin kendi veri servislerinden geliyor ve robots.txt bu servisleri botlara kapatıyor. Bu yüzden Nesine'ye hiç istek atılmadı (ayrıntılar `docs/nesine.md` dosyasında).

Kontrol için özelliksiz M2, **piyasa ortalamasının** açılış oranlarıyla aynı walk-forward düzeninde yeniden eğitildi.

| | Log loss |
|---|---|
| M2 (piyasa ortalaması) | 0,9717 |
| Piyasa ortalaması · açılış | 0,9757 |
| Piyasa ortalaması · kapanış | **0,9713** |

- En iyi eşikte (0,02) 166 sanal bahis çıktı. ROI −%4,10 [−%20,10, +%14,96].
- **CLV +%0,98 [−%0,38, +%2,29]**, yani sıfırı içeriyor.
- Pinnacle'a karşı görünen avantaj, erişilebilen oranlarda kayboldu. Bu yüzden ileriye dönük tarayıcı kurulmadı.

## 6. Neden olmuyor?

- **Bilgi zaten fiyatta.** Modelin gördüğü her şey (skorlar, şutlar, kadrolar, fikstür) herkese açık. Piyasa da bu bilgileri görüyor ve onlarla birlikte çok daha fazlasını fiyatlıyor.
- **Kapanış oranı neredeyse her şeyi biliyor.** Kapanış oranı, maça kadar gelen bütün bilgilerin ve büyük paranın son toplamı. Bu deneyde de en isabetli tahminci her aşamada kapanış piyasasıydı. Açılış oranı daha kolay bir hedef, ama yine de piyasanın kendisi.
- **Marj.** İsabette eşit olmak bile yetmez, marjı da aşmak gerekir. Piyasa ortalamasının ~%6,5’lik marjı, küçük bir isabet avantajını tamamen yutar.
- **Türkiye'den erişilebilen keskin oran yok.** Düşük marjlı ve hızlı tepki veren bahisçiler Türkiye'de yasal değil; football-data.co.uk bile Türkiye'deki bağlantıdan açılmadı (veri GitHub Actions ile çekildi). Erişilebilen oranlar hem daha yüksek marjlı hem daha geç tepki veriyor.

## 7. Ne olsaydı belki olurdu?

| Fikir | Neden işe yarayabilir | Pratik sınır |
|---|---|---|
| Daha az verimli ligler / pazarlar (alt ligler, korner, kart pazarları) | Az para ve az ilgi, daha yavaş ve hatalı fiyat | Veri azalır, marj ve limitler büyür; doğrulamak için de daha çok veri gerekir |
| Erken oranlara hızlı erişim | Fiyat hataları açılışta en büyük, kapanışa doğru kapanıyor (Faz 2a'daki CLV bunu ima ediyor) | Gerçek zamanlı oran akışı genelde ücretli; erken oranlarda limitler düşük |
| Ücretli olay verisi (gerçek xG, pres, şut kalitesi) | Şut sayısı xG'nin kaba bir vekili; şut grubu M1'e en çok katkı yapan grup oldu | Pahalı; üstelik piyasa da bu veriyi kullanıyor |
| Kadro açıklandığı anda tepki | İlk 11, maçtan ~60 dk önce gelen en büyük bilgi | Saniyeler içinde fiyata yansıyor; otomasyon gerekir, ve bu deneyin kapsamı dışında |

Hepsinin ortak noktası: avantaj, ya başkalarının bakmadığı yerde ya da başkalarından önce davranabilmekte. İkisi de bir hobi projesinin pratik sınırlarının ötesinde.

## 8. Dürüst notlar

- **Seçim yanlılığı.**
  - Sanal bahisteki "en iyi eşik", sonuçlar görüldükten sonra seçildi; bu yüzden bildirilen ROI iyimser.
  - Faz 2b'de test edilen "özelliksiz M2" de Faz 2a sonuçlarına bakılarak seçildi. Faz 2b kontrolü tam da bu yüzden yapıldı ve avantaj orada kayboldu.
- **Sızıntı korumaları.** Gelecekten bilgi sızmadığı testlerle kanıtlandı (`tests/`, 14 test).
  - Faz 1 testleri: her eğitim setinde yalnızca geçmiş maçların olduğunu ve sonraki skorlar değişince önceki tahminlerin bit bit aynı kaldığını doğruluyor.
  - Faz 2 testleri: bir tarihten sonraki bütün verileri (dakika, kadro, kart, değerleme, şut) değiştirip önceki maçların özelliklerinin değişmediğini; bir maçın kendi kadrosu ve şutlarının piyasa çapalı modelin özelliklerine girmediğini doğruluyor.
  - **Kasıtlı sızıntı testi:** Faz 2'de koda bilerek 3 sızıntı eklendi: şut ortalamasına maç gününü katmak, düzenli oyuncu hesabına maçın kendisini katmak ve aynı günkü piyasa değerini kullanmak. İlk denemede biri yakalanmadı; bunu yakalayan yeni bir test eklendi ve sonunda üçü de yakalandı. Faz 1'de de bir haftalık kasıtlı sızıntı 3 test tarafından yakalandı.
- **Bilinen sınırlar.**
  - Gerçek xG ve tarihli sakatlık listesi yok.
  - Türkiye Kupası maçları fikstür yoğunluğuna dahil değil.
  - football-data'nın "açılış" oranı gerçek açılış değil; maçtan 1–3 gün önce alınmış bir görüntü.
  - Lige yeni çıkan takımlar ilk maçlarında lig ortalaması kabul ediliyor.
  - Yarı ömür (180 gün) ve ceza parametresi (λ = 10) önceden sabitlendi, ayarlanmadı.
  - 2025/26'da Pinnacle oranlarının yarısından fazlası eksik; o maçlarda piyasa ortalaması kullanıldı.
  - Bootstrap, aynı maçtaki birden fazla bahsi bağımsız sayıyor.
  - transfermarkt-datasets Temmuz 2026'da güncellenmeyi bıraktı.

## 9. Nasıl çalıştırılır

Python 3.11+ ve proje içi bir sanal ortam gerekir. Kütüphaneler: pandas, numpy, scipy, pyarrow, matplotlib, pytest.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**Veri repoda yok.** football-data.co.uk ve transfermarkt verisi yeniden yayınlanmıyor; her kullanıcı kendisi çekmeli:

1. **football-data.co.uk** → `data/raw/T1_{1920,2021,2122,2223,2324,2425,2526}.csv`. Site Türkiye'den açılmadığı için dosyalar özel bir GitHub reposunda Actions ile indirildi; örnek workflow'lar `workflows/` klasöründe:
   - `fetch.yml`: sezon dosyalarını indirir.
   - `fetch-current.yml`: yaklaşan maçlar dosyasını indirir.

   Siteye doğrudan erişebiliyorsan şu yeterli:
   ```bash
   for s in 1920 2021 2122 2223 2324 2425 2526; do
     curl -sSL -o data/raw/T1_$s.csv https://football-data.co.uk/mmz4281/$s/T1.csv; sleep 2
   done
   ```
2. **transfermarkt-datasets** → `data/raw/transfermarkt/` (`games`, `game_lineups`, `game_events`, `appearances`, `player_valuations`, `clubs`; `.csv.gz`). İndirme bağlantıları [projenin README'sinde](https://github.com/dcaribou/transfermarkt-datasets). Veri yalnızca kişisel araştırma için kullanıldı.

**Tek komut:**

```bash
.venv/bin/python -m src.run_all     # veri → Faz 1 → Faz 2a → Faz 2b kontrolü → reports/index.html
.venv/bin/python -m pytest          # 14 test (sızıntı testleri dahil)
.venv/bin/python -m src.figures     # README grafiklerini docs/img/ altına yeniden üretir
```

## 10. Proje yapısı

```
src/
  data.py        ham CSV → temiz maç tablosu (kolon eşleme, takım adları, hükmen maçlar)
  market.py      oran → marjsız piyasa olasılığı + marj
  model.py       zaman ağırlıklı Dixon-Coles (analitik gradyan)
  backtest.py    haftalık walk-forward + yalnızca geçmişle seçilen karışım
  evaluate.py    log loss, Brier, kalibrasyon, sanal bahis, CLV, bootstrap
  features.py    Faz 2 özellikleri (şut, eksik oyuncu, dinlenme), hepsi maç öncesi bilinen bilgiyle
  stack.py       çapalı çok sınıflı lojistik + walk-forward
  phase2.py      M1, M2, ablation, oran hareketi deneyi
  avg_check.py   Faz 2b: piyasa ortalamasıyla kontrol
  report.py      reports/index.html (tek dosyalık pano)
  figures.py     README grafikleri (PNG)
  run_all.py     hepsini sırayla çalıştırır
tests/           sızıntı testleri ve birim testleri
docs/            veri kaynağı araştırması, Nesine notları, görseller
workflows/       veri çekme için örnek GitHub Actions workflow'ları
reports/         index.html (sonuç panosu)
```

## 11. Lisans

Kod **MIT** lisansıyla (`LICENSE`). Lisans yalnızca bu repodaki kodu kapsar. football-data.co.uk ve transfermarkt-datasets verileri repoda yer almaz ve bu lisansın parçası değildir; kendi şartlarına tabidir.

---

## English summary

**Question:** Can a simple statistical model beat bookmaker odds for the Turkish Süper Lig? This is a data-science experiment, not a betting system: no accounts, no money, all bets are virtual and backtested.

- **Phase 1:** A time-weighted Dixon-Coles model, tested walk-forward week by week on 2,141 matches, scored a log loss of 1.0104 against 0.9695 for the de-margined closing market. Virtual betting returned −13.5% ROI (95% CI −19.5% to −7.4%).
- **Phase 2a:** I added shot-based strength, missing-player effects (from lineups and card suspensions) and rest/fixture congestion.
  - A Dixon-Coles-anchored model improved but still lost clearly to the closing line.
  - A model anchored on opening odds was indistinguishable from the opening market.
  - Against Pinnacle it showed +2.02% CLV (95% CI +1.29% to +2.70%), but this did not turn into profit.
- **Phase 2b (control):** With odds that are actually reachable from Türkiye (the market average), the CLV dropped to +0.98% (95% CI −0.38% to +2.29%). There is no evidence of an edge, so no forward-testing scanner was built.
- **Why it fails:**
  - Public information is already in the price, and the closing line is extremely efficient.
  - Margins eat small edges.
  - Sharp, low-margin odds are not legally accessible from Türkiye.

Leakage was guarded by 14 tests, including deliberately injected leaks that the tests had to catch. Code is MIT-licensed; data is not redistributed.

---

Günün sonunda kasa kazanıyor — ama artık nedenini sayılarla biliyoruz.
