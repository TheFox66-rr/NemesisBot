# Nemesis — Blacklist

Raymond'un özel Discord arşiv asistanı. **v0.7.0:** özel erişim kontrolü, SQLite
kalıcılığı, kayıt ekleme/listeleme/görüntüleme/arama, düzenleme, açık/kapalı durumu
ve önizlemeli/onaylı silme. Kayıt bazında onaylı paylaşım ve paylaşımı kaldırma hazırdır.
Ekip kanalı ayarlanmamışsa paylaşım kapalıdır. Özel brifing, isteğe bağlı ekip
profilleri ve yapılandırılabilir otomatik karşılama hazırdır. Yerel yedekleme ve
onaylı, bot kapalıyken geri yükleme desteği vardır.
Mevcut kurulumdan yükseltiyorsan önce [güncelleme rehberini](../GUNCELLEME.md) oku.

## Teknoloji

Python 3.11+, discord.py 2.7.1, SQLite (standart kütüphane), python-dotenv.
Başlangıç için Python 3.12 veya 3.13 tercih edilebilir; daha yeni yorumlayıcılarda
bağımlılıkların destek durumunu kontrol et. Ses, yapay zekâ veya web paneli yoktur.

## Windows kurulumu

PowerShell'i depo kökünde (requirements.txt yanında) aç:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env` dosyasını yerelde düzenle:

- `DISCORD_TOKEN`: Discord Developer Portal'daki uygulamanın Bot token'ı.
- `DISCORD_GUILD_ID`: Blacklist sunucusunun kimliği.
- `NEMESIS_OWNER_ID`: Raymond'un kullanıcı kimliği; kullanıcı adı değildir.
- `NEMESIS_PRIVATE_CHANNEL_ID`: Özel metin kanalının kimliği.
- `NEMESIS_TEAM_CHANNEL_ID`: İsteğe bağlı ekip metin kanalı. Boşsa/yoksa paylaşım kapalı.
- `NEMESIS_PROFILE_CHANNEL_ID`: Üyelerin profil komutlarını kullanacağı kanal; boşsa kapalı.
- `NEMESIS_WELCOME_CHANNEL_ID`: Yeni üye karşılama kanalı; boşsa kapalı.

Kimlik kopyalamak için Discord Ayarlar → Gelişmiş → Geliştirici Modu'nu aç.
İlgili sunucuya, kullanıcıya ve kanala sağ tıkla → Kimliği Kopyala.
Token'ı sohbete, ekran görüntüsüne veya GitHub'a koyma.

```powershell
.\.venv\Scripts\python.exe -m nemesis --check-config
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m nemesis
```

`--check-config` çevrimdışıdır: yalnızca alanların biçimini kontrol eder. Botu
başlatınca gerçek token, sunucu erişimi ve temel kanal izinleri doğrulanır.
Çalıştığı bilgisayar açık ve internete bağlı kalmalıdır. Durdurmak için Ctrl+C.

## Discord uygulaması ve kanal

1. [Developer Portal](https://discord.com/developers/applications) üzerinden Nemesis
   uygulamasını oluştur. Installation/OAuth2 bölümünden sunucu kurulumunda `bot`
   ve `applications.commands` kapsamlarıyla Blacklist'e ekle.
2. Bot için **View Channels / Kanalı Görüntüle** ve **Send Messages / Mesaj Gönder**
   izinleri yeterlidir. Administrator verme. Message Content ve Presence gerekli
   değildir. Otomatik karşılama açılacaksa Bot > Privileged Gateway Intents altında
   **Server Members Intent** açılmalıdır; yalnızca profil komutları için gerekmez.
3. `#nemesis-ozel` adında normal bir metin kanalı oluştur. Kanal izinlerinde
   `@everyone` için Kanalı Görüntüle'yi reddet. Raymond'a ve Nemesis'e açıkça erişim
   ver; Nemesis'in Mesaj Gönder izni olsun. Diğer rol/üye izinlerini de denetle;
   kategoriyle eşitleme izinleri değiştirebilir.
4. Entegrasyon/komut izinlerinde arşiv, sistem ve brifingi özel kanalla sınırlandır.
   Yalnızca `/profil` komut grubuna seçilen ekip profil kanalında izin ver.
   Uygulama ayrıca komut türüne göre kendi kimlik ve kanal kontrolünü yapar.

**Administrator yetkili hesaplar Discord'da özel kanalı görebilir.** Botun
arşiv komutlarını kullanamazlar; ancak kanalda senin normal mesajlarını ve daha
önce gördükleri bilgileri gizleme garantisi yoktur. Bot tüm mevcut yanıtlarını
ephemeral gönderir. Erişim reddi de yalnızca isteği yapana görünür.

Bot yalnızca belirtilen sunucuya komut senkronize eder. Bu sunucuda aynı Discord
uygulamasını başka bir komut sistemiyle ortak kullanma; senkronizasyon bu uygulamanın
sunucu komut listesini yönetir.

## Mevcut komutlar

- `/sistem durum`: bağlantı ve veritabanı kontrolü.
- `/sistem yardim`: mevcut kapsam.
- `/arsiv ekle tur:not`: başlık/içerik/etiket/bağlantı formu açar.
- `/arsiv listele`: son 10 kayıt; `sayfa`, `tur`, `etiket` ve `durum` filtreleri.
- `/arsiv ara kelime:plan`: başlık, içerik ve etiketlerde Türkçe harf duyarlı arama.
- `/arsiv goruntule numara:1`: kaydın tamamı; uzun metinler özel yanıtlarla bölünür.
- `/arsiv duzenle numara:1`: mevcut bilgilerle dolu form; isteğe bağlı `tur` seçimi.
- `/arsiv durum numara:1 durum:kapali`: kapatır; `acik` ile yeniden açılır.
- `/arsiv sil numara:1`: önizleme ve **Kalıcı olarak sil / Vazgeç** düğmeleri.
- `/arsiv paylas numara:1`: sadece seçilen kaydı özel önizletir; onayla ekip kanalına gönderir.
- `/arsiv paylasimlar`: özel paylaşım günlüğü; `sayfa` ile sayfalama.
- `/arsiv paylasim-kaldir paylasim:1`: kayıt numarası değil, paylaşım numarasıyla mesajı onayla kaldırır.
- `/brifing`: yalnızca Raymond'a özel arşiv durumu, son kayıtlar ve açık konular.
- `/brifing etiket:yazilim adet:5`: etikete göre filtre; her liste için 1–10 kayıt (varsayılan 5).
- `/profil duzenle`: yalnızca çağıran üyenin ekip profilini oluşturur/düzenler.
- `/profil goruntule uye:...`: aynı sunucudaki bir üyenin isteğe bağlı profilini okur.
- `/profil sil`: yalnızca çağıran üyenin profilini onayla siler.
- `/yedek al`: özel kanalından bilgisayarda veritabanı yedeği oluşturur; dosya yüklemez.
- `/yedek listele`: yalnızca sana son 10 yerel yedek dosya adını gösterir.

## Yedekleme ve geri yükleme

Yedekler proje içindeki `data/backups/` klasöründe UTC zaman damgası ve benzersiz
adla saklanır. Arşiv, etiketler, paylaşım geçmişi/kopyaları ve üye profilleri
dahildir. `.env`, bot token'ı, Discord ayarları ve kod dosyaları dahil değildir.
Yedekler şifreli değildir ve özel verileri içerir; GitHub'a yükleme. Şimdilik
yalnızca elle başlatılır; otomatik takvim, dış ortama kopyalama veya eski yedekleri
silme yoktur. Aynı diskteki kopya tek başına disk kaybına karşı korumaz.

`/yedek al` yalnızca Raymond'un özel kanalında çalışır. SQLite backup API kullanılır,
bot çevrimiçiyken de tutarlı kopya alınabilir. Bütünlük ve şema kontrolünden geçen
yedek tamamlanmış adla kaydedilir. Yarım kalan geçici dosyalar yedek listesine girmez.
Kaynak: [Python SQLite backup](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup).

Terminalde Discord token'ı olmadan da çalışır:

```powershell
python -m nemesis --backup
python -m nemesis --list-backups
```

Geri yükleme yalnızca terminaldedir. Botu Ctrl+C ile durdur. `--list-backups`
çıktısındaki **tam dosya adını** kullan; klasör yolu verme. Aşağıdaki örnek adı
gerçek yedek adıyla değiştir:

```powershell
python -m nemesis --restore-backup "nemesis-GERCEK-YEDEK-ADI.sqlite3" --confirm-restore
python -m nemesis
```

Bu işlem güncel veritabanını seçilen yedek anına döndürür; yedekten sonraki ekleme,
düzenleme ve silmeler geri alınır. Açık onay bayrağı olmadan uygulanmaz. Önce
güncel durum için ayrı bir güvenlik yedeği oluşturulur. Bozuk veya desteklenmeyen
şemadaki yedek reddedilir. Eski desteklenen şema sonraki bot başlangıcında yükselir.
Yalnızca kendi oluşturduğun, güvenilir yedekleri kullan.

Bot ve geri yükleme aynı proje kilidini kullanır; v0.7.0 botu çalışırken geri yükleme
ve ikinci bot başlatılması reddedilir. İlk yükseltmede eski sürüm bu kilidi henüz
bilmediğinden onu mutlaka Ctrl+C ile kapat. Başka veritabanı araçlarını da kapat.
Kilit dosyasını elle silme; süreç bittiğinde kilit otomatik serbest kalır.

Geri yükleme Discord mesajlarını geri getirmez veya silmez. Eski paylaşım günlüğü
Discord'daki güncel durumla farklılaşabilir; sonrasında `/arsiv paylasimlar` ve ekip
kanalını kontrol et. Eski yedekler silinmiş özel kayıtları ve profilleri içerebilir.

## Hafif ekip sistemi

Profil ve karşılama kanalları arşiv kanalından ayrı olmalıdır; birbirleriyle aynı
olabilir. İkisi de varsayılan olarak kapalıdır. Raymond'un seçtiği kanal için
[güncelleme rehberindeki](../GUNCELLEME.md) iki ayarı kullan.

Profil beceriler, ilgi alanları ve katkı tercihlerinden oluşur; alan başına en fazla
500 karakter ve en az bir dolu alan gerekir. Kaydetmek, profilini bu sunucudaki ekip
üyelerinin `/profil goruntule` ile okuyabilmesine izin vermektir. Yanıtlar komutu
kullanana özel gönderilir; profil içeriği kanal geçmişine otomatik yazılmaz.
Üye kendi profilini düzenleyip onayla silebilir; Raymond dahil başkası onun adına
değiştiremez. Düğme/form gönderimleri hem kullanıcı hem sunucu/kanal için tekrar
kontrol edilir. Silme onayı iki dakika geçerlidir. Eski form yeni bilgiyi ezmez.

Karşılama yalnızca bot çevrimiçiyken gelen yeni insan üyelere, seçilen kanalda kısa
bir mesaj gönderir; bot hesaplarına gönderilmez. DM göndermez, rol atamaz, üyeler
için otomatik profil oluşturmaz. Önceden katılanları açılışta yeniden karşılamaz.
Üye ayrıldığında profili otomatik silinmez; geri döndüğünde düzenleyip silebilir.
Bu sürümde yalnızca kimlik ve gönüllü profil alanları saklanır; sadakat/başarı puanı,
mesaj taraması, çevrimiçi durum veya davranış takibi yoktur.

Server Members Intent portalda kapalıyken karşılama ayarı verilirse bağlantı
başlatılamaz; açık hata mesajı ayarı tarif eder. Otomatik karşılamayı istemiyorsan
`NEMESIS_WELCOME_CHANNEL_ID` boş bırakılabilir; profiller bağımsız çalışır.
Kaynak: [discord.py intent açıklaması](https://discordpy.readthedocs.io/en/stable/intents.html).

## Özel brifing

`/brifing` yalnızca sahibinin belirlenmiş özel kanalında çalışır. Yanıtları ephemeral
olur; uzun çıktı birkaç özel yanıta ayrılır. Ekip kanalına hiçbir şey göndermez.
Yapay zekâ, otomatik yorumlama veya zamanlanmış mesaj kullanmaz.

Brifing içeriği:

- Toplam, açık ve kapalı kayıt sayıları; not/fikir/kaynak/karar dağılımı.
- Son eklenen kayıtların numaraları, başlıkları, türleri ve durumları.
- En son güncellenen açık kayıtların numaraları, başlıkları ve türleri.

Etiket verilirse bütün sayılar ve listeler o etikete göre hesaplanır. Silinen özel
kayıtlar ve paylaşım geçmişindeki kopyalar dahil edilmez. İçerik gövdeleri ve bağlantılar
brifinge taşınmaz; başlıklar en fazla 60 karakter olarak gösterilir. Tam kayıt için
`/arsiv goruntule` kullan. Açık bir kayıt otomatik olarak yapılacak görev, acil iş
veya karar bekleyen konu sayılmaz. Sayılar ve listeler aynı veritabanı okuma anındandır.

## Kontrollü paylaşım

Ekip kanalı yoksa herhangi bir ayar yapmana gerek yok. Gelecekte Blacklist'te bir
ekip metin kanalı oluşturup `.env` dosyana `NEMESIS_TEAM_CHANNEL_ID=kanal_kimligi`
ekle ve botu yeniden başlat. Özel kanalla aynı olamaz; hedef aynı sunucuda olmalıdır.
Nemesis'e hedefte Kanalı Görüntüle ve Mesaj Gönder izni ver. Uzun kayıtların dosya
olarak önizlenmesi/gönderilmesi için hem özel hem ekip kanalında Dosya Ekle izni ver.
Ekip üyelerine hedef kanalı görebilecekleri izinleri sen verirsin; bot bunları değiştirmez.

Kısa kayıtlar doğrudan mesaj, uzun kayıtlar UTF-8 metin dosyası olarak gönderilir.
Önizlemede kayıt tamamen gösterilir; dosya varsa tamamını inceleyerek onayla.
Başlık, içerik, tür, etiketler, durum ve varsa bağlantı paylaşılır. Diğer kayıtlar
ve gelecekteki eklemeler paylaşılmaz. Onay ekranında hedef kanal gösterilir.
Onay iki dakika geçerlidir; iptal veya zaman aşımı gönderim yapmaz. Kayıt değişirse
önizlemeyi yeniden açmak gerekir. Mention bildirimleri ve bağlantı önizlemeleri kapalıdır.

Gönderilen kopya sabittir: özel düzenlemeler otomatik aktarılmaz. Özel kaydı silmek
paylaşım mesajlarını ya da özel paylaşım günlüğündeki kopyayı silmez. Günlük, kanal,
mesaj kimliği ve gönderilen kopyayı veritabanında özel tutar. Kaynak kayıt silinse
bile paylaşım mesajı sonradan kaldırılabilir. Kaldırmak daha önce okunan/kopyalanan
içeriği geri alamaz ve günlük kaydını silmez. Bir kaydı tekrar paylaşmak ayrı kopyadır.

Ağ zaman aşımında otomatik tekrar gönderilmez. `Kontrol gerekli` durumunda ekip
kanalındaki paylaşım numarasını incele; sonucu doğrulamadan tekrar gönderme. Mesaj
kimliği öğrenilemeden bağlantı kesilmişse otomatik kaldırma mümkün olmayabilir;
mesajı Discord'dan elle kaldırman gerekir. Bot yeniden başlarsa eski onayları yeniden aç.

Silme onayı iki dakika geçerlidir. Başlatmak tek başına silmez. Etiketler de aynı
işlemde kaldırılır. Aynı onaya tekrar basmak ikinci işlem yapmaz. Süre dolmuş
onayın düğmesi görünse de silme uygulanmaz; komutu yeniden başlat.
Form veya önizleme açıkken kayıt değişirse işlem reddedilir. Kapatmak silmek
değildir; kapalı kayıtlar listelenebilir ve aranabilir. Form ve düğme gönderimleri
kullanıcı, sunucu ve kanal için yeniden yetkilendirilir.

Arama büyük/küçük harfe duyarlı değildir; Türkçe I/ı ve İ/i eşleştirilir.
Arama metnindeki `%`, `_` gibi karakterler joker olarak yorumlanmaz. Etiketler
virgülle ayrılır, yinelenenler birleştirilir. En fazla 10 etiket, her biri en fazla
40 karakter; başlık en fazla 200, içerik en fazla 4000 karakterdir. Form başlığını
ve içeriği boşluklarla doldurmak kabul edilmez. Bağlantılar isteğe bağlıdır ve bot
bu adresleri ziyaret etmez. Yeni kayıtlar açıktır.

Arşiv, paylaşım, sistem ve brifing sadece yapılandırılmış sahibi ve özel kanalında
çalışır. `/profil` yalnızca hedef sunucunun profil kanalında ekip üyelerine açıktır.
DM ve thread'ler kabul edilmez. Profil erişimi özel arşive yetki vermez. Mesaj
içerikleri otomatik okunmaz veya kaydedilmez.

## Yapı

```text
nemesis/
  __main__.py   # çalıştırma ve yapılandırma yükleme
  config.py     # doğrulanan ayarlar
  access.py     # erişim politikası
  database.py   # şema ve bağlantı yaşam döngüsü
  archive.py    # sahip kimliğiyle sınırlı sorgular ve doğrulama
  archive_commands.py # özel formlar ve arşiv komutları
  sharing.py    # sabit paylaşım kopyaları ve gönderim günlüğü
  share_commands.py # önizleme, onaylı gönderim ve kaldırma
  briefing.py   # aynı okuma anından özel arşiv özeti
  briefing_commands.py # brifing komutu ve sınırlı uzunlukta sunum
  profiles.py   # üyenin gönüllü profil alanları
  profile_commands.py # bağımsız profil erişimi, formlar ve silme
  welcome.py    # yeni insan üyeler için kısa karşılama
  backups.py    # SQLite snapshot, bütünlük kontrolü ve geri yükleme
  backup_commands.py # yalnızca sahibine yerel yedek komutları
  runtime.py    # aynı projede bot/geri yükleme için işlem kilidi
  bot.py        # Discord bağlantısı ve komut kaydı
tests/          # erişim, yapılandırma ve veri kalıcılığı testleri
```

Veri `data/nemesis.sqlite3` içinde, UTC tarihleriyle tutulur. `data/` ve `.env`
Git tarafından dışlanır. SQLite şifreli değildir; dosyaya erişen işletim sistemi
kullanıcıları veriyi okuyabilir. Dosya ve yedek erişimini buna göre sınırlandır.
Arşiv kayıtları ve etiketleri aynı veritabanında, tek işlemle kaydedilir.
Git deposu burada otomatik oluşturulmaz ve herhangi bir yere yayın yapılmaz.

## Doğrulama

Testler ağ ve Discord token'ı gerektirmez. Yanlış kullanıcı/sunucu/kanal ve DM
erişimini, veritabanı yeniden açıldığında kayıtların korunmasını ve daha yeni
şema sürümünün yanlışlıkla açılmamasını doğrular. Canlı Discord bağlantısı için
kendi `.env` ayarlarınla `/sistem durum` komutunu denemelisin.

v0.7.0 Python 3.15.2 ve discord.py 2.7.1 ile çevrimdışı doğrulandı: 65 test geçti.
Testler modal gönderiminde yeniden yetkilendirmeyi, uzun özel yanıtları, sayfalamayı,
Türkçe aramayı, sahipler arasında veri yalıtımını, silme onayı/iptali/zaman aşımını,
çift onayı ve eşzamanlı değişikliklere karşı korumayı da kapsar.
Paylaşım testleri kanal ayarı yokken çalışmayı, onayı, iptali, zaman aşımını,
yetkisiz erişimi, sabit kopyaları, teslim belirsizliğini ve şema geçişini de kapsar.
Brifing testleri boş arşivi, sahip yalıtımını, etiket filtresini, tür/durum sayılarını,
silinen kayıtları, sıralamayı, mesaj uzunluklarını ve yalnızca özel yanıtları kapsar.
Ekip testleri üyeye özel düzenleme/silmeyi, profil kanalından arşive erişimin reddini,
isteğe bağlı intent'i, karşılama filtresini ve eski verileri koruyan şema geçişini kapsar.
Temel bağlantı, arşiv, paylaşım ve brifing Raymond tarafından Discord'da doğrulandı.
Profil komutları da Raymond tarafından doğrulandı. Otomatik karşılama ve yeni
yedek komutlarının canlı Discord testi henüz doğrulanmadı. Yedek testleri tüm
tabloların geri dönüşünü, eski şemayı, WAL verisini, onayı, işlem kilidini, bozuk
yedeğin reddini ve dosyanın Discord'a yüklenmemesini kapsar.
`.github/workflows/tests.yml`, GitHub'a yüklendiğinde testleri otomatik çalıştırır;
bu uzak iş akışı henüz çalıştırılmış değildir.

## Sonraki aşama

Canlı akışı doğrulama ve portföy demosu. Yapay zekâ
özetleme ve karmaşık operasyon modülü mevcut MVP kapsamında değildir.

Kaynaklar: [discord.py kurulumu](https://pypi.org/project/discord.py/),
[komut ağacı ve interaction kontrolleri](https://discordpy.readthedocs.io/en/stable/interactions/api.html).
