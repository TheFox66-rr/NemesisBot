# Nemesis v0.7.0 — Yerel yedekleme ve geri yükleme

## Kurulum

1. Çalışan botu PowerShell'de Ctrl+C ile kapat. Eski sürüm yeni işlem kilidini bilmediğinden ilk geçişte bu adım gerekli.
2. Mevcut proje klasörünü yedekle. .env ve data/ klasörünü koru; özel yedeği GitHub'a yükleme.
3. ZIP içindekileri mevcut requirements.txt ve .env dosyalarının bulunduğu proje klasörüne birleştirerek kopyala. Kod dosyalarını değiştir, mevcut klasörü silme.
4. Yeni .env alanı veya bağımlılık yoktur. Mevcut paylaşım/profil/karşılama ayarlarını koru. Veritabanı şeması değişmez (3).
5. Başlat:

```powershell
python -m nemesis
```

## İlk yedeği al

Özel kanalında:

- /yedek al → yerel yedek oluşturur ve yalnızca sana dosya adını bildirir.
- /yedek listele → son 10 yedek adı.

Dosyalar bilgisayarda proje içindeki data/backups klasöründedir. Discord'a dosya yüklenmez. Arşiv, etiketler, paylaşım geçmişi/kopyaları ve profiller dahildir. Token/.env ve kod dahil değildir. Yedekler özel veridir, şifreli değildir.

Terminal alternatifleri (bot açıkken de yedek alınabilir):

```powershell
python -m nemesis --backup
python -m nemesis --list-backups
```

## Geri yükleme — yalnızca gerektiğinde

Güncel kayıtların yerini seçilen yedek anındaki veriler alır. Denemek için gerçek verilerini gereksiz yere geri alma. Önce botu Ctrl+C ile kapat. Ardından liste çıktısındaki tam dosya adıyla:

```powershell
python -m nemesis --restore-backup "nemesis-GERCEK-YEDEK-ADI.sqlite3" --confirm-restore
python -m nemesis
```

GERCEK-YEDEK-ADI bir yer tutucudur; --list-backups çıktısından tam adı kopyala. Dosya adı dışında klasör yolu kabul edilmez; yedek data/backups içinde olmalı. Yalnızca kendi güvenilir yedeklerini kullan.

Açık onay bayrağı olmadan geri yükleme yapılmaz. İşlem öncesinde mevcut durum ayrıca güvenlik yedeğine alınır. Bozuk/uyumsuz yedek reddedilir. Yeni bot çalışırken geri yükleme veya aynı klasörde ikinci bot başlatılması engellenir. .nemesis.lock dosyasını elle silme; kilit bot kapanınca serbest kalır.

## Sınırlar

Geri yükleme Discord mesajlarını geri getirmez veya silmez. Paylaşım geçmişi eski bir ana dönebilir; sonrasında /arsiv paylasimlar ve ekip kanalını kontrol et. Eski yedekler silinmiş kayıt/profilleri içerebilir. Aynı diskteki yedek tek başına disk kaybına karşı korumaz; gerektiğinde güvenli ayrı bir konuma kopyala. Otomatik yedek takvimi ve otomatik eski yedek temizliği yoktur.

65 çevrimdışı test başarılı. Geri yükleme, gerçek kullanıcı verileri yerine geçici test verileriyle doğrulandı. Yeni komutların canlı Discord testi henüz yapılmadı.
