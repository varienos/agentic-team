# agentic-team v1

- [x] Yerel oda, mesajlaşma ve kalıcı durum
- [x] Öneri, tartışma, oylama, üretim ve doğrulama
- [x] Üç CLI adaptörü ve otomatik katılım
- [x] Ortak skill, kurulum ve belgeler
- [x] Eşzamanlılık, kesinti, karma ekip ve gerçek Codex CLI denemesi
- [ ] Erişim sağlanınca Claude ve Antigravity ile üç sağlayıcıyı aynı canlı odada doğrula

## İnceleme · 19 Aralık 2026

41 çevrimdışı test, Ruff ve paketleme geçti. Kullanıcı düzeyinde CLI ve üç istemci girişi kuruldu. İki skill dosyası doğrulayıcıdan geçti. Gemini TOML ayrıştırıldı. Paketlenmiş ve kurulmuş talimatlar kaynakla karşılaştırıldı.

Canlı örnekte elle yönetilen koordinatör ve otomatik Codex üyesi 15 mesaj gönderdi. İlk taslak 1–1, düzeltilen taslak 2–0 sonuçlandı. Üyeler birbirlerinin teslimini inceledi. Odadan bağımsız doğrulamada üretilen 11 assert geçti. Yeni bir Codex oturumunda skill üzerinden durum sorgusu da doğrulandı.

Claude Code oturumunun süresi dolmuştu. Gemini CLI mevcut hesap veya proje yapılandırmasıyla isteği reddetti. Hesap ve güven ayarları değiştirilmedi. Üç farklı sağlayıcının birlikte çalışması sahte CLI süreçleriyle doğrulandı.

## Kendi incelemem · 19 Aralık 2026

- [x] Kayıtlı mesajları ve oyları yeniden okurken protokolü doğrula.
- [x] Eski teslim ile kesilen rapor yazımını güvenli biçimde ele al.
- [x] Standart girdide sınırı aşan metni kırpmadan reddet.
- [x] Regresyon testleri, dağıtım paketi ve kurulu komutu denetle.

İlk 41 test geçerken kayıtlı oy, teslim, kesinti ve metin sınırı için eklenen ilk 10 test hatayı gösterdi. Eksik karar ve teslim dosyalarını geri yükleme testiyle birlikte 52 test geçti. Ruff, paketleme ve skill doğrulaması başarılı.

Kurulu sürümle önceki deneme odasının geçici kopyasında rapor yeniden oluşturuldu. 15 mesaj, oylar ve raporun içeriği korundu. Geçersiz oy ve uzun görev, CLI tarafından 1 çıkış koduyla reddedildi. Bu incelemede canlı model çağrısı yapılmadı.

## Bağımsız inceleme düzeltmeleri

- [x] B01, B03, B05, B08, B09, B10 ve B11 için kurulum ve CLI uyumluluğu
- [x] B02, B04 ve B06 için eksik üye, teslim ve soru akışları
- [x] B07 için kesilen sağlayıcı çağrısının kapanması
- [x] Python sürümleri, gerçek sandbox, paket ve kurulu CLI doğrulaması

B01–B11 özgün sürümde yeniden üretildi. Python 3.11.14, 3.13.9 ve 3.14.7 üzerinde 72 test geçti. Ruff, paketleme ve skill doğrulaması başarılı. Codex workspace sandbox içinde Git deposunda oda açıldı. Git durumu temiz kaldı.

Kurulu CLI ile geçici bir projede üç üyeden ikisi onay verdi. Eksik üye gerekçesiyle kayda geçti. Yerel teslim düzenlemesi korundu ve oda tamamlandı. SIGTERM ve SIGHUP denemelerinde sahte sağlayıcı kapandı. Ev içi sembolik bağlantı ile kurulum iki kez doğrulandı. Bu denemelerde gerçek sağlayıcı hesabı kullanılmadı.

## Antigravity ve otomatik üye izinleri

- [x] Gemini CLI yerine Antigravity CLI ve Antigravity skill'i
- [x] Codex, Claude ve Antigravity için otomatik üyelikte YOLO, eski odalarda önceki izinler
- [x] Sahte süreçler, paket ve kurulu komutlarla doğrulama

### Doğrulama

Python 3.11.14, 3.13.9 ve 3.14.7 üzerinde 84 test geçti. Ruff, paketleme ve üç kurulu skill doğrulandı. Kurulu komutla her istemci koordinatör olarak denendi. Her odada yalnızca iki otomatik üye `yolo` listesine girdi. `agy` ve `antigravity` aynı üyeyi seçti. Eski Gemini CLI komutu yedeklendi.

Antigravity ve Codex ayrı geçici dizinlerde onay beklemeden birer dosya oluşturdu. Dosya içerikleri doğrulandı. Claude Code oturumu süresi dolduğu için canlı üçlü çalışma doğrulanamadı. Ortak karar ve teslim akışı sahte CLI süreçleriyle geçti.

## Prepare the repository for its first remote

- [x] Review tracked files, history, packaging and user-facing behavior.
- [x] Write an English quick start, protocol and contributor guidance.
- [x] Add repository hygiene rules and repeatable offline checks for the CLI and packaged skill.
- [x] Verify a clean checkout and record the results before any remote is configured.

### Review and verification

B12–B14 are documented in the [review register](../docs/reviews/README.md).
A ZIP of the exact tree committed as `fa470a9` passed the local test and package checks under Python 3.11–3.14 on macOS. The README installation flow ran in a temporary home. The CLI and provider stand-ins worked under a path containing spaces. No hosted workflow or live provider was run for this review.

## General review of 5b60919

- [x] Review the protocol, lifecycle, CLI, provider processes and packaging independently.
- [x] Reproduce findings with temporary rooms and add regression coverage.
- [x] Apply focused fixes, verify the installed workflow and record the results.

### Review and verification

Three independent reviews and local reproductions identified B15–B25. The [report](../docs/reviews/2026-12-20-5b60919.md) records the original findings. The [register](../docs/reviews/README.md) tracks the fixes and verification for `ab1083a`. The four Python versions each passed 111 tests and an isolated package installation. Local CLI checks used stand-ins for providers.

## Long-running automatic turns

- [x] Remove the default provider deadline while preserving explicit cancellation.
- [x] Document how room polling and provider runtimes differ.
- [x] Verify the installed CLI with a slow provider and the stop/resume tests.

### Review and verification

The new regression test caught the original 180-second deadline. Keep room polling independent from the time a provider needs to finish a turn. A local Antigravity stand-in slept for 185 seconds with a one-second polling interval. The installed CLI accepted its reply and advanced to discussion. A separate stop/resume check terminated the active process and accepted a fresh reply without removing the member. Python 3.11–3.14 each passed 112 tests. Ruff, package installation and generated skill checks passed.
