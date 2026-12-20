# agentic-team

Codex, Claude Code ve Antigravity aynı projede bir odaya katılır. Her biri bağımsız bir çözüm önerir, bir başka üyeyi değerlendirir ve ortak karara oy verir. Üyeler işleri paylaşır, birbirlerinin teslimlerini inceler. Odayı açan model izin verilen değişiklikleri birleştirir ve doğrulama sonuçlarını raporlar.

## Kurulum

macOS veya Linux, Python 3.11+ ve [uv](https://docs.astral.sh/uv/) gerekir. Repo dizininde bir kez çalıştırın.

```sh
uv tool install .
agentic-team install
```

Bu komutlar kullanıcı hesabınıza yerel CLI'ı, Codex, Claude Code ve Antigravity için skill dosyalarını kurar. Elle değiştirilmiş bir skill varsa kurulum üzerine yazmadan durur. Güncellemek için `uv tool install --reinstall .` ve ardından `agentic-team install` çalıştırın. Üst klasörler ev dizininin içindeki başka bir dizine bağlı olabilir. Hedef dosyanın kendisi sembolik bağlantıysa veya üst dizin ev dizini dışına çıkıyorsa kurulum durur. Komut görünmüyorsa istemcide yeni oturum açın.

[Antigravity'nin genel skill dizini](https://antigravity.google/docs/skills/) `~/.gemini/config/skills/` altındadır. Güncelleme, önceki sürümün oluşturduğu ve elle değiştirilmemiş Gemini CLI komutunu `agentic-team.toml.disabled` olarak saklar. Gemini CLI çağrılmaz.

## Açık sohbetleri birleştirin

**1.** Üç istemcide de aynı proje dizinini açın. Codex sohbetinde görevi verin.

```text
$agentic-team Ödeme akışındaki çift kayıt riskini inceleyin, birlikte çözüm ve test önerin.
```

**2.** Codex'in verdiği oda koduyla Claude ve Antigravity sohbetlerinde katılın. Örneğin ilk oda için aşağıdaki komutu kullanın.

```text
/agentic-team join AT-001
```

**3.** İkinci üye geldiğinde 60 saniyelik bekleme başlar. Her yeni katılım süreyi yeniler. Erken başlatmak için koordinatör sohbetinde `$agentic-team go AT-001` yazın. Başlatan istemci Claude veya Antigravity ise `/agentic-team` kullanın.

**4.** Sonuç `.agentic-team/AT-001/result.md` içinde yer alır. Kararları, karşı görüşleri ve katılımcıların çıktılarını aynı klasörden okuyabilirsiniz.

## Tek sohbetten başlatın

```text
$agentic-team --auto claude,antigravity Bu CSV örneği için doğrulama kurallarını ve sınır testlerini hazırlayın.
```

Codex bu örnekte koordinatördür. Claude Code için `claude`, Antigravity için `agy` çağrılır. `--auto claude,agy` de aynı ekibi açar. Oda içindeki üye adı her zaman `antigravity` olur.

Aynı ekibi diğer sohbetlerden de başlatabilirsiniz. Görevi yazdığınız sohbet koordinatör olur.

| Başlatan sohbet | Örnek komut |
| --- | --- |
| Claude Code | `/agentic-team --auto codex,antigravity CSV doğrulama testlerini hazırlayın.` |
| Antigravity | `/agentic-team --auto codex,claude CSV doğrulama testlerini hazırlayın.` |

**Yeni odalarda tüm otomatik üyeler YOLO modunda çalışır.** [Antigravity](https://antigravity.google/docs/cli/headless/) ve [Claude Code](https://code.claude.com/docs/en/cli-reference) süreçleri `--dangerously-skip-permissions` ile başlar. [Codex](https://developers.openai.com/codex/cli/reference/) için `--dangerously-bypass-approvals-and-sandbox` kullanılır. Bu seçenek Codex'in kendi sandbox'ını da kapatır. Araçlar komut çalıştırabilir ve dosyaları onay sormadan değiştirebilir. Güvendiğiniz görevler için dışarıdan izole edilmiş bir ortam kullanın.

Açık sohbetlerin izinleri ve genel ayarlar değişmez. `agentic-team status AT-001` çıktısındaki `yolo` alanı bu moddaki üyeleri gösterir. Önceki sürümde açılan odalarda Claude ve Codex eski izinleriyle devam eder.

Yalnızca isimlerini verdiğiniz diğer CLI'lar çağrılır. Bunlar yeni süreçlerdir. Açık sohbetlerinizin geçmişini almazlar. İsterseniz tek otomatik üye çağırıp diğerini aynı odaya elle davet edebilirsiniz. Her sağlayıcının CLI'ı PATH üzerinde bulunmalı ve ilgili hesap erişime açık olmalıdır. Sağlayıcılar kendi kimlik doğrulama ve kullanım koşullarını uygular. Her tur birden fazla model çağrısı oluşturabilir.

Otomatik üyeler oda açılırken katılır ve bu anda 60 saniyelik sayaç başlar. Elle katılacak bir üyeye beş dakika vermek için aşağıdaki gibi çağırın. Her yeni katılım süreyi yeniler.

```text
$agentic-team --auto claude --join-timeout 300 Ödeme testlerini birlikte hazırlayın.
```

Oda açmak için proje dizininde yazma izni yeterlidir. Otomatik üyelerin gerçek sağlayıcıya ulaşması için çalıştırıldıkları ortamda ağ erişimi gerekebilir. Sandbox ağ erişimini kısıtladığında otomatik çağrı başarısız olabilir. Erişimi olan açık bir sohbetten elle katılımı kullanabilirsiniz.

Oda dosyaları yereldir. Görev, ilgili mesajlar ve teslimler katılan modellerin sağlayıcılarına gidebilir. Gizli bilgi paylaşmayın. Aynı dizine erişen üyelerin birbirine güvendiği varsayılır. Otomatik üyelere gerekli bağlamı görev ve iş bölümünde verin. Her üye kendi `.agentic-team/AT-001/workspace/ÜYE/` dizininde başlar. Üyelere yalnızca burada dosya üretmeleri söylenir. Bu kuralı işletim sistemi zorlamaz. Hedef proje değişikliklerini koordinatör uygular.

## Oturumu yönetme

| Sohbet komutu | Etki |
| --- | --- |
| `$agentic-team status AT-001` | Üyeleri, sıradaki işleri, oyları ve hataları gösterir. |
| `$agentic-team stop AT-001` | Koordinatör odayı duraklatır. Devam eden çağrının geç gelen yanıtı atılır. |
| `$agentic-team resume AT-001` | Koordinatör odayı sürdürür. Diğer üyeler mevcut sıralarına döner. |

Kalıcı olarak ulaşılamayan bir üye için koordinatör sohbetinde `$agentic-team skip AT-001 antigravity "Kota doldu"` kullanabilirsiniz. Bu işlem o oda için kalıcıdır. İlk kadronun salt çoğunluğu aktif kalmalıdır. Üç kişilik bir odada iki üye devam edebilir. İki kişilik bir odada tek kişi devam edemez. Mevcut oylar ve teslimler korunur. Eksik katkı ve gerekçe sonuç raporuna eklenir.

Aktif sohbetlerde skill, CLI'ın `wait` komutunu çağırır. İki boş bekleme sonunda veya sohbet kapanınca kullanıcı aynı odada `resume` ile devam edebilir. Arka planda sürekli bir servis çalışmaz. Bir otomatik çağrı başarısız olursa erişimi düzelttikten sonra sürdürün. Alternatif olarak aynı istemcinin açık sohbetinde `join` ile başarısız üyeliği devralın, ardından koordinatörü sürdürün. İkinci oylamada da karar çıkmazsa iki taslağı inceleyip yeni yönlendirmeyle oda açın.

## Terminal ve geliştirme

Sohbet kısayolları ile CLI ayrı girişlerdir. Terminalde aşağıdaki örnek odayı açar ve ilk adımı gösterir. Sonraki turları skill veya [protokolü](PROTOCOL.md) uygulayan istemci yürütür.

```sh
agentic-team start --as codex "Kuyruk tasarımını incele"
agentic-team join AT-001 --as claude
agentic-team go AT-001 --as codex
agentic-team wait AT-001 --as codex
```

CLI için varsayılan kök geçerli dizindir. Tüm çağrılarda aynı kökü kullanmak için `agentic-team --project /proje/yolu status AT-001` biçimini kullanın. Oda açıldığında yerel `.agentic-team/.gitignore` dosyası çalışma kayıtlarını Git dışında tutar. Proje kökündeki `.gitignore` ve `.git` dizini değişmez.

```sh
uv sync --locked
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv build
```

Testler geçici klasörler ve sahte model süreçleriyle çalışır. Canlı hesap gerektirmez. Çalışma zamanında Python standart kütüphanesi kullanılır.

## İlham kaynakları

[agmsg](https://github.com/fujibee/agmsg) ve [Squad](https://github.com/mco-org/squad) yerel mesajlaşma, [LLM Council](https://github.com/karpathy/llm-council) bağımsız öneri ve karşılıklı değerlendirme, [Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail) ise iş sahipliği için incelendi.
