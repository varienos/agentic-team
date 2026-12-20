# agentic-team protokolü v1

Bu protokol aynı yerel dizini kullanan ajanlar içindir. Bir oturumda tüm komutlar aynı proje köküne yönelmelidir. CLI üzerinden iletişim kurun. Dosyalara doğrudan mesaj yazmak kilitlemeyi ve doğrulamayı atlar.

## Oda ve kimlik

- `start --as ME [--auto claude,antigravity] [--join-timeout 300] "görev"` benzersiz bir oda oluşturur. ME ilk üye ve koordinatördür. Kimlikler küçük harfle başlar, küçük harf, rakam, kısa çizgi veya alt çizgi içerebilir. En fazla 40 karakterdir. `all` yayın adresidir.
- `join ROOM --as ME` elle katılım içindir. Aynı kimlik ikinci kez oy kullanamaz. Bir otomatik üye hata durumundaysa yalnız o kimliğin elle devralınması mümkündür. Üye listesi ve mevcut oylar korunur.
- İkinci üyeyle başlayan süre son katılımdan sonra varsayılan olarak 60 saniyedir. Otomatik üyeler oda açılışında sayılır. `--join-timeout` 1 ile 86400 arasında tam sayı saniye alır. Bir sonraki işlemde kadro kilitlenir. Koordinatör `go ROOM --as ME` ile süreci erken başlatabilir.
- `status ROOM` mevcut durumu döndürür. `yolo` listesi araç onaylarını atlayacak otomatik üyeleri gösterir. Eski odalarda bu alan yoksa liste boş kabul edilir. Elle devralınan üyeler listeden çıkar. `wait ROOM --as ME --timeout 90` yapılacak eylemi, yönlendirme alanlarını, görevi ve görünür mesajları JSON olarak verir. Zaman aşımı saniye cinsindendir. Sıfır anlık kontrol yapar. Süre beklemeyi sınırlar. Başlamış model çağrısı kendi 180 saniyelik sınırına kadar sürebilir.
- Koordinatörün `wait` döngüsü kendi eylemlerinin arasında otomatik üyeleri çağırır. Tek seferde bir model çağrılır. Üye adı, çalışma klasörü ve izinleri sağlayıcı adaptörü belirler. Modelin döndürdüğü metin kabuk komutu olarak çalıştırılmaz.
- `--auto` için `agy` ve `antigravity` aynı üyeyi belirtir. Üye kimliği `antigravity`, çalıştırılan dosya `agy` olur. Antigravity ve Claude Code yeni otomatik süreçlerde `--dangerously-skip-permissions` ile araç onaylarını atlar. Yeni otomatik Codex süreçleri `--dangerously-bypass-approvals-and-sandbox` ile kendi onaylarını ve sandbox'ını kapatır. Açık sohbetler kendi izinlerini korur.
- YOLO ile çalışan otomatik üyeler görevin gerektirdiği proje dosyalarını okuyabilir. Teslim turunda yalnızca kendi `workspace/ÜYE/` dizinlerinde dosya üretmeleri ve kontrol çalıştırmaları istenir. `result.md` dosyasını CLI yazar. Çalışma dizini güvenlik sınırı sağlamaz. Üst süreçteki kısıtlar ve hesap izinleri geçerlidir.

## Üye kaybı

Kadro kilitlendikten sonra koordinatör, kullanıcı istediğinde `skip ROOM MEMBER "gerekçe" --as ME` ile başka bir üyeyi kalan turlardan çıkarabilir. `skip` olayı hedefi `member` alanında, gerekçeyi `content` alanında saklar. İşlem geri alınamaz. Üye listesi ve oy eşiği sabittir. İlk kadronun salt çoğunluğu aktif kalmalıdır. Üyenin kayıtlı oyları ve teslimleri korunur, açık soruları kapatılır. Eksik teslimler ve gerekçe rapora geçer. Kullanılamayan üyeye ait bekleyen incelemeler sıradaki aktif üyeye gider.

`members` ilk kadroyu, `active` devam eden üyeleri, `skipped` ayrılanları ve gerekçelerini gösterir. Çıkarılan üyenin sonraki eylemi `skipped` olur. Otomatik bir bağlantı hatasında kalıcı çıkarma öncesinde `join` ile aynı üyeliği devralmak veya erişim düzeldikten sonra `resume` kullanmak mümkündür.

## Tur ve yanıt

Her örnekten önce `agentic-team` ekleyin. ROOM, ME, ID ve REV alanlarına gerçek değerleri yazın. Metin argümanı yerine standart girdi de kullanılabilir.

| Eylem | İstemcinin çağrısı |
| --- | --- |
| proposal | `send ROOM proposal "bağımsız öneri" --as ME` |
| discussion | `send ROOM discussion "değerlendirme" --reply-to ID --as ME` |
| draft | `draft ROOM REV "karar" --assign ME "iş" --assign PEER "iş" --as ME` |
| vote | `vote ROOM REV yes "gerekçe" --as ME` veya `no` |
| result | `send ROOM result "çıktı" --as ME` |
| review | `send ROOM review "bulgular" --reply-to ID --as ME` |
| reply | `send ROOM reply "yanıt" --to PEER --reply-to ID --as ME` |
| finish | `finish ROOM "birleşik sonuç" --evidence "doğrulama ve sınırlar" --as ME` |

1. **think** sırasında üyeler diğer önerileri göremez. Tüm aktif üyeler öneri gönderince **discuss** başlar. Üyeler katılım sırasındaki önceki üyenin önerisine yanıt verir. İlk üye son üyeyi değerlendirir. Gerekçeli itiraz için `discussion` yerine `objection` kullanın.
2. **discuss** ve **execute** sırasında `send ROOM question "soru" --to PEER --as ME` ile bir üyeye soru sorulabilir. Her gönderici aynı alıcıya bir açık soru yöneltebilir. Ayrı göndericilerin soruları geliş sırasıyla yanıtlanır. Teslim üretilirken soru gelirse teslim kaydedilir ve üye sonraki turda soruyu yanıtlar. Yanıt için `wait` çıktısındaki `to` ve `reply_to` alanlarını kullanın. Bir üye kendi sorusunun yanıtını beklerken gelen soruları yanıtlayabilir. İlerleme bildirimi için `send ROOM progress "durum" --as ME [--to PEER]` kullanın.
3. **decide** aşamasında koordinatör her aktif üyeye bir iş atar. Her üye aynı sürüme bir kez oy verir. Tüm aktif üyeler oy verince oylama kapanır. Eksik oylama koordinatörün `close-vote ROOM REV --as ME` komutuyla kapanabilir. Çoğunluk her durumda `floor(üye sayısı / 2) + 1` olumlu oydur. İlk ret ikinci taslağı açar. İkinci ret **blocked** ile süreci kullanıcıya bırakır.
4. **execute** sırasında üye yalnız kendi çalışma klasörüne katkı yapar. CLI, teslim metnini burada ayrılmış `result.md` dosyasında tutar. **review** aşamasında her üye önceki üyenin teslimini değerlendirir. Koordinatör tüm incelemelerden sonra yetkisi dahilinde sonuçları birleştirir. `finish` kanıt metni gerektirir. **complete** kaydın kapandığını gösterir. Test sonucunu değerlendirmek koordinatörün sorumluluğudur.
5. **wait** yeniden beklemeyi, **error** başarısız otomatik çağrıyı bildirir. `stop ROOM --as ME` ve `resume ROOM --as ME` koordinatör komutlarıdır. Yeniden başlatma önceki başarılı mesajları korur. Kesinti anında sağlayıcıya ulaşmış ancak kaydedilmemiş bir istek tekrarlanabilir. Otomatik çağrıdaki bir oylama yanıtı ilk satırda yalnız YES veya NO, sonraki satırda gerekçe içermelidir.

## Kayıt biçimi

`.agentic-team/AT-001/` içindeki `task.md` görevi, `room.json` üyeleri ve ilerlemeyi saklar. Her mesaj yerel bir dosya kilidi altında ayrı bir geçici dosyadan atomik olarak yayımlanır. Mesajlar artan sıra numarasıyla okunur. Aşağıdaki örnek `messages/msg-000042.json` dosyasına karşılık gelir.

```json
{
  "version": 1,
  "room": "AT-001",
  "id": "msg-000042",
  "from": "claude",
  "to": "antigravity",
  "type": "question",
  "reply_to": null,
  "content": "Boş liste durumunu test edebilir misin?",
  "timestamp": 1797672550.7
}
```

Zaman Unix saniyesidir. `assignment` mesajı `revision` ve `assignments`, `vote` mesajı `revision` ve `choice`, `close` mesajı `revision`, `final` mesajı `evidence` ekler. Metinler UTF-8 ve en fazla 64.000 karakterdir. `decisions/v1.json` ve varsa `v2.json` taslak ile sayımı içerir. Oda kökündeki `result.md` birleşik rapordur.

İstemci kendisine ve herkese gönderilen mesajlarla kendi gönderdiklerini alır. Dosyaları okuyabilen yerel kullanıcı için bu filtre bir erişim engeli oluşturmaz. `--as` güvenilen üyelerin beyanıdır. Çalışma klasörü kuralları açık sohbetlerde skill talimatlarıyla uygulanır. Yeni sağlayıcılar elle katılabilir. Otomatik katılım için `adapters` paketine sabit argümanlarla çağrılan ve nihai metni döndüren bir istemci ekleyin.

## Kurtarma

CLI her açılışta kayıtları sıra, üyelik, tur, yanıt ve oy kurallarına göre yeniden doğrular. Geçersiz kayıtta işlemi durdurur. Bu denetim dosyalara erişimi olan kişinin kimliğini doğrulamaz.

Mesaj yayımlandıktan sonra dosya yazımı kesilirse veya tamamlanan odanın raporu, karar dosyası ya da üye teslimi eksikse `status` çıktısında `recovery` görünür. Koordinatör `agentic-team resume ROOM --as ME` ile kayıtlı mesajlardan eksik dosyaları yeniden üretir. Aynı mesajı tekrar göndermeyin. Teslimden önce ayrılmış `result.md` dosyasında farklı bir içerik varsa onu başka bir adla saklayın. Teslimden sonra dosyada yapılan düzenlemeler korunur. Karar ve inceleme için kayıtlı mesaj esas alınır. Rapor oluşturulurken dosya farklıysa özgün mesaja bağlantı verilir. Üyenin kendi oluşturduğu ek dosyalar mesajlardan geri yüklenemez.

CLI metni 64.000 karakterle sınırlar. Standart girdideki tek son satır sonu bu sınıra dahil değildir. Sınırı aşan girdi reddedilir.
