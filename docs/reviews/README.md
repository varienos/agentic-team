# Kod incelemeleri

Her inceleme ayrı bir dosyadır ve sonradan değiştirilmez. Dosya adı `YYYY-AA-GG-<kısa commit>.md` biçimindedir. Güncel durum yalnızca bu sayfada tutulur.

## İncelemeler

| Tarih | Commit | Karar | Rapor |
| --- | --- | --- | --- |
| 2026-12-19 | `1dcb19f` | Koşullu hazır | [Rapor](2026-12-19-1dcb19f.md) |

## Bulgu takibi

| No | Önem | Bulgu | İlk görüldüğü | Durum |
| --- | --- | --- | --- | --- |
| B01 | Yüksek | Codex sandbox'ında, git deposunda `start` çalışmıyor | `1dcb19f` | Açık |
| B02 | Yüksek | Kaybolan tek üye odayı bitirilemez yapıyor | `1dcb19f` | Açık |
| B03 | Orta | Karma ekipte katılım süresi oda açılırken başlıyor | `1dcb19f` | Açık |
| B04 | Orta | Sonradan düzenlenen teslim dosyası odayı kilitliyor | `1dcb19f` | Açık |
| B05 | Orta | `~/.claude` symlink ise kurulum duruyor | `1dcb19f` | Açık |
| B06 | Orta | Otomatik üyede soru, teslimi bozabiliyor | `1dcb19f` | Açık |
| B07 | Düşük | Kesilen `wait` sağlayıcı sürecini yaşatıyor | `1dcb19f` | Açık |
| B08 | Düşük | Mevcut üyenin `join` hatası yanıltıcı | `1dcb19f` | Açık |
| B09 | Düşük | `wait` çıktısında eylem en sonda | `1dcb19f` | Açık |
| B10 | Düşük | Bozuk Unicode yanıtı `wait` komutunu çökertiyor | `1dcb19f` | Açık |
| B11 | Düşük | Python 3.11'de `--as` sırası | `1dcb19f` | Açık |

## Yeni inceleme eklerken

1. İlk değerlendirmeyi bu klasörü okumadan yapın. Önceki bulgular bağımsızlığı bozar.
2. Ardından takip tablosuyla karşılaştırın. Aynı sorun için mevcut numarayı kullanın, yeni soruna sıradaki numarayı verin. Numaralar yeniden kullanılmaz.
3. Açık bulguları yeni commit'te yeniden deneyin. Durumu `Açık`, `Düzeltildi (<commit>)` veya `Kabul edildi (gerekçe)` olarak yazın.
4. Raporu ekleyin ve iki tabloyu güncelleyin.
