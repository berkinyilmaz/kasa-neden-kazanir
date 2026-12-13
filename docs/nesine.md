# Nesine oranlarını okuma — araştırma

Tarih: 13 Aralık 2026 · Durum: **Kapatıldı.** Karar (Berkin): A seçilmedi; robots.txt kapatmasına uyuluyor, `cdnbulten` dahil Nesine veri adreslerine istek atılmıyor. `data/raw/nesine/` önbelleği silindi. Tarayıcı yalnızca football-data piyasa ortalamasıyla planlandı; o da Avg kontrolünü geçemediği için kurulmadı (bkz. raporda "Avg oranlarla avantaj yok").

Kurallar: Yalnızca salt okuma; istekler arası en az 3 saniye; oturum açmak, kupon oluşturmak ya da bahis oynamak yok. Ham yanıtlar `data/raw/nesine/` altında önbellekte.

## Yapılan istekler (hepsi GET, aralarında ≥3 sn)

| İstek | Sonuç | Önbellek |
|---|---|---|
| `https://www.nesine.com/robots.txt` | 200 | `robots.txt` |
| `https://www.nesine.com/llms.txt` | 200 | `llms.txt` |
| `https://www.nesine.com/iddaa/futbol` | 200, 265 KB | `iddaa_futbol_probe.html` |
| `https://cdnbulten.nesine.com/robots.txt` | 404 (Medianova CDN hata sayfası) | `cdnbulten_robots.txt` |
| `https://bulten.nesine.com/robots.txt` | 404 | `bulten_robots.txt` |
| `https://www.nesine.com/hakkimizda/kullanim-sartlari` | 200, ama metin JavaScript ile yükleniyor | `kullanim_sartlari.html/.txt` |
| `https://www.nesine.com/sozlesme` | 302 → `/uyelik/giris` (**giriş gerekiyor**) | `sozlesme.html` |

## Bulgular

1. **Oranlar HTML'de yok.** `/iddaa/futbol` sayfası maç ve oranları tarayıcıda JavaScript ile şu adreslerden yüklüyor: `bulten.nesine.com/api/bulten…` ve `cdnbulten.nesine.com/api/bulten…`. Oran okumak için bu iki veri adresinden birine istek atmak gerekiyor.
2. **robots.txt veri alt alan adlarını kapatıyor.** `User-agent: *` altında `Disallow: //bulten.nesine.com*`, `//api.nesine.com*`, `//cdnsc.nesine.com*` ve benzeri 20'den fazla alt alan adı var. Biçim standart dışı (alt alan adları www'nin robots.txt'inde yol gibi yazılmış), ama niyet açık: bu servislerin botlarca okunması istenmiyor. **`cdnbulten.nesine.com` listede adıyla geçmiyor**; kendi robots.txt'i de yok (404). Yine de aynı bülten verisinin CDN kopyası.
3. **LLM'lere açık izin var.** robots.txt `ClaudeBot` ve `anthropic-ai` için `Allow: /` diyor. `llms.txt`: "Nesine.com tüm site ve /yardim içeriklerinin büyük dil modelleri (LLM) tarafından taranmasına ve kullanılmasına izin verildiğini belirtir." Bu izin `www.nesine.com` alan adı için yazılmış; bülten API'lerini açıkça kapsamıyor.
4. **Kullanım şartları okunamadı.** `/hakkimizda/kullanim-sartlari` sayfası metni JavaScript ile yüklüyor. Sayfadaki tek ipucu: "kullanım koşullarını içeren Hizmet Sözleşmesi". Bu sözleşme `/sozlesme` adresinde ve **giriş istiyor**. Oturum açmak yasak olduğu için otomatik okumayı yasaklayıp yasaklamadığını doğrulayamadım.

## Sonuç

DUR koşulları açısından durum şöyle:
- Herkese açık sayfa giriş istemiyor ve erişim engelli değil.
- Ama **oranların geldiği servis** (`bulten.nesine.com`) robots.txt'te botlara kapalı.
- Kullanım koşulları **giriş arkasında** olduğu için okunamadı.

Bu belirsizlikte kendi başıma devam etmiyorum. Seçenekler ve kararın aşağıda.

## Seçenekler

| | Yöntem | Artı | Eksi |
|---|---|---|---|
| A | `cdnbulten.nesine.com` JSON uç noktası (sayfanın kendi kullandığı), günde birkaç istek, ≥3 sn | Tam otomatik, en temiz veri | robots.txt'teki `bulten.` kapatmasının ruhuna aykırı olabilir; şartlar okunmadı |
| B | Nesine oranlarını **elle** gir: `data/paper/nesine_manual.csv` (maç, 1, X, 2, gözlem saati) | Hiçbir kural belirsizliği yok | Elle iş; kapanış oranı için maçtan hemen önce bir giriş daha gerekir |
| C | Nesine'ye `destek@nesine.com` adresinden yazılı izin sor, cevap gelene kadar B | En sağlam yol | Bekleme süresi |

Önerim **B**, izin gelirse A.
