# Faz 2a — Veri kaynağı araştırması

Tarih: 13 Aralık 2026 · Durum: **onaylandı** (kararlar en altta)

Amaç: Süper Lig için 2019/20'den beri geçmişi olan, ücretsiz ve kullanım şartlarına uygun kaynaklar bulmak. Aranan veriler: xG/şut, ilk 11'ler, eksik oyuncular, oyuncu değerleri, fikstür yoğunluğu ve oran hareketi.

## Nasıl test edildi

- **Türkiye'den erişim:** bu Mac'ten `curl` ile denendi. Buradaki Claude Code sandbox'ı bazı alan adlarını kendisi engelliyor. Bu yüzden buradan gelen "000" sonucu, sitenin Türkiye'de engelli olduğunu kanıtlamaz; tabloda "belirsiz" diye işaretledim.
- **GitHub Actions'tan erişim:** özel `iddaa-model-data` reposuna `probe.yml` workflow'u eklendi. Workflow her siteden robots.txt, kullanım şartları ve örnek bir sayfa çekti; istekler arasında 2 saniye beklendi. Ham yanıtlar repodaki `probe/pages/` klasöründe, özet `probe/status.txt` ve `probe/tmd_coverage.txt` dosyalarında.
- transfermarkt-datasets kapsamı Actions'ta pandas ile sayıldı (aşağıdaki sayılar oradan).

## Özet tablo

| Kaynak | Veri | Kapsam | TR'den | Actions'tan | Şartlar / robots | Maç öncesi bilinir mi | Karar |
|---|---|---|---|---|---|---|---|
| **football-data.co.uk** (mevcut) | Şut, isabetli şut (HS/AS/HST/AST); kapanış öncesi ve kapanış oranları | 2019/20–2025/26, tüm sezonlar | ❌ ISP seviyesinde engelli (faz 1'de doğrulandı) | ✅ | Ücretsiz indirme için sunuluyor | Şut: yalnızca maç sonrası, bu yüzden sadece geçmiş maçlardan as-of hesaplanır. Oranlar: evet | ✅ **Kullan** |
| **transfermarkt-datasets** (GitHub `dcaribou`, CC0, Cloudflare R2'de barınıyor, giriş yok) | İlk 11 + yedekler, dakikalar, kart/gol/değişiklik olayları, oyuncu piyasa değerleri, Avrupa kupası maçları | TR1 2012/13–2025/26; kadrolar 2019–2025'te hükmen olmayan maçların tamamında (2025/26: 305/306) | ✅ (R2 200) | ✅ | Repo CC0. Veri aslen Transfermarkt'tan; TM telif iddia ediyor (aşağıya bak) | Değerler ve kartlar: evet. İlk 11: ~60 dk önce açıklanır; kapanıştan önce, kapanış öncesi oran anından SONRA | ✅ **Kullan** (çekinceli) |
| FBref (Opta xG) | xG, şut | Süper Lig xG kapsamı doğrulanamadı | belirsiz | ❌ 403 (Cloudflare "Just a moment…") | Sports-Reference şartları yazılı izin olmadan otomatik erişimi yasaklıyor; dakikada 10 istek üstü 1 gün ban | Maç sonrası | ❌ |
| FotMob | xG, kadro, eksikler | — | belirsiz | ✅ 200 | `tos.txt`: "scraping… without the express written consent of FotMob is strictly prohibited"; robots `/api/*` kapalı | Kısmen | ❌ Şartlar yasaklıyor |
| SofaScore | xG, kadro, eksikler | — | belirsiz | ❌ 403 (robots.txt dahil) | Şartlar okunamadı (403) | Kısmen | ❌ Erişilemiyor |
| Understat | xG | Yalnızca 6 lig (EPL, La Liga, Bundesliga, Serie A, Ligue 1, RFPL); **Süper Lig yok** | ✅ | ✅ | — | — | ❌ Kapsam yok |
| Transfermarkt (doğrudan) | Sakatlık/ceza geçmişi, değerler | Geniş | belirsiz | ❌ 403 (şartlar ve sakatlık sayfası) | robots.txt'te `License: license.xml` ve uzun bir bot engel listesi var; TM 2018'de kazımaya karşı olduğunu açıklamış | Sakatlık listesi: tarihli değil | ❌ Kazıma yapma |
| TFF.org.tr (resmî) | Fikstür (Türkiye Kupası dahil), kadro, kart | Uzun geçmiş | ✅ (robots 404) | ✅ 200 | robots.txt yok; kullanım şartları **okunmadı** | Fikstür: evet | ⚪ Bu fazda kullanılmıyor (karar 4) |
| ClubElo | Elo puanları, maç tarihleri | Geniş | belirsiz | site ✅, API (`api.clubelo.com`) ❌ | — | Evet | ⚪ İstenen listede yok |
| Mackolik | Kadro, sakat/cezalı | Geçmiş belirsiz | ✅ | — | robots: `/api/` kapalı ve `anthropic-ai` için tamamen kapalı | — | ❌ |
| worldfootball.net | Fikstür, kupa maçları | Geniş | ✅ | — | robots: ClaudeBot/anthropic-ai kapalı, `ai-train=no` | Evet | ❌ AI ajanına kapalı |
| openfootball (GitHub) | Şampiyonlar Ligi fikstürü | Sınırlı | ✅ | ✅ | Kamu malı | Evet | ⚪ transfermarkt-datasets'le zaten karşılanıyor |

## Grup grup bulgular

### (a) xG / şut — ücretsiz ve izinli bir xG kaynağı yok
- Süper Lig'i kapsayan xG kaynakları (FBref/Opta, FotMob, SofaScore) ya şartlarıyla kazımayı yasaklıyor ya da Actions'tan erişilemiyor. Understat Süper Lig'i kapsamıyor.
- **Karar: xG yerine şut tabanlı bir vekil.** football-data CSV'lerinde zaten olan maç başı şut ve isabetli şut sayılarıyla (HS/AS/HST/AST) zaman ağırlıklı "şut üretme / şut yeme" güçleri hesaplanır. Bu, gerçek xG'den kaba bir ölçü; raporda böyle anılır.

### (b) Eksik oyuncu etkisi — tarihli sakatlık listesi yok, vekil kullanılıyor
transfermarkt-datasets'te sakatlık tablosu yok. Kullanılacak iki ölçü:
1. **Kadro dışı kalan "düzenli" oyuncular** (`game_lineups` + `appearances`): son N lig maçında dakika payı yüksek olup o maçın 18'inde olmayan oyuncuların piyasa değeri ve dakika payı toplamı. Sakatlık, ceza ve rotasyonu birlikte yakalar. Kadrolar maçtan yaklaşık 60 dakika önce açıklanır, yani **kapanıştan önce ama kapanış öncesi oran anından sonra** bilinir. Bu yüzden **yalnızca M1'de** kullanılır.
2. **Kartlardan öngörülen cezalar** (`game_events` kartları, sarı kartlar kümülatif numaralı geliyor: "4. Yellow card"): önceki maçta kırmızı kart görenler ve sarı kart limitine ulaşanlar. Bu bilgi bir sonraki maçtan günler önce bilinir, M1 ve M2'de kullanılabilir.
- **Oyuncu değerleri:** `player_valuations` (son kayıt 12 Haziran 2026). Her maç için o tarihten önceki son değer kullanılır (as-of).

### (c) Dinlenme ve fikstür yoğunluğu
- Lig maçları football-data'dan, Avrupa maçları (CL, CLQ, EL, ELQ, UCOL, ECLQ, USC) transfermarkt-datasets'ten geliyor. Türk takımlarının Avrupa maçı sayısı sezona göre 18–56.
- **Bilinen sınır (karar 4):** Türkiye Kupası ve Süper Kupa hesaba katılmıyor; kupa maçları yoğunluk hesabında görünmüyor.

### (d) Açılış → kapanış oran hareketi — zamanlama sorunu
- football-data'nın kendi notlarına göre `PSH/PSD/PSA` gerçek açılış oranı **değil**, "pre-closing" bir ara görüntü (genellikle maçtan 1–3 gün önce alınıyor). Kapanış oranı `PSCH…`. Elimizde yalnızca bu iki an var. Bu belgede ve raporda "açılış" kelimesi bu ara görüntü anlamında kullanılıyor.
- Hareketi (kapanış − ara görüntü) hesaplamak için kapanış oranını bilmek gerekiyor. Bu yüzden hareket, kapanıştan önce yapılan bir tahminde kullanılamaz; kullanılırsa sızıntı olur.
- **Karar 3:** (d) tahmin özelliği olarak kullanılmıyor. Yalnızca "kapanış anında hareket bilgisi kapanış piyasasını geçiriyor mu" deneyi olarak raporlanıyor.
- 2025/26'da Pinnacle oranları eksik (174/306). O sezonda hem ara görüntü hem kapanış için piyasa ortalamasına düşülüyor.

## Zamanlama özeti (as-of kuralı)

| Özellik | Bilindiği an | M2'de (ara görüntü anı) | M1'de (başlama anı) |
|---|---|---|---|
| Şut tabanlı güç (yalnızca geçmiş maçlar) | Önceki maçtan sonra | ✅ | ✅ |
| Kart kaynaklı öngörülen cezalar | Önceki maçtan sonra | ✅ | ✅ |
| Oyuncu değerleri (son kayıt < maç tarihi) | Değerleme tarihi | ✅ | ✅ |
| Dinlenme günü, Avrupa yoğunluğu | Fikstür önceden belli | ✅ | ✅ |
| Kadro dışı düzenli oyuncular | Başlamadan ~60 dk önce | ❌ | ✅ |
| Oran hareketi | Kapanış | ❌ | ❌ (yalnızca kapanış anı deneyi) |

## Kullanılan kaynak seti

- ✅ **football-data.co.uk:** şutlar ve oranlar (mevcut veri, yeni istek yok).
- ✅ **transfermarkt-datasets:** R2 üzerinden 6 dosya (`games`, `game_lineups`, `game_events`, `appearances`, `player_valuations`, `clubs`). R2 bu Mac'ten doğrudan erişilebildiği için GitHub'a hiç uğramadan, istekler arasında 2 sn beklenerek indirildi ve `data/raw/transfermarkt/` altında önbelleğe alındı (dosya varsa tekrar çekilmez). Ham veri hiçbir repoya konmadı (karar 2).
- ❌ FBref, FotMob, SofaScore, Understat, Transfermarkt (doğrudan), Mackolik, worldfootball.net, TFF (bu faz).

Yeni paket gerekmiyor: `.csv.gz` dosyalarını pandas zaten okuyor.

## Çekinceler

- **transfermarkt-datasets'in hukuki durumu:** Repo CC0 lisanslı, ama veri Transfermarkt'tan kazınmış. Transfermarkt veriler üzerinde telif iddia ediyor ve kazımaya karşı. Biz Transfermarkt'a istek atmıyoruz; herkese açık bir veri setini yalnızca kişisel araştırmada kullanıyoruz ve yeniden yayınlamıyoruz.
- **Bakım:** Veri setinin güncellenmesi Temmuz 2026'da durdu (`games` en son 6 Temmuz 2026, değerler en son 12 Haziran 2026). Değerlendirme aralığımızı (2025/26 sonuna kadar) kapsıyor, 2026/27'yi kapsamıyor.
- **Takım eşleme:** transfermarkt kulüp adları football-data adlarıyla elle eşlenir (~31 takım).

## Kararlar (13 Aralık 2026, Berkin)

1. xG yerine HS/HST'den türetilen şut tabanlı ölçü: **evet**.
2. transfermarkt-datasets: **evet**, yalnızca kişisel araştırma için. Veri hiçbir yerde yeniden yayınlanmaz, repoya ham haliyle konmaz; `iddaa-model-data` private kalır.
3. Oran hareketi tahmin özelliği olarak **kullanılmaz**; yalnızca kapanış anı deneyi olarak raporlanır.
4. Türkiye Kupası şimdilik **yok sayılır**; fikstür yoğunluğu lig + Avrupa maçlarından hesaplanır ve bu, raporda bilinen sınır olarak yazılır.
5. Kadrolar M2'de kullanılmaz, yalnızca M1'de kullanılır.
