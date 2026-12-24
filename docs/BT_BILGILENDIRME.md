# ShiftFlow Data Studio — BT bilgilendirme ve izin talebi

> Bu dosya, 10 Kasım 2026'da hazırlanan Claude Docs belgesinin depodaki kopyasıdır ([çevrimiçi sürüm](https://claude.ai/artifact/SNWxDGS6wLPHgfDkLRAbpQ)). Hazırlandığı tarihteki sürüm 3.9.0'dı. Sürüm ve test sayıları sonradan değişti; BT'ye göndermeden önce güncel `CHANGELOG.md` ve `docs/TEST_DURUMU.md` ile karşılaştırın.

## Özet

ShiftFlow Data Studio, depo vardiya raporlarını Excel'de elle hazırlama işini tekrarlanabilir bir akışa çeviren, şirket bilgisayarında yerel çalışan bir Windows masaüstü uygulamasıdır. Veri internete veya buluta gönderilmez; kaynak dosyalar yalnızca okunur, e-posta otomatik gönderilmez.

BT'den istenenler kısaca şunlar:

- İmzasız ShiftFlow.exe'nin kullanıcı klasöründen çalışmasına izin (veya antivirüs/SmartScreen beyaz listesi)
- Kullanıcı düzeyinde Görev Zamanlayıcı görevi oluşturma izni
- WMS masaüstü programında salt okuma amaçlı arayüz otomasyonu (menü, filtre, çalıştır tıklamaları) onayı
- Klasik Outlook üzerinden taslak oluşturma (COM) veya .eml dosyası kullanımı onayı
- Uzun vadede WMS'e salt okuma veritabanı/API erişimi değerlendirmesi

## Amaç ve iş ihtiyacı

Amaç, her vardiya ve gün sonunda elle tekrarlanan rapor hazırlama işini bir kez tanımlayıp sonra tek tıkla veya zamanlanmış olarak çalıştırmaktır.

Bugünkü durumda rapor şöyle hazırlanıyor: WMS programında rapor açılır, filtreler girilir, sonuç kaydedilmemiş bir Excel olarak gelir. Ardından veriler kopyalanır, temizlenir, formüller ve özet tablolar elle kurulur, sonuç e-postayla paylaşılır. Bu adımlar her seferinde aynıdır ama zaman alır ve hata yapmaya açıktır.

Beklenen fayda:

- Aynı raporun her seferinde aynı kurallarla, aynı biçimde üretilmesi
- Boşluklu/yazım farklı değerler, eksik sütunlar ve hatalı birleştirmeler gibi sorunların sessizce geçmeyip kullanıcıya gösterilmesi
- Elle yapılan kopyala-yapıştır ve formül işinin azalması
- Raporun geçmiş sürümlerinin yerel arşivde saklanması ve karşılaştırılabilmesi

Uygulama bir analiz platformu veya WMS'in yerine geçen bir sistem değildir; yalnızca kullanıcının zaten erişebildiği veriyle, kullanıcının yaptığı işi otomatikleştirir.

## Nasıl çalışır

Kullanıcı raporu bir kez adım adım kurar; uygulama bu adımları "akış" olarak saklar ve sonraki dönemlerde yeni veriyle aynı sırayla tekrar çalıştırır.

1. **Veriyi al:** Kaydedilmiş Excel/CSV dosyası, bir klasördeki dosyalar veya WMS'in açtığı kaydedilmemiş Excel çalışma kitabı okunur. Açık Excel, Excel'in kendi otomasyon arayüzü (COM) ile salt okunur.
2. **Dönüştür:** Temizleme, filtre, sütun ekleme, formül, birleştirme ve özet tablo adımları uygulanır. Her adımın sonucu ekranda önizlenir.
3. **Kontrol et:** Tanımlanan doğrulama kuralları çalışır. Eşleşmeyen birleştirmeler, eksik sütunlar ve benzer yazılmış değerler kullanıcıya uyarı olarak gösterilir.
4. **Raporu üret:** Sonuç yeni bir Excel dosyasına yazılır (toplam satırları, koşullu biçimlendirme dahil) ve yerel arşive kaydedilir.
5. **Paylaş:** İstenirse Outlook'ta ekli bir taslak e-posta oluşturulur veya .eml dosyası kaydedilir. Gönderme düğmesine kullanıcı basar.

Aynı akış iki şekilde tekrar çalıştırılabilir:

- **Elle:** Uygulamada pakete veya akışa tıklanarak.
- **Zamanlanmış:** Windows Görev Zamanlayıcısı uygulamayı komut satırı modunda (`ShiftFlow.exe --paket ... --donem ...`) başlatır. Bu mod pencere açmaz, sonucu yerel bir günlük dosyasına yazar.

**WMS otomasyonu (planlanan):** WMS'te raporun otomatik alınması için uygulama, kullanıcının yaptığı tıklamaları (rapor menüsü, filtre alanları, Çalıştır) Windows arayüz otomasyonuyla tekrarlayacaktır. İlk adım olarak salt okuma bir "uygunluk taraması" yapılır: yalnızca pencere ve düğme yapısı incelenir, alan içerikleri ve tablo verileri kaydedilmez. Bu özellik BT onayı olmadan devreye alınmayacaktır.

## Teknik yapı ve kod organizasyonu

Uygulama Python ile yazılmıştır, arayüz PySide6 (Qt) kullanır ve PyInstaller ile tek klasörlük bir Windows .exe paketine dönüştürülür.

Kod iki katmana ayrılmıştır. **Motor** (`shiftflow/engine`) tüm veri işlemeyi yapar ve arayüze bağımlı değildir; bu yüzden aynı akış hem pencereden hem komut satırından aynı sonuçla çalışır. **Arayüz** (`shiftflow/ui`) yalnızca motoru çağırır ve sonucu gösterir.

| Klasör / modül | Görevi |
| --- | --- |
| `engine/session.py` | Akış adımlarını yönetir, sonuçları önbelleğe alır, hatalı adımda geri alır |
| `engine/operations.py`, `expression.py` | Dönüşüm adımları ve formül dili |
| `engine/io.py`, `excel_live.py` | Dosya/klasör okuma; açık Excel'den COM ile salt okuma |
| `engine/excel_out.py` | Rapor Excel dosyasını yazar |
| `engine/library.py`, `archive.py`, `recovery.py` | Yerel SQLite kütüphane ve arşiv; çökme sonrası kurtarma |
| `engine/package.py`, `autorun.py` | Tekrar çalıştırılabilir rapor paketleri |
| `engine/mailer.py` | Outlook taslak / .eml oluşturma (göndermez) |
| `engine/wms_probe.py` | WMS penceresi için salt okuma uygunluk taraması |
| `shiftflow/cli.py` | Zamanlanmış çalışma için komut satırı girişi |
| `shiftflow/ui/` | Pencereler, diyaloglar, gösterge paneli, yardım |
| `tests/` | Sentetik veriyle otomatik testler |

**Test:** Otomatik testlerin tümü sentetik veriyle çalışır; gerçek şirket verisi kullanılmaz.

**Derleme:** .exe, GitHub Actions'ın Windows sanal makinesinde kaynak koddan derlenir. Derleme ortamına şirket verisi girmez. Kaynak kod ve derleme betikleri (`shiftflow.spec`, `requirements.txt`) BT incelemesine açıktır.

## Veri akışı, güvenlik ve gizlilik

Tüm veri kullanıcının bilgisayarında kalır; uygulama hiçbir veriyi internete, yapay zekâ servisine veya bulut sistemine göndermez. Tek ağ bağlantısı isteğe bağlı yeni sürüm denetimidir ve kullanıcı ekrandaki soruya "Evet" demeden (ya da Yardım menüsünden istemeden) kurulmaz: haftada bir `api.github.com` adresinden yalnız son sürümün numarası okunur. Kurum bunu `ShiftFlow.exe`'nin yanına konan `guncelleme.json` → `{"kapali": true}` dosyasıyla tümüyle kapatır.

```
WMS programı (kaydedilmemiş Excel) ─┐                  ┌─> Rapor Excel (her zaman yeni dosya)
                                    ├─> ShiftFlow ─────┤
Excel / CSV (dosya veya klasör) ────┘   (salt okur)    └─> Outlook taslağı / .eml (gönderen kullanıcı)
                                            │
                                            └─> Yerel depolama (%LOCALAPPDATA%)
Dış servisler (internet, bulut, YZ): veri gönderilmez; yalnız izin verilirse son sürüm numarası okunur
```

| Konu | Uygulamanın davranışı |
| --- | --- |
| Veri konumu | Akışlar, arşiv ve kurtarma dosyaları `%LOCALAPPDATA%\ShiftFlow` altında (SQLite ve yerel dosyalar) |
| Dışa veri çıkışı | Yok. Kurumsal veri varsayılan olarak harici yapay zekâ servislerine veya bulut sistemlerine gönderilmez |
| Kaynak dosyalar | Yalnızca okunur; kullanıcı onayı olmadan değiştirilmez. Rapor her zaman yeni bir dosyaya yazılır |
| Açık Excel | COM ile salt okunur; WMS'in açtığı çalışma kitabı kaydedilmez veya değiştirilmez |
| E-posta | Otomatik gönderim yok; Outlook taslağı veya .eml dosyası oluşturulur, gönderen kullanıcıdır |
| Kimlik bilgisi | Uygulama kodunda veya düz metin dosyada parola, token tutulmaz; WMS'e kullanıcının açık oturumu üzerinden erişilir |
| Günlükler | `calistirma_gunlugu.txt` yalnızca zaman, akış adı ve sonuç kodunu yazar; hücre değerleri yazmaz |
| WMS taraması | Salt okuma; yalnızca pencere ve düğme adları, alan içerikleri ve tablo verisi yok |
| Testler | Sentetik veri kullanılır |

İleride birden fazla kullanıcının ortak akış veya arşiv kullanması istenirse bu, harici bir VPS yerine şirket içi bir sunucuda kurgulanmalıdır. Bugünkü sürüm sunucu gerektirmez.

## Kullanılan bileşenler ve lisanslar

Tüm bileşenler açık kaynaklıdır ve ticari iç kullanıma izin veren lisanslara sahiptir; ücretli lisans gerekmez.

| Bileşen | Kullanım amacı | Lisans |
| --- | --- | --- |
| Python | Çalışma ortamı (.exe içine gömülü) | PSF |
| PySide6 (Qt) | Masaüstü arayüzü | LGPL v3 |
| pandas | Tablo verisi işleme | BSD |
| openpyxl | Excel dosyası yazma/okuma | MIT |
| python-calamine | Hızlı Excel okuma | MIT |
| pywin32 | Excel ve Outlook COM erişimi | PSF |
| pywinauto | WMS arayüz taraması ve otomasyonu | BSD |
| PyInstaller | .exe paketleme (yalnızca derlemede) | GPL, önyükleyici istisnalı |

PyInstaller'ın önyükleyici istisnası, paketlenen uygulamanın GPL kapsamına girmemesini sağlar. PySide6 dinamik bağlantıyla kullanıldığı için LGPL koşulları iç kullanımda ek yük getirmez. Kesin sürüm numaraları `requirements.txt` dosyasındadır.

## BT'den beklentiler

Pilot için ilk üç madde yeterlidir; kalanlar zamanlanmış çalışma ve WMS otomasyonu aşamasında gerekir.

| # | Talep | Neden gerekli | Ne zaman |
| --- | --- | --- | --- |
| 1 | ShiftFlow.exe'nin `Belgeler\ShiftFlow` klasöründen çalışmasına izin; antivirüs/SmartScreen beyaz listesi | .exe imzasızdır, engellenebilir | Pilot |
| 2 | Açık Excel'e COM ile salt okuma erişimi | WMS'in açtığı kaydedilmemiş raporu okumak için | Pilot |
| 3 | Klasik Outlook'ta COM ile taslak oluşturma; "Yeni Outlook" kullanılıyorsa .eml yolu | Raporu ekli taslak olarak hazırlamak için | Pilot |
| 4 | Kullanıcı düzeyinde Görev Zamanlayıcı görevi (yönetici yetkisi gerekmez) | Raporun belirli saatte kendiliğinden çalışması için | Zamanlama |
| 5 | WMS masaüstü programında arayüz otomasyonu onayı (menü, filtre, Çalıştır tıklamaları; veri yazma yok) | WMS raporunu elle açma adımını kaldırmak için | WMS otomasyonu |
| 6 | Gece/vardiya dışı çalışma için açık ve oturumu açık kalan bir bilgisayar (ekran kilidi politikası değerlendirmesi) | Arayüz otomasyonu oturum açıkken çalışır | WMS otomasyonu |
| 7 | İsteğe bağlı: kod imzalama sertifikası | SmartScreen/antivirüs uyarılarını kalıcı çözer | İsteğe bağlı |
| 8 | Uzun vadede: WMS veritabanına veya API'sine salt okuma erişim | Arayüz otomasyonundan daha güvenilir ve bakımı kolay | Gelecek |
| 9 | Çok kullanıcılı kullanım istenirse şirket içi sunucu (harici VPS değil) | Kurumsal veri içeride kalır | Gelecek |

BT'nin ayrıca karar vermesi beklenen konular:

- [ ] Kaynak kodun BT tarafından incelenmesi isteniyor mu?
- [ ] .exe'nin şirket içinde (BT'nin derlemesiyle) mi, GitHub Actions'ta mı derlenmesi tercih ediliyor?
- [ ] Ekran kilidi ve oturum politikası, gece çalışmasına izin veriyor mu?

## Riskler ve önlemler

| Risk | Etki | Önlem |
| --- | --- | --- |
| WMS ekranı değişir (güncelleme, beklenmeyen pencere) | Otomatik rapor alınmaz | Otomasyon beklenmeyen pencerede durur, tıklamaya devam etmez; ekran görüntüsü yalnızca yerelde saklanır; kullanıcı elle alma yoluna döner |
| İmzasız .exe | Antivirüs/SmartScreen engeller; kaynağı doğrulamak zor | Beyaz liste veya kod imzalama; kaynak koddan BT'nin kendisinin derlemesi mümkün |
| Hatalı veri raporda fark edilmeden kalır | Yanlış karar | Doğrulama kuralları, eşleşmeyen birleştirme ve eksik sütun uyarıları; hatalı birleştirmeler sessizce kabul edilmez |
| Yerel verinin bilgisayarda kalması | Cihaz kaybında veri erişimi | Veri yalnızca kullanıcı profilinde; mevcut disk şifreleme ve hesap politikaları geçerli |
| Tek kişiye bağımlı bakım | Kişi ayrılırsa destek zorlaşır | Kullanım kılavuzu, mimari belgesi ve testler kodla birlikte teslim edilir |
| Gece çalışması için açık oturum | Fiziksel güvenlik riski | Bilgisayar güvenli alanda; gerekirse yalnızca mesai içi zamanlama |

## Test durumu ve devreye alma planı

Otomatik testler Linux ortamında ve Windows bileşenlerinin taklitleriyle çalıştırılmıştır. Belge hazırlandığında gerçek Windows'ta henüz denenmemiş kısımlar şunlardı (güncel durum: `docs/TEST_DURUMU.md`):

- .exe paketinin Windows'ta açılması
- Açık Excel'den COM ile okuma
- Outlook taslağı oluşturma
- Görev Zamanlayıcı ile komut satırı çalışması
- WMS penceresinde pywinauto taraması

Bu maddeler, Windows deneme listesiyle (`docs/TEST_DURUMU.md`) pilot sırasında tek tek kontrol edilecektir.

Devreye alma adımları:

1. **Derleme:** .exe GitHub Actions'ta (veya BT tercih ederse şirket içinde) kaynak koddan derlenir.
2. **Kurulum:** Klasör `Belgeler\ShiftFlow` altına kopyalanır; yönetici kurulumu gerekmez.
3. **Pilot:** Tek kullanıcı, tek rapor, elle çalıştırma; Windows deneme listesi.
4. **WMS taraması:** BT onayı sonrası salt okuma uygunluk taraması çalıştırılır, özet sonuç BT ile paylaşılır.
5. **Zamanlama:** Pilot başarılıysa kullanıcı düzeyinde zamanlanmış görev kurulur.
6. **WMS otomasyonu:** Tarama sonucu uygunsa ve BT onaylarsa, rapor alma adımı otomasyona eklenir.

## Destek, bakım ve sorumluluk

Uygulamanın sahibi ve ilk destek noktası talep eden kullanıcıdır (Yusuf); BT'den sürekli geliştirme veya günlük destek beklenmez.

- **Belgeler:** Kodla birlikte `KULLANIM_KILAVUZU` (kullanıcı rehberi), `MIMARI` (kod yapısı ve tasarım kararları), `TEST_DURUMU` ve `CHANGELOG` teslim edilir.
- **Güncelleme:** Yeni sürüm aynı klasöre kopyalanarak kurulur; yerel akışlar ve arşiv korunur. Her sürümde testler yeniden çalıştırılır.
- **Kapsam:** BT onayı olmayan yeni özellikler (örneğin ağ erişimi, sunucu, otomatik e-posta gönderimi) eklenmez.
- **Sorun bildirimi:** Hata durumunda yerel günlük dosyası (hücre değeri içermez) incelenir; gerekirse BT ile paylaşılır.
- **Kaldırma:** `Belgeler\ShiftFlow` klasörü, `%LOCALAPPDATA%\ShiftFlow` klasörü ve varsa zamanlanmış görev silinerek tamamen kaldırılır; kayıt defterine kalıcı kayıt yazılmaz.
