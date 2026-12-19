# Kod incelemeleri

Her inceleme ayrı bir dosyadır ve sonradan değiştirilmez. Dosya adı `YYYY-AA-GG-<kısa commit>.md` biçimindedir. Güncel durum yalnızca bu sayfada tutulur.

## İncelemeler

| Tarih | Commit | Karar | Rapor |
| --- | --- | --- | --- |
| 2026-12-19 | `1dcb19f` | Koşullu hazır | [Rapor](2026-12-19-1dcb19f.md) |

## Bulgu takibi

| No | Önem | Bulgu | İlk görüldüğü | Durum |
| --- | --- | --- | --- | --- |
| B01 | Yüksek | Codex sandbox'ında, git deposunda `start` çalışmıyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B02 | Yüksek | Kaybolan tek üye odayı bitirilemez yapıyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B03 | Orta | Karma ekipte katılım süresi oda açılırken başlıyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B04 | Orta | Sonradan düzenlenen teslim dosyası odayı kilitliyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B05 | Orta | `~/.claude` symlink ise kurulum duruyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B06 | Orta | Otomatik üyede soru, teslimi bozabiliyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B07 | Düşük | Kesilen `wait` sağlayıcı sürecini yaşatıyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B08 | Düşük | Mevcut üyenin `join` hatası yanıltıcı | `1dcb19f` | Düzeltildi (`de24081`) |
| B09 | Düşük | `wait` çıktısında eylem en sonda | `1dcb19f` | Düzeltildi (`de24081`) |
| B10 | Düşük | Bozuk Unicode yanıtı `wait` komutunu çökertiyor | `1dcb19f` | Düzeltildi (`de24081`) |
| B11 | Düşük | Python 3.11'de `--as` sırası | `1dcb19f` | Düzeltildi (`de24081`) |

## Düzeltme doğrulaması · `de24081`

B01–B11 özgün sürümde yeniden üretildi. Düzeltmelerden sonra Python 3.11.14, 3.13.9 ve 3.14.7 üzerinde 72 test geçti. Codex `workspace-write` sandbox'ında Git deposuna oda açıldı ve `.git` değişmedi. Kurulu CLI ile yapılan denemede iki onay ve bir eksik üyeyle rapor oluşturuldu. SIGTERM ve SIGHUP sonrasında sahte sağlayıcı kapandı.

İlk raporun “Koşullu hazır” kararı incelenen sürüme aittir. Üç gerçek sağlayıcının aynı odada birlikte çalışması ve Linux bu doğrulamanın dışındadır.

## Yeni inceleme eklerken

1. İlk değerlendirmeyi bu klasörü okumadan yapın. Önceki bulgular bağımsızlığı bozar.
2. Ardından takip tablosuyla karşılaştırın. Aynı sorun için mevcut numarayı kullanın, yeni soruna sıradaki numarayı verin. Numaralar yeniden kullanılmaz.
3. Açık bulguları yeni commit'te yeniden deneyin. Durumu `Açık`, `Düzeltildi (<commit>)` veya `Kabul edildi (gerekçe)` olarak yazın.
4. Raporu ekleyin ve iki tabloyu güncelleyin.
