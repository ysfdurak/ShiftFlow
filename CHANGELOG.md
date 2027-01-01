# Değişiklik günlüğü

## Yayınlanmadı

- **Düzeltme (motor, iki arayüz): `TARİH` ay ve gün taşmasını Excel gibi çözüyor.** Ay sonu için yazılan `TARİH([Yıl]; [Ay]+1; 0)` 11 ay çalışıp yalnız aralıkta uyarısız boş kalıyordu; artık 31.12 gelir. 31.02 gibi takvimde olmayan gün sonraki aya taşınır ve uyarıda yazar; tarih çıkmayan satırların sayısı da söylenir. Kayıtlı akışlarda da düzelir: boş kalan hücreler dolabilir. Test: `tests/test_tarih_tasma_ve_uslu_kod.py`.
- **Düzeltme (motor, iki arayüz): 10E5, 2E3 gibi kodlar sayıya dönmüyor.** Bütün kodları böyle olan sütun 1000000, 2000 okunuyor, 10E4 ile 1E5 aynı koda iniyordu. Yalnız rakam ve rakam+E+rakam olan sütun artık metindir; "1.5E5" ya da "1E+05" gibi değer varsa ölçüm sayılır, sayı okunur. 3.16.0 ve öncesinde kaydedilmiş akış eski okumayla koşar, şeritte yazar. 3.17.0'da kaydedilmiş akışta böyle bir sütun varsa dosya bağlanırken "sayı → metin" değişikliği görünür. Test: `tests/test_tarih_tasma_ve_uslu_kod.py`.
- **Düzeltme (motor, iki arayüz): bul ve değiştir öteki hücrelere dokunmuyor.** Kg sütununda 12,345 / 1,125 / 500 varken 500'ü 600 yapmak 12,345'i 12.345'e çıkarıyordu; aranan bulunamayınca da sütun metne dönüyordu. Artık yalnız eşleşen hücre değişir, sayı sütunu sayı, tarih sütunu tarih kalır. Sayı sütununa metin yazılınca (12 → "yok") sütun karışık türde kalır; Sırala bunu Excel gibi dizer: önce sayı ve tarih, sonra metin, en sonda boş. 15 haneden uzun kod metin kalır, son haneleri kaybolmaz. Test: `tests/test_bul_degistir_sayi.py`.
- **Düzeltme (motor, iki arayüz): doğru toplam "fark" çıkmıyor.** `[Net]+[Kdv]=[Brüt]` kayan nokta yüzünden doğru satırların dörtte birinde tutmuyordu. Sayılar artık Excel gibi 15 anlamlı haneye göre karşılaştırılır (formül, süzgeç, ölçüt, aralık kontrolü); 15 hanede aynı iki sayının farkı 0'dır. Bir kuruşluk gerçek fark yine görünür. Kayıtlı akışlarda da düzelir: "fark" sayısı azalabilir. Test: `tests/test_karsilastirma_15_hane.py`.

## 3.17.0 — 2026-12-29 (Excel'le aynı yuvarlama, korunan sıfırlar, bozuk CSV uyarısı)

Windows paketi: [Releases](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.17.0).

**Güncelleyince bakın:** yuvarlama kullanan raporda kuruş farkı görülebilir (yenisi doğrudur). Excel'den daha önce çevrilmiş hafta formüllerini yeniden yapıştırın. Baştaki sıfırı korunan sütunu olan yeni akışlar 3.16.0'da açılmaz.

- **Düzeltme (motor, iki arayüz): yuvarlama Excel'le aynı.** Kayan nokta yüzünden `AŞAĞIYUVARLA(2,30; 2)` 2,29, `YUKARIYUVARLA(1,10; 2)` 1,11, `YUVARLA(1,005; 2)` 1,00 veriyordu; artık 2,30, 1,10 ve 1,01. Eski akışlarda da düzelir: bu işlevleri kullanan raporda kuruş farkı görülebilir. Test: `tests/test_yuvarlama_excel.py` (32.001 tutar tam ondalık hesapla karşılaştırılır).
- **Düzeltme (motor, iki arayüz): Excel'den yapıştırılan hafta numarası.** `=HAFTASAY(A2)` uyarısız ISO haftasına çevriliyordu (1 Ocak 2027: Excel 1, ShiftFlow 53), `=WEEKNUM(…)` tanınmıyordu. Artık türüyle çevrilir: `HAFTASAY([Tarih]; 1)`. Türü yazılmayan `HAFTASAY([Tarih])` eskisi gibi ISO haftasıdır; daha önce Excel'den çevrilmiş formüller değişmez, gerekiyorsa yeniden yapıştırın. `HAFTANINGÜNÜ` 3 ve 11–17 türlerini tanır; eskiden bunlar uyarısız 1 sayılıyordu. Test: `tests/test_hafta_excel.py`.
- **Düzeltme (motor, iki arayüz): telefon süzgecinde yazım farkı.** Hücre `0532 519 94 87` iken `05325199487` ya da `5325199487` yazılan "eşittir" süzgeci bulamıyor, "eşit değildir" satırı sessizce bırakıyordu. Başlığı telefon diyen (telefon, tel, GSM, cep, faks, phone, mobile…; hücrelerin %90'ı telefonsa iletişim, irtibat, contact) ve değerleri telefon olan sütunda boşluk, baştaki sıfır ve `+90` gözetilmez: süzgeç, liste, "içerir", koşullu sütun, bul/değiştir, formül, Eşleştir ve Birleştir. Dahilisi farklı numaralar ayrıdır. Başlıkta kod, stok, cari, sicil ya da ürün varsa eşitlenmez. Öteki sütunlarda birleştirme yok, "3 satırda aynı numara başka yazılmış: 0532 519 94 87" yazılır. Değer sütunda hiç geçmiyorsa "eşit değildir" ve listede de uyarı çıkar. Test: `tests/test_telefon_ve_serit.py`.
- **Düzeltme (motor, iki arayüz): eski akışın şeridi yalnız sonuç değişecekse çıkıyor.** Farkı taşıyan sütun akışta kaldırılıyorsa şerit yoktur. Eski akışın ilk hesabı 100.000 satırda 3.16.0 ile aynı sürede biter.
- **Düzeltme (motor, iki arayüz): telefon ve kodda baştaki sıfır silinmiyor.** `0532 676 39 86` gibi boşluklu numara sayıya çevrilip `5326763986` oluyordu, `+90 532 …` da `+` işaretini yitiriyordu. Sütunda baştan sıfırlı, en az iki haneli tam sayı görünümlü tek değer varsa sütun metindir; `0`, `0,5`, `0.75`, `+15` sayı kalır. Aynı numaranın boşlukları farklı yazılmışsa Eşleştir ve Birleştir'de yine eşleşir; öteki tabloda sayı olarak duruyorsa sıfırsız karşılaştırılır ve not düşülür. Test: `tests/test_zor_veri_27_ara.py`.
- **Değişiklik (motor, iki arayüz): akış dosyası okuma sürümünü taşıyor (`reading`).** 3.16.0 ve öncesinde kaydedilmiş akışta bu alan yoktur; akış baştaki sıfırları atan eski okumayla koşar ve sonucu değişmez (`SOLDAN`, `UZUNLUK`, "ile başlar", bul ve değiştir dahil). Ekranda "Bu akış baştaki sıfırları atarak okuyor. Yeni okumaya geçir" yazar; geçiş neyin değişeceğini önce gösterir ve geri alınır. I/i harf eşleşmesi de eski kuralla kalır; yeni kural bu veride başka sonuç verecekse aynı satırda örnek ve satır sayısıyla yazar ("'kit-3' ile 'KIT-3' eşleşmiyor: 40 satır"), geçiş ikisini birlikte yeniler. Fark yoksa şerit çıkmaz. Yeni akışlar yeni okumayı kullanır. Baştaki sıfırı korunan sütunu olan yeni akış biçim 4 yazar: 3.16.0 onu "daha yeni bir ShiftFlow sürümüyle kaydedilmiş" diyerek açmaz, yanlış sonuç vermez. Öteki yeni akışlar biçim 3 kalır ve eski programda açılır. Test: `tests/test_zor_veri_27_ara.py`, `tests/test_okuma_surumu_ekran.py`.
- **Düzeltme (motor, iki arayüz): CSV'de başlık ilk satırda olmak zorunda değil.** Üstteki rapor adı, tarih ve `Şirket;1000` gibi bilgi satırları Excel'deki gibi atlanır ve söylenir. İlk satırı başlık sayarak kaydedilmiş akış eski sütunlarını görür.
- **Değişiklik (motor, iki arayüz): gereksiz uyarı azaldı, eksik satır sayısı doğru.** Kapanmayan tırnağın yuttuğu satırlar da "atlanan" sayısına girer ("1" yerine 12). Boş son hücrelerin ayracını yazmayan programın dosyası, kanıt varsa uyarı değil not alır. Adresteki virgüller ayraç uyarısı çıkarmaz. I/İ uyarısı yalnız sonuç gerçekten belirsizken çıkar; yalnız I/i farkıyla eşleşen anahtar (`kil` = `KIL`) not olarak yazar. Çok sayıda farklı kodda eşitlik filtresi ve Eşleştir hızlandı. Ortak paket 2.3.0.
- **Düzeltme (motor, iki arayüz): bozuk CSV sessizce okunmuyor.** Bir satırın alan sayısı başlıktan fazlaysa (tırnaksız adresin içindeki virgül gibi) sütunlar kayıyor, sona "Sütun N" ekleniyor ve hiçbir uyarı çıkmıyordu. Artık bu satırlar alınmaz; uyarıda sayısı, ilk satır numarası, satırların kendisi ve bütün toplamların o kadar eksik olduğu yazar. Sonu eksik satır boş hücreyle alınır ve söylenir. Satırların çoğu fazla alanlıysa ya da tırnak kapanmıyorsa dosya nedeni yazılarak geri çevrilir. Ayraç, üstte rapor adı ve ondalık virgül varken de doğru bulunur. Karar ortak pakette (`ice_aktarma.py`). Test: `tests/test_zor_veri_27_ara.py`.
- **Düzeltme (motor, iki arayüz): Eşleştir (DÜŞEYARA) I ve İ harfinde de büyük/küçük harf farkını gözetmiyor.** `IST-01` ile `ist-01`, `KIT-3` ile `kit-3` eşleşmiyordu. İki yazım Türkçe küçültmeyle ya da düz küçültmeyle eşitse aynıdır; `KIL` ile `KİL` ayrı kalır. Aynı kural formül aramalarında, ölçütlü işlevlerde, `=` karşılaştırmasında, BUL'da, filtrede ve "hücrenin tamamını değiştir"de geçerli. Listede iki koda da uyan değer (`kil`) uyarıda yazar. Test: `tests/test_zor_veri_27_ara.py`.
- **Düzeltme (masaüstü): "Rapor oluştur" düğmesi yarım görünmüyor.** Qt, şeridin köşesindeki düğmeleri sekme yüksekliğine kırpıyordu; yazının altı kesikti. Seçili sekme altı çizgili, dönem ve vardiya kutuları aynı görünümde. Test: `tests/test_ui_view.py`.
- **Düzeltme (motor, iki arayüz): grafik donmuş başlık satırına binmiyor.** Excel'de bölme çizgisi grafiğin başlığının üstünden geçiyordu; grafik ilk veri satırından başlar. Test: `tests/test_stage2_4.py`.
- **Düzeltme (İngilizce arayüz):** posta ayarında "at most 20 row" artık "rows".

## 3.16.0 — 2026-12-24 (yeni sürüm haberi, hazır rapor önerisi)

Windows paketi: [Releases](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.16.0).

- **Yeni (masaüstü): yeni sürüm haberi.** İlk açılışlarda ekranın üstündeki şerit "Haftada bir yeni sürüm var mı diye bakılsın mı?" diye sorar. "Evet" denirse haftada bir bakılır, yeni sürüm varsa şeritte yazar (indirme sayfasını aç / daha sonra / bu sürümü atla). İzin verilmeden ağa çıkılmaz, veri gönderilmez, program kendini değiştirmez. Yardım menüsünden elle denetlenir ve kapatılır; kurum `guncelleme.json` ile kaldırır. Test: `tests/test_guncelleme.py`.
- **Düzeltme (İngilizce arayüz): "Rapor oluştur" pencereleri de İngilizce.** Gerçek Windows'ta kaynak denetiminde "Yeniden tara", "Durum", posta ayarında "Gizli:", "Vardiya" ve çıktı klasöründe "ShiftFlow Raporları" Türkçe kalıyordu. Aynı kökten 100'ün üstünde ileti çevrildi: silme soruları, arşiv, çöp kutusu, sütun bilgisi, formül ve eşleştirme uyarıları (motor iletileri tarayıcı demosunda da). "Bilgi:" artık "Cc:". Kullanıcının "Tarih" adlı sütunu iletide "Date" yazılmıyor. Türkçe arayüz, kayıtlı akış ve arşiv anahtarları değişmedi. Yeni tarama kaynak kodu okur, pencere açmaz: `tools/dil_statik.py`. Test: `tests/test_dil_statik.py`, `tests/test_ui_dil_tarama.py`. (Windows denemesi, 24 Aralık 2026.)
- **Yeni (masaüstü): hazır rapor önerisi masaüstünde de var.** Dosya, klasör, pano ya da açık Excel'den veri gelince demodaki kutunun aynısı çıkar: "'Tutar' toplamı, her 'Depo' için ayrı". "Kur ve Excel'e aktar" özeti kurup yalnız dosya yerini sorar. Kural tek yerde (`shiftflow/engine/suggestion.py`), iki arayüz aynı adımları kurar. Test: `tests/test_ui_oneri.py`.
- **Yeni (tarayıcı demosu): kendi dosyanla ilk rapor iki işlemde.** Dosya gelince sütunlara bakılıp tek bir özet önerilir ("Tutar toplamı, her Depo için ayrı"); "Kur ve Excel'e aktar" özeti kurup indirir. Önce en az beş işlemdi. Toplam satırı çıkarılır, birleştirilmiş hücre doldurulur, tekrarlı satır yalnız dosyada kayıt numarası varsa atılır; hepsi kutuda yazar ve tek ↶ ile geri alınır. Yazım farkı uyarısı varsa Excel kendiliğinden inmez. Uygun sütun yoksa öneri çıkmaz. Test: `tests/test_web_oneri.py`. (Portföy denetimi SHI-05.)
- **Düzeltme (tarayıcı demosu): dosya penceresi `.xls` de seçtirir.** Adı `.xls`, içi web sayfası olan dosya okunuyordu ama pencerede seçilemiyordu; gerçek eski Excel dosyasında ne yapılacağını söyleyen ileti çıkar.
- **Yeni (motor, iki arayüz): adı `.xls`, içi web sayfası olan dosya okunur.** WMS ve ERP ekranlarının indirdiği bu dosyalarda "Excel dosyası okunamadı" yazıyordu. En büyük tablo okunur ve bu söylenir. Parolalı, yarım inmiş, Excel olmayan ve eski XML biçimindeki dosyada ileti nedeni ve ne yapılacağını yazar. Test: `tests/test_dosya_turu.py`. (Portföy denetimi SHI-06.)
- **Düzeltme (İngilizce arayüz, iki arayüz): sayı sırası.** "3.000 satırın ilk 200 satırı" "first 3,000 of 200 rows", birleştirme uyarısında "100 yerine 160 olacak" ters çevriliyordu. Tarayıcı demosunda hata iletileri, tablo başlığındaki sütun türü ve vardiya gününün tarihi de İngilizce. Test: `tests/test_web_dil_iletileri.py`. (Portföy denetimi SHI-04.)
- **Düzeltme (masaüstü): üstünde rapor adı olan Excel doğru okunur.** "Veri al", klasörden alma ve otomatik çalıştırma ilk satırı ("Aylık Depo Maliyeti") sütun adı yapıyordu; tarayıcı demosu doğru okuyordu. İkisi artık aynı yolu kullanır ve başlığın kaçıncı satırda bulunduğu yazar. Kayıtlı akış eski sütun adlarını bekliyorsa dosya eskisi gibi okunur, akış bozulmaz.
- **Düzeltme (motor, iki arayüz): #YOK ve #BAŞV! hücreleri söylenir.** Uyarısız boş sayılıyor, toplam eksik çıkıyordu. Kaynak adımında ve Excel'in Uyarılar sayfasında sütun, hücre sayısı ve satır yazar. `.xls` dosyada denetlenmez.
- **Düzeltme (motor, iki arayüz): başlıksız listede ilk kayıt sütun adı olmuyor.** Önceki düzeltme yalnız sayısı metninden çok olan listede çalışıyordu; artık satır, altındaki satırlarla sütun sütun karşılaştırılır. CSV ve yapıştırılan veri de böyle. Test: `tests/test_dosya_okuma_denetim.py`. (Portföy denetimi, 23 Aralık 2026.)

- **Düzeltme (İngilizce arayüz): örnek de İngilizce.** İngilizce demo ve masaüstünde "Örneği aç" sütunları, bölgeleri, vardiyaları, ekipleri ve posta metnini Türkçe gösteriyordu. Artık ayrı İngilizce örnek var (`ornekler/en/`, `ornekler/ornek_ingilizce.py` Türkçesinden üretir; sayılar aynı). Tarayıcıda adım menüsünün açıklaması yarı İngilizce çıkıyordu ("Seçilen columnsların hepsi…"): önce bütün metin çevriliyor, sonra ilk cümlesi alınıyor. Dosya adı ve posta alanları İngilizcede `{flow} {date} {shift}`; eski Türkçe adlar da çalışır. "Koşullu" adımın etiketi `= EĞER(` yerine `= IF(`. Test: `tests/test_ingilizce_ornek.py`, ekran testinin `turkce` bölümü.
- **Düzeltme (İngilizce arayüz, ikinci tur):** pivotta "Genel Toplam" ekranda Türkçe kalıyordu (Excel'de doğruydu), rapor dosyasının adına "Akşam" giriyordu, "Report created" iletisi "84.711 rows" yazıyordu. Aynı kökten: arşiv ve gösterge paneli satır sayıları, mail taslağının hazır metni, sayıları ve tarihleri de İngilizce. Arşiv anahtarı ve vardiyaya göre alıcı ayarı değişmedi. Test: `tests/test_ui_dil.py`. (Gerçek Windows, düzeltilmiş paket, 23 Aralık 2026.)
- **Düzeltme (masaüstü, İngilizce arayüz): gerçek veriyle Windows denemesinde kalan Türkçeler.** "Al" ve "İptal" düğmeleri, "hepsi", "Sayfalar", "Yeni iş akışı" (dosya adına giriyordu), vardiya adları, özetin sütun ve veri kümesi adı ("Quantity (Toplam)", "- Özet") çevrildi. Satır sayısı "84,711", dönem ve veri tarihi "1 Nov 2011" yazılır. Dil taraması artık kısa sözcükleri, sayı kutusu metinlerini, dosya alma ve ilerleme pencerelerini de okur. Test: `tests/test_ui_dil.py`, `tests/test_ui_dil_tarama.py`. (84.711 satırlık İngiltere satış verisi, 23 Aralık 2026.)

## 3.15.0 — 2026-12-23 (ABD dosyaları, tam İngilizce arayüz, gerçek rapor düzenleri)

Windows paketi: [Releases](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.15.0).

- **Düzeltme (motor, iki arayüz): grafik başlığı ve göstergesi çubukların üstüne binmiyor.** Dosyada "üst üste bindirme" ayarı yazılmadığı için gerçek Excel başlığı en uzun çubuğun, göstergeyi son grubun üstüne koyuyordu; LibreOffice ayrı çizdiği için testte görünmüyordu. Çok serili yatay çubuk grafiği de yükseldi. Test: `tests/test_output_format.py`. (Windows denemesi, 22 Aralık 2026.)

- **Düzeltme (masaüstü, İngilizce arayüz): işlem penceresinin başı.** "Working dataset:: Toplama (adım 4)" yazıyordu; artık "Working dataset: Toplama (step 4)". Test: `tests/test_ui_dil.py`. (Windows denemesi, 22 Aralık 2026.)

- **Düzeltme: İngilizce pencerede sayı ve tarih İngilizce yazılır.** Önizleme tablosu, özetler ve pano "1.250,5" ve "02.03.2026" gösteriyordu; panoya kopyalanan "1250,5" İngilizce Excel'de metin oluyordu. Artık "1,250.5", "2 Mar 2026", "Yes/No" (`tests/test_ui_dil.py`).

- **Düzeltme (motor, iki arayüz): ABD'den gelen CSV sessizce yanlış okunmuyor.** "1,234" 1,234 sayılıyor, "1.5" ile aynı sütundaki "1.234" 1234 oluyor, "1/25/2024" 25 Ocak iken altındaki "1/2/2024" 1 Şubat okunuyordu. Sayı yazımı ve gün-ay sırası artık sütun için bir kez, dosyanın geneline bakılarak belirlenir. 533 gerçek CSV'de pandas'la fark 638 sütundan 2 sütuna indi; kalan ikisi değerden anlaşılamayan tarihtir ve İngilizce dosyada uyarıyla söylenir. Türkçe dosyalarda sonuç değişmedi. "(1.250,00)" eksi tutar olarak okunur.
- **Düzeltme: İngilizce arayüz baştan sona İngilizce.** Masaüstü penceresi 100 gerçek dosyayla sürüldü: "Veri al" başlığı, sütun tipleri, hata penceresinin başlığı, başlıksız sütun adı (Column 3) ve Excel'deki uyarı/adım metinleri Türkçe kalıyordu. İngilizce Excel'de tarih "3 May 2001" yazılır. Bir dilde kaydedilen akış öbür dilde de açılır.
- **Düzeltme (motor, iki arayüz): CSV okuma ortak pakette.** Tek sütunda "1,5" iki sütuna bölünmez; Excel'in `sep=;` satırı veri sayılmaz.

- **Gerçek dosya denemesi (606 iş kitabı, 1.017 sayfa): toplamlar ve başlıklar.** Bölüm sonundaki toplamlar ve altındaki illerin toplamı olan bölge satırları da, sayıları doğrulanırsa, "toplam satırı var" uyarısına girer ve "Toplam satırını çıkar" adımıyla çıkar; önce yalnız dosyanın dibine bakılıyordu. İki satırlı başlık ("Krediler" altında "Kamu, Özel") tek başlıkta birleşir. Başlığı olmayan sayı listesinde ilk veri satırı sütun adı yapılmaz. Test: `tests/test_gercek_veri.py`.

- **Düzeltme (motor, iki arayüz): birleştirilmiş hücreli dosya uyarısız eksik toplanmıyor.** Bölge adı üç satıra birleştirilmiş raporda yalnız ilk satır o bölgeye sayılıyordu (60 yerine 10). Kaynak adımı artık sütunu ve boş kalan hücre sayısını yazar, "Aşağı doldur" eklenince uyarı kalkar; tarayıcı demosunda tek tıkla eklenir. Birleştirilmiş tutar hücresi için uyarı verilmez: aşağı doldurulursa toplam şişer. Açık Excel penceresinden okunan raporda ve .xls dosyada denetlenmez. Test: `tests/test_birlesik_hucre.py`.

## 3.14.1 — 2026-12-22 (güvenlik ve eksik uyarı düzeltmeleri)

Windows paketi: [Releases](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.14.1). 3.13.0 ve 3.14.0'ın Windows paketi ayrıca yayımlanmadı; bu paket ikisini de içerir.

- **Test: ekran testi şablon kopyası yenilendi.** `kayma` bölümü artık ortak geri bildirim düğmesi üst çubuğa yer tutucusuz girerse bulgu verir; bu projede düğme yok, bulgu yok. (20 Aralık 2026.)
- **Test: ortak ekran testi her PR'da.** `tests/ekran/ekran.json` (giriş, boş başla, örnek akış ve adım menüsü TR/EN 360 ve 1366 px; TR/EN sayı eşitliği; Excel çıktısında metin sayı ve `undefined` denetimi) `web.yml`'de geliştirme sunucusuyla koşar; şablon kopyası yenilendi. (Kullanıcı kararı, 19 Aralık 2026.)
- **Düzeltme (tarayıcı demosu): dar ekranda ve geniş yazı tipinde düğmeler taşmıyor.** Önizleme başlığındaki düğmeler (Akışı indir/yükle, Excel'e aktar) 360 px'te ekrandan 28 px taşıyordu; "Seçili kaynağı yeni dosyayla değiştir" kendi kutusundan 15 px taşıyordu. Araç satırı alt satıra iner, geniş düğmenin yazısı sarılır. Ekran testinin CI'daki ilk koşusunda bulundu (Linux yazı tipi).
- **Düzeltme (motor, iki arayüz): kaynak dosyadaki "=" ile başlayan metin Excel çıktısında formüle dönüşmüyor (formül enjeksiyonu).** CSV ya da Excel hücresindeki `=cmd|' /C calc'!A0` veya `=HYPERLINK(...)` çıktı kitabında çalışan formül olarak yazılıyordu; artık veri, sütun adı, Uyarılar ve Rapor bilgisi sayfaları metin olarak yazılır. Bilerek yazılan formüller (Toplam satırındaki SUBTOTAL, "Excel'de hesaplanacak sütun") değişmedi. Test: `tests/test_on_test_18_ara.py`. (Ön test, 18 Aralık 2026.)
- **Düzeltme (tarayıcı demosu): geniş ekranda tablo sığarken "→ 6 sütun daha" yazmıyor.** İpucu sütunların sayfa kenarına uzaklığını ölçüyordu; tablo sağ sütunda durunca bütün sütunları gizli sayıyordu. Artık ekran konumuyla ölçülür. Test: `tests/test_web_on_test_18_ara.py`. (Ön test, 18 Aralık 2026.)
- **Düzeltme (motor): CSV adıyla verilen program ya da resim dosyası tablo sanılmıyor**, "Metin dosyası değil ya da bozuk" yazar. Excel'in "Unicode metin" (UTF-16) kaydı okunur. Binlerce kez iç içe akış dosyası ham Python hatası yerine "geçersiz JSON" der. (Hoyrat testi, 17 Aralık 2026.)
- **Düzeltme (motor, iki arayüz): çıktıyı besleyen veri kümelerinin uyarıları da kitapta.** Çıktıya yalnız özet sayfalar seçildiğinde, onların girdisindeki uyarı (örnek akışta "14 satırda sıfıra bölme oluştu") "Uyarılar" sayfasında, adımları da "Rapor bilgisi"nde yoktu; ekranda görünüyordu. Artık girdi veri kümeleri ve DÜŞEYARA tabloları hesap sırasıyla yazılır; dışa aktarılan veri sayfaları değişmez. Windows denemesinde bulundu. Test: `tests/test_uyari_girdiden.py`.

## 3.14.0 — 2026-12-15 (masaüstü ve tarayıcı demosu eşitlendi)

Windows paketi ayrıca yayımlanmadı; değişiklikler [v3.14.1](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.14.1) paketinde.

- **Karar (15 Aralık 2026): masaüstü ve tarayıcı demosu her zaman eşit.** Gerekçe `docs/kararlar.md`. Koruma: `tests/test_esitleme.py::test_motorun_her_adimi_demoda_var` motora eklenen bir adımın demoda formu yoksa CI'ı durdurur; `test_masaustu_ve_demo_ayni_ek_sayfalar` iki yolun Excel kitabını (Türkçe ve İngilizce) karşılaştırır.
- **Yeni (tarayıcı demosu): masaüstündeki 15 adım.** Sütun seç, Yeniden adlandır, Tip dönüştür, Bul ve değiştir, Boş satırları kaldır, Aşağı doldur, Boşları doldur, Sütunlara böl, Sütunları satırlara çevir, Dönem filtresi (dönem formdan seçilir; masaüstünde araç çubuğundan), Kural tablosu, Excel'de hesaplanacak sütun (formül Excel çıktısına formül olarak yazılır), Kopya, Birleştir, Alt alta ekle. Hepsi düzenlenebilir; İngilizce arayüzde Türkçe metin kalmaz. Testler: `tests/test_web_esitleme.py`.
- **Yeni (tarayıcı demosu): çok koşullu filtre (M72).** Filtre ve Koşullu sütunda "+ Koşul ekle" ve "Tüm koşullar (VE) / Koşullardan biri (VEYA)"; önceden yalnız tek koşul vardı ve masaüstünde kurulan çok koşullu adım demoda düzenlenemiyordu.
- **Yeni (motor, iki arayüz): formülde `%` (M74).** Excel'deki gibi sonek: `[Adet]*10%` = adetin onda biri, `[Adet]*[Oran]%`. Önceden "/100 yazın" hatası veriyordu.
- **Değişiklik (masaüstü): Excel çıktısı demoyla aynı.** "Rapor bilgisi" sayfası (oluşturma anı, kaynaklar, veri dönemi, adımlar, aralık dışı satırlar) masaüstünde de yazılır; "Uyarılar" sayfası yalnız yazım uyarılarını değil bütün adım uyarılarını (eşleşmeyen kimlik, doğrulama…) taşır. İngilizce arayüzde sayfa ve etiketler İngilizce (Warnings, Report info, Total). Rapor ayarları'ndaki kutu artık ikisini birlikte açar/kapatır; kurum şablonu seçiliyse ayar yapılmadıkça kapalıdır (şablonun sayfa listesi habersiz değişmez). Demoda da aynı ayar geçerli.
- **Düzeltme (motor): ayırıcıda "space".** İngilizce masaüstünde ayırıcı listesindeki "space" seçilince "space" metniyle bölünüyordu; artık boşluk sayılır (Türkçede "boşluk" gibi).

## 3.13.0 — 2026-12-15 (vardiya günü, TOPLAM satırı, tarama düzeltmeleri)

Windows paketi ayrıca yayımlanmadı; değişiklikler [v3.14.1](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.14.1) paketinde.

- **Ürün kararları (15 Aralık 2026; gerekçeler `docs/kararlar.md`).** Örnek raporda Adet/Saat artık toplam adet ÷ toplam saat (satır oranlarının düz ortalaması değil). Tarih filtresi ve Dönem filtresi "vardiya günü" ile çalışabilir (gün 07:00'de başlar, gece vardiyası bölünmez) ve 'bugün' / 'dün' kabul eder. Dosyanın dibindeki TOPLAM satırı uyarılır, tek tıkla akışın ilk adımı olarak çıkarılır (yeni adım: "Toplam satırını çıkar"). Excel'de toplanmayacak oran sütunu adındaki "/" yerine formülünden anlaşılır ("Giriş/Çıkış Adet" toplanır). Rapor ayarları'ndan "Uyarılar" sayfası kapatılabilir. Masaüstü İngilizce arayüzde "1,000" bin okunur. Tarayıcı demosu akışın adımlarını bu tarayıcıda saklar (veri saklanmaz); açılışta devam edilir ya da silinir.

- **Düzeltme: Excel çıktısında kontroller, dönem, dosya adı ve sayı biçimi (çok gözlü tarama ciddiyet 1: M15, M16, M40, M70, M77).** Dışa aktarılan kitap çalıştırma bilgisi taşımıyor, 'Hata %' 0–10 kuralını sağlamayan satırları işaretlemiyordu. Artık Doğrula'nın aralık kontrolleri Excel'in kendi koşullu biçimiyle aralık dışı hücreyi kırmızı boyar (masaüstü de); demonun kitabında "Uyarılar" sayfası bütün adım uyarılarını (eşleşmeyen 21 kimlik, doğrulama) taşır ve yeni "Rapor bilgisi" sayfası oluşturma anını, kaynakları, veri dönemini, örnek verinin vardiya gününü, her adımı durumuyla ve aralık dışı satırların Excel satır numarasını yazar (önizlemenin 175. satırı Excel'de 176: başlık satırı). Her dışa aktarma `ShiftFlow_rapor.xlsx` adını alıyordu; artık verinin günüyle (`ShiftFlow_rapor_2026-11-02.xlsx`), yazdırma alt bilgisinde "Veri dönemi: …" (tablonun 1. satırı başlık kalır; masaüstü de). Personel listesi gibi toplanacak sayı sütunu olmayan sayfaya boş "Toplam" satırı yazılmıyor. Sayı biçimi veriden: YUVARLA(…; 3) sonucu "#,##0.000" (önceden 0,41 görünüyordu), Adet/Saat "#,##0.0"; yuvarlanmamış ve ortalama sütunları en çok 2 ondalık; önizleme de aynı ondalığı gösterir. Masaüstü kitabının sayfa listesi değişmedi ("Rapor bilgisi" yalnız demoda; masaüstünde kurum şablonuna sayfa eklemek ayrı karar). Testler: `tests/test_cok_gozlu_c1.py` (`test_excel_kontroller_donem_ve_dosya_adi`, `test_ondalik_sayisi_veriden_ortalama_en_cok_iki`); `test_upload_csv_and_xlsx` yeni sayfaya göre güncellendi.
- **Yeni / Düzeltme (tarayıcı demosu): adım düzenleme, çoklu hesaplama, tarih gruplama ve form denetimleri (çok gözlü tarama ciddiyet 1: M20, M28, M32, M45, M67, M75, M80).** Var olan adım değiştirilemiyordu (yalnız Kapat ↑ ↓ Sil); artık "Düzenle" (ya da adıma çift tıklama) formu adımın girdisindeki sütunlarla ve kayıtlı değerlerle açar, "Kaydet" adımı yerinde değiştirir. Demo formunun gösteremediği adım (birden çok koşul/kontrol) için ne yapılacağı söylenir. Grupla tek değer sütunu ve tek hesaplamaya izin veriyordu (örnek "Personel performansı" arayüzde kurulamıyordu); artık "+ Hesaplama ekle" ile sütun + hesaplama + sonuç adı satırları. Pivot ve Grupla'da "Tarih alanını grupla" (Gün, Hafta, Ay, Saat…): önceden Tarih satır alanı her zaman damgasını ayrı satır yapıyordu (183 satır); adım etiketi "· tarih: gün" yazar. Değer alanı varsayılanı "Tarih" (form varsayılanla hata veriyordu) yerine ilk sayısal sütun; "Adet" seçeneği "Adet (satır sayısı)" yazılır, sayı olmayan sütun iletisi de satır saydığını söyler. Var olan adla (harf ya da baştaki/sondaki boşluk farkıyla da) yeni özet sessizce "Bölge özeti 2" ya da ayrı "bölge özeti " oluyordu; artık açık iletiyle reddedilir. Doğrula'da "En az 10 / En çok 5" bütün satırları dışarıda sayıyordu; artık "aralığı ters" diye reddedilir (motor, masaüstü de). Excel'den kopyalanan "=YUVARLA(…)" formülünün etiketi "C19 = =YUVARLA" yazıyordu; "=" atılır. Testler: `tests/test_web_ciddiyet1.py` (`test_grupla_birden_cok_hesaplama_ve_ad_cakismasi`, `test_pivot_tarih_gunluk_ve_varsayilan_sayisal_deger`, `test_adim_duzenlenir_ve_form_denetimleri`), `tests/test_cok_gozlu_c1.py::test_ters_aralik_formul_esittiri_ve_sayi_olmayan_deger_iletisi`; `web/e2e_test.py` yeni Grupla formuna göre güncellendi.
- **Düzeltme: iletiler, örnek gün düğmeleri ve etiketler (çok gözlü tarama ciddiyet 1: M5, M34, M43, M46, M51, M52, M53, M54, M65, M71).** Karşılamadan yüklenen boş ya da bozuk dosya yalnız `alert()` ile bildiriliyordu (otomasyonda ve bazı tarayıcılarda iz bırakmıyordu); artık sayfada "Dosya yüklenmedi." kutusu. Boş CSV "Yapıştırılan içerik boş" diyordu; artık "Dosya boş: 'empty.csv'". Yalnız başlık satırı olan dosya "0 satır ✓" yükleniyordu; kaynak adımı artık "0 veri satırı" diye uyarır. Adım silme/taşıma ya da formül yazımında eksik sütun hatası "Rapor biçimi değişmiş olabilir… yeni dosyada" diyor, adım açıklamasını iki kez yazıyordu; artık bağlama göre: "Bu değişiklik 'Personel performansı' veri kümesini bozuyor: özet 'Ad Soyad', 'Ekip' sütunlarını kullanıyor…", "Sütun bulunamadı (4. adım): 'Adet/Saat'. … sütunu üreten adım bundan sonra geliyor…", "Bunu mu demek istediniz: 'Toplanan Adet'?" (adım açıklaması ayrıntıda; masaüstü de aynı motoru kullanır). Eşleştir'in tekrar eden anahtar uyarısı "örn. p004" yerine tablodaki yazılışı ("P004") gösterir. Filtre adımındaki yazım uyarısı "ayrı gruplar olarak hesaplar" demez ("filtre bu yazılışları aynı değer saymaz; koşul bazı satırları kaçırabilir"). "Düzelt" bildirimi adımın nereye eklendiğini söyler ("'Vardiya verisi' akışına 7. adım olarak…"). Demoda: örnek verinin günü baştan ve vardiya günü olarak yazılır ("Şu an: 02.11.2026 vardiya günü (07:00 → ertesi gün 07:00)"); "Yeni günün verisiyle çalıştır" yerine "Örnek veri: ertesi gün →" ve "← Önceki gün", çalışırken kapalı (çift tıklama iki gün atlatıyordu); yalnız örnek veriyle dolu kaynakları değiştirir, kişinin bağladığı dosyayı ezmez; kendi kaynağı için "Seçili kaynağı yeni dosyayla değiştir". "+ Örnek veri" her şeyi siliyordu, adı artık "Örnek veriyle yeniden başla". İngilizce sözlükte çok cümleli iletinin son cümlesi noktasız aranıyordu (`i18n.js`). Testler: `tests/test_cok_gozlu_c1.py` (`test_bos_ve_yalniz_baslikli_dosya_aciklanir`, `test_eslestir_tekrar_eden_anahtar_ozgun_yazilisla`, `test_adim_silme_ve_formul_hatasi_baglamina_gore_anlatilir`, `test_yazim_duzeltme_adimin_yerini_soyler`, `test_ornek_gun_bastan_yazilir_ve_kendi_dosyaya_dokunmaz`), `tests/test_web_ciddiyet1.py` (`test_bos_dosya_karsilamada_ileti_verir`, `test_ornek_gun_dugmeleri_ve_ileti_metinleri`, `test_filtre_yazim_uyarisi_filtreye_gore_yazilir`), `tools/dil-kontrol.mjs`.
- **Düzeltme: pivot/grup sırası ve gösterim (çok gözlü tarama ciddiyet 1: M41, M42, M66, M68, M69, M79).** Pivotun vardiya sütunları alfabetikti (Akşam, Gece, Sabah); artık bilinen vardiya adlarında vardiya sırası (Sabah, Öğle, Akşam, Gece; İngilizce Morning…Night), Genel Toplam en sağda. Satırlar kod noktasına göre diziliyordu ("a blok" "Yüksek Raf"tan sonra); metin alanlarında artık Türkçe alfabe, harf ayrımsız ("Çeki" "Depo"dan önce); tarih ve sayı alanları olduğu gibi kronolojik/sayısal kalır. Grupla da aynı sırayı kullanır; masaüstü de aynı motoru kullanır (`operations.ordered_labels`). Sütun alanı olmayan pivotun etiketi "sütun []" yazmıyor. Demoda: özet veri kümesinin önizleme başlığı "başlangıç" değil "pivot sonucu / gruplama sonucu"; veri kümesi rozeti "Kaynak · 6 adım" (birimsiz "6" değil); eklenen adım uzun adım listesinin görünen kısmına kaydırılır (yalnız liste kayar, sayfa değil). Testler: `tests/test_cok_gozlu_c1.py` (`test_pivot_vardiya_sirasi_ve_turkce_alfabe`, `test_pivot_sutun_alani_yoksa_etikette_bos_sutun_yok`), `tests/test_web_ciddiyet1.py::test_onizleme_basligi_adim_sayisi_ve_yeni_adim_gorunur`.
- **Düzeltme (tarayıcı demosu): telefon düzeni, bildirim ve açılış (çok gözlü tarama ciddiyet 1: M62, M63, M64, M78).** Telefonda (390 px) önizleme tablosu kartın dışına taşıyor, "Genel Toplam" sütunu habersizce ekran dışında kalıyordu; artık tablonun sağ kenarında gölge ve altında "→ 2 sütun daha: tabloyu yana kaydırın" yazar, sona kayınca kalkar. "Örnek akış kuruldu… Uyarıya bakın ↑" bildirimi uyarı aşağıdayken yukarıyı gösteriyor ve açılan diyaloğun üstünde kalıyordu; artık ok yok ("Önizlemedeki sarı uyarıya bakın"), diyalog açılınca kapanır, diyaloğun altında durur, telefonda ekran genişliğinde altta. 200 karakterlik boşluksuz veri kümesi adı sayfayı yana kaydırıyordu (scrollWidth 2420): ad en fazla 60 karakter (form ve köprü), başlıklar ve iletiler kelime ortasından da kırılır. Masaüstünde motor arka planda yüklenirken tam ekran yükleyici karşılama metninin yerini alıyordu; artık karşılama görünür kalır, alt yazı "motor arka planda yükleniyor…" der, yükleyici yalnız kullanıcı bir işlem başlattığında ve motor hazır değilken çıkar. Testler: `tests/test_web_ciddiyet1.py` (`test_telefonda_tablo_kaydirma_ipucu_ve_bildirim`, `test_uzun_veri_kumesi_adi_sayfayi_kaydirmaz`, `test_arka_planda_yukleme_karsilamayi_kapatmaz`).
- **Düzeltme (tarayıcı demosu): erişilebilirlik (çok gözlü tarama ciddiyet 1: M55, M56, M58, M59, M60, M61).** Veri kümesi silme düğmesinin adı yalnız "Sil"di (adım "Sil"i ile aynı); artık "'Bölge özeti' veri kümesini sil". ✕ hedefi 18x21 px'ti; artık 28x28 (dokunmatikte 44x44), bütün bağlantı düğmeleri en az 24x24. Uyarı ve hata kutusu (`#notice`) ekran okuyucuya duyurulmuyordu; artık `aria-live="polite"`, engelleyen hata `role="alert"`, içerik değişmediyse yeniden yazılmaz (aynı uyarı her yenilemede tekrar okunmaz). Adım durumu (✓ ! ✕ –) yalnız gizli simgedeydi; artık görünmeyen metin ("Uyarı:", "Tamam:", "Hata:", "Kapalı:"). Tablo başlığı "Personel IDabc" okunuyordu; tip işareti gizli, yerine "(metin)/(sayı)/(tarih)", başlıklar `scope="col"`, tabloya görünmeyen başlık (`caption`). Çevrilmeyen tablonun içindeki bu metinler İngilizcede çevrilir (`i18n.js` en yakın `translate` niteliğine bakar). Seçili adımdaki uyarı metni 4,43:1'di; uyarı rengi koyulaştı (≥ 5,5:1). M57 (seçili veri kümesi, Enter sonrası odak) ciddiyet 2 turunda düzelmişti. Test: `tests/test_web_ciddiyet1.py::test_erisilebilirlik_adlar_hedefler_ve_canli_bolge`.
- **Düzeltme (tarayıcı demosu): İngilizce arayüzde motor iletileri, sayı biçimi ve Excel etiketleri (çok gözlü tarama ciddiyet 1: M23, M24, M31, M44, M47, M48, M49, M50, M76).** Motorun hata ve uyarı iletileri ("Formül anlaşılamadı…") İngilizce demoda Türkçe kalıyordu: demo artık motor iletilerinin İngilizcesini masaüstü sözlüğünden alır (`build_web.py` `shiftflow/ui/dil_en.tsv`'den `i18n-motor-en.js` üretir; yalnız ileti cümleleri, "Tarih" gibi kısa girdiler sütun adını çevirmesin diye alınmaz). İngilizce önizleme sayıları "1.035 / 122,7" yazıyordu, artık "1,035 / 122.7"; pivotun toplam satırı ve sütunu "Grand Total". İngilizce Excel'de "Toplam", "Genel Toplam", "Uyarılar" sayfası ve başlıkları İngilizce, dosya adları `ShiftFlow_report…xlsx` ve `ShiftFlow_flow.json`, varsayılan akış adı "New workflow". "1 rows outside" gibi çoğullar tekil yazılır. İngilizce örnek akış ROUND ile kurulur, koşullu adım "= IF(…)" gösterir. Formülde virgülle ayrılan bağımsız değişken (`ROUND(x, 1)`) ve `%` için hata iletisi ne yapılacağını söyler (';' ile ayırın; /100 yazın); Türkçe yardım İngilizce adların (ROUND, IF) da çalıştığını söyler. YIL([Tarih]) "2.026" yerine 2026 yazılır (önizleme ve Excel, toplam satırında toplanmaz). Tarih-saat sütununda gece yarısı değeri de saatiyle yazılır ("03.11.2026 00:00"). Testler: `tests/test_cok_gozlu_c1.py`, `tests/test_web_ciddiyet1.py::test_ingilizce_onizleme_sayi_bicimi_ve_genel_toplam`, `tools/dil-kontrol.mjs` (motor iletisi, tekil, virgül ipucu).
- **Düzeltme (tarayıcı demosu): ad çakışmasında çıkış yolu ve Eşleştir anahtarı (çok gözlü tarama M25, M26, M27).** Hesaplanan sütun ve Eşleştir ad çakışmasında "'üzerine yaz'ı işaretleyin" diyordu ama diyalogda böyle bir seçenek yoktu. Hesaplanan sütun, Koşullu sütun ve Eşleştir'e masaüstündeki "Aynı adlı sütun varsa üzerine yaz" kutusu eklendi. Eşleştir'de "Bu tablodaki anahtar" ilk sütuna (Tarih) düşüyor, varsayılanla bütün satırlar eşleşmiyordu; artık iki tabloda aynı adlı sütun (Personel ID) seçili gelir. Testler: `tests/test_web_klavye.py` (`test_ad_cakismasinda_uzerine_yaz_secenegi_var`, `test_eslestir_anahtari_varsayilani_ortak_adli_sutun`), `test_ayni_adli_sutun_uzerine_yaz_secenegi_calisir`.
- **Yeni (tarayıcı demosu): indirilen akış geri yüklenir (çok gözlü tarama M6).** "Akışı indir" ile alınan `ShiftFlow_akis.json` geri açılamıyordu. Karşılama ekranında ve önizleme araçlarında "Akışı yükle" var ("+ Dosya" ile seçilen .json da akış olarak açılır). Akış dosyası veriyi taşımaz: yüklenince eksik kaynaklar listelenir, her biri için "Dosya seç" (ya da örnek akışta "Örnek veriyi bağla") ile veri bağlanır ve bütün adımlar yeniden çalışır. Testler: `test_akis_json_geri_yuklenir_ve_kaynak_baglanir`, `tests/test_web_klavye.py::test_indirilen_akis_geri_yuklenir`.
- **Düzeltme (tarayıcı demosu): klavyeyle kullanım ve "+ Adım ekle" menüsü (çok gözlü tarama M1, M4, M35, M36, M37).** Veri kümesi satırında Tab kilitleniyordu: `li.onkeydown` ok fonksiyonu Tab'da `false` döndürüp olayı iptal ediyordu. Satırlar ve adımlar artık `<button>` (seçili olan `aria-current`), Tab sıradaki denetime geçer, Enter/Boşluk seçer, yeniden çizimde odak yerinde kalır; adım araçları odakta da görünür. "Kendi dosyanı yükle" ve "+ Dosya" gizli girdili `<label>` idi, klavyeyle açılmıyordu; artık düğme. "+ Adım ekle" menüsü 1366x800'de ekranın üstüne taşıyordu (−265 px); artık yer yoksa aşağı açılır, ikisine de sığmazsa kendi içinde kayar, açılınca ilk öğe odaklanır. Adım diyalogları odağı içinde tutar, Escape ya da Vazgeç odağı açan düğmeye geri verir. Testler: `tests/test_web_klavye.py` (Playwright).
- **Düzeltme: Excel'de Genel Toplam filtre dışında, yazım uyarısı çıktıda (çok gözlü tarama M12, M13, M14).** Pivot sayfasının otomatik filtresi "Genel Toplam" satırını da kapsıyordu (Excel'de sıralayınca toplam verinin arasına karışıyordu); artık filtre toplamdan önce biter, toplam satırı kalın yazılır. Ekranda "Aynı değerin farklı yazılışları var" denen tablo Excel'e notsuz gidiyordu; artık açık yazım uyarıları ayrı "Uyarılar" sayfasına (veri kümesi, adım, uyarı) yazılır ve indirme iletisi bunu söyler. "Bu adım için sorma" uyarıyı gizliyor ve adımı ✓ yapıyordu; artık adım gri "!" ile "Uyarı yok sayıldı ('Bu adım için sorma'): …" gösterir, aynı satır çıktının "Uyarılar" sayfasına da yazılır. Masaüstü dışa aktarma da aynı sayfayı ekler. Testler: `test_pivot_genel_toplam_satiri_otomatik_filtre_disinda`, `test_yazim_uyarisi_excel_uyarilar_sayfasina_yazilir`, `test_bu_adim_icin_sorma_uyariyi_yok_sayildi_diye_tasir`, `tests/test_web_klavye.py::test_sorma_denince_adim_temiz_gorunmez`.
- **Düzeltme: başlık satırlı WMS dosyası ve tek bozuk tarih hücresi (çok gözlü tarama M7, M8).** Tarayıcı demosu üstünde "WMS Toplama Raporu …", "Oluşturma: …" ve boş satır olan Excel'i başlığı rapor adı sayarak okuyordu (bütün sütunlar "Sütun 2 abc"). Artık masaüstünün rapor tanıma tahmini (`reports.guess_header_row`) gerçek başlık satırını bulur; yalnız üstteki satırların hepsi seyrekse atlanır ve "Başlık 4. satırda bulundu; üstteki 3 satır atlandı" bildirilir (`io.read_excel_find_header`). Kaynak okurken tek bir okunamayan hücre ("xxx", "TOPLAM") bütün "Tarih" sütununu sessizce metne çeviriyordu; artık dolu hücrelerin en az %80'i tarihse sütun tarih kalır, okunamayan hücreler boş bırakılır ve kaynak adımında satır numarasıyla uyarılır (masaüstü de aynı motoru kullanır). Dipteki "TOPLAM" satırı veri olarak kalır ama artık uyarıda görünür. Testler: `test_wms_baslik_satirlari_atlanir_gercek_baslik_bulunur`, `test_tarih_sutununda_tek_metin_hucre_sutunu_metne_cevirmez`.
- **Düzeltme: Filtre metinde Eşleştir ile aynı kuralı, saatli tarihte günün tamamını kullanır (çok gözlü tarama M17, M21).** "Bölge eşittir A Blok" büyük/küçük harfi yok sayıyor ama sondaki boşluğu saymıyordu ('A Blok ' düşüyor, 'a blok' kalıyordu); Eşleştir (DÜŞEYARA) ise ikisini de yok sayıyordu. Artık filtre ve koşullu sütun da "eşittir / eşit değildir"de büyük/küçük harfi ve baştaki/sondaki boşluğu yok sayar; filtrenin yazım uyarısı yalnız bu kuralın da ayıramadığı farklar (iç boşluk: 'Soğuk  Oda') için çıkar. Gruplama ve pivot değerleri yazıldığı gibi ayırmaya devam eder ve farklı yazılışları uyarır; kural demoda her adımın açıklamasında yazar. Saatli tarih sütununda "Tarih eşittir 03.11.2026" (ya da 2026-11-03) 0 satır veriyordu (saat 00:00 aranıyordu); artık günün tamamını tutar ve adım bunu iletiyle söyler; saat yazılırsa tam an aranır. Testler: `test_tarih_saat_sutununda_esittir_gunun_tamamini_eslestirir`, `test_filtre_esittir_ve_eslestir_ayni_metin_kurali`; `tests/test_variants.py` yeni kurala göre güncellendi.
- **Düzeltme: adım kapatılınca bağlı özetler eski sonucu göstermiyor (çok gözlü tarama M38).** Bağlı veri kümelerinin önbellek anahtarı (`Session._final_sig`) kapalı adımı, iş akışı parametrelerini ve katı doğrulamayı saymıyordu; "Vardiya verisi"nde bir adım kapatılınca "Personel performansı" önbellekteki eski satırları ✓ ile gösterip Excel'e aktarıyordu. Anahtar artık hesaplamayla aynı parçaları içerir: filtre kapatılınca özet yeniden hesaplanır; Eşleştir kapatılınca özetin gruplandığı Ad Soyad/Ekip kalkacağı için değişiklik, adım silmedeki gibi "Bu değişiklik 'Personel performansı' veri kümesini bozuyor" iletisiyle reddedilir. Masaüstü uygulaması da aynı motoru kullanır. Test: `test_adim_kapatilinca_bagli_ozet_eski_sonucu_gostermez`.
- **Düzeltme (tarayıcı demosu): yenileme ve dil değiştirme akışı uyarısız silmiyor (çok gözlü tarama M29, M30).** Akış ve yüklenen veri yalnız sekmenin belleğinde durur; F5, sekmeyi kapatma ya da "English / Türkçe" (tam sayfa gezinmesi) hepsini sessizce siliyordu. Artık veri varken tarayıcı "sayfadan ayrıl" diye sorar (`beforeunload`), dil bağlantısı da önce onay ister ("…veri ve akış adımları silinir. Gerekirse önce Excel'e aktarın"); vazgeçilirse akış kalır. Akışın oturumda saklanması ayrı iş olarak bırakıldı. Test: `tests/test_web_sayfa_cikis.py` (Playwright, geliştirme sunucusu).
- **Düzeltme (tarayıcı demosu, İngilizce): "1,000" bin okunuyor (çok gözlü tarama M22).** İngilizce arayüzde filtre değeri "1,000" motorun Türkçe kuralıyla 1,0 okunuyor, "Toplanan Adet > 1,000" uyarısız 186 satırın hepsini geçiriyordu. İngilizce arayüzde karşılaştırma değeri ve aralık sınırı binlik virgüllü yazılmışsa (1,000 / 12,500 / 1,000.5) motora gitmeden virgülsüz yazılır (adım "1000" gösterir); kayıtlı akış dilden bağımsız kalır. Türkçe arayüz değişmedi. Kod: `web/sfweb.py` → `_en_numbers`. Test: `test_ingilizce_binlik_virgul_bin_okunur`.
- **Düzeltme: Excel toplam satırı birim başına oranları toplamıyor (çok gözlü tarama M11).** "Adet/Saat", "Kg/Adet" gibi sütunlar `ALTTOPLAM` ile toplanıyordu (örnek akışta ≈21.597,7); "Hata %" ise boş kalıyordu. Kural birleşti: adında `/`, "başına" ya da "per" geçen sütun da yüzde ve ortalama gibi toplanmaz, hücre boş kalır. Test: `test_toplam_satiri_birim_basina_oranlari_toplamaz`.
- **Düzeltme (tarayıcı demosu): listede olmayan kişiler birleşmiyor (çok gözlü tarama M10).** Örnek akışın "Personel performansı" özeti yalnız Ad Soyad ve Ekip'e göre grupluyordu; personel listesinde olmayan P019 ve P020 ikisi de "Listede yok" adını aldığı için tek kişi gibi tek satırda (1.751 adet) toplanıyordu. Özet artık Personel ID'yi de anahtar alır; her kişi ayrı satırdır. Motor değişmedi. Test: `test_demo_listede_olmayan_kisiler_ayri_kalir`.
- **Düzeltme: ISO tarih yıl-ay-gün okunuyor (çok gözlü tarama M3, M18).** "2026-11-02 09:15" gibi ISO metin (CSV ya da Excel metin hücresi) 11 Şubat okunuyordu; filtre değeri "2026-11-03" 11 Mart sayılıyordu. pandas'ın gün başta seçeneği ISO metne de uygulanıyordu. Artık yıl başta yazılan tarih her yerde (okuma, filtre, tip dönüştür, formül, dönem filtresi) yıl-ay-gün, gg.aa.yyyy gün-ay-yıl okunur: `engine/values.py` → `parse_dates`. Test: `tests/test_cok_gozlu_15_ara.py` (`test_iso_tarih_metni_yil_ay_gun_okunur`, `test_filtre_iso_tarih_degeri_yil_ay_gun`).
- **Yeni: Yardım → Geri bildirim ver.** Pencere üç soru sorar; e-posta programını ya da GitHub'da konu açmayı açar, adresi kopyalar. Hiçbir veri gönderilmez (tablo, dosya, iş akışı eklenmez). Kurum ayarı: `ShiftFlow.exe` yanına ya da `%LOCALAPPDATA%\ShiftFlow` içine `geri-bildirim.json` → `{"adres": "rapor@kurum.example"}` kurumun adresine yönlendirir (GitHub düğmesi gizlenir), `{"kapali": true}` menü öğesini kaldırır. Test: `tests/test_geri_bildirim.py`.
- **Düzeltme: "Excel meşgul" kodu gerçekten tanınıyor.** pywin32 hata kodunu metne onluk yazar (`-2147417846`); kontrol onaltılık metin (`0x8001010a`) aradığı için gerçek Excel'de eşleşmiyordu. Kod artık hresult ve iç scode üzerinden sayısal karşılaştırılıyor; reddedilen her çağrı günlüğe (`shiftflow.log`) yazılıyor. Günlük sayesinde asıl neden de bulundu: gerçek Excel hücre düzenlenirken COM kodu değil `AttributeError('Excel.Application.Workbooks')` veriyor; bu da meşgul sayılıyor. Testler: `test_meşgul_kodu_pywin32_bicimiyle`, `test_meşgul_excel_attributeerror_verir`.
- **Düzeltme: iki açık ShiftFlow birbirinin otomatik yedeğini bozmuyor.** Kurtarma klasörü artık işletim sistemi kilidiyle bir örneğe ait; ikinci örnek `kurtarma_2` gibi kendi klasörünü kullanır. Açılışta yalnız sahibi kapanmış (çökmüş) yedek önerilir; açık başka bir pencerenin yedeği "kurtarılmış iş akışı" diye sunulmaz. Önceden iki örnek aynı klasöre yazıyor, birinin temizliği ötekinin yedeğini siliyordu; Windows günlüğünde 5–20 sn'de bir "Otomatik yedek alınamadı" çıkıyordu (8 Aralık 2026, exe denemesi). Test: `test_iki_acik_ornek_birbirinin_yedegini_bozmaz`.
- **Düzeltme: Excel düzenleme kipindeyken doğru ileti.** Excel bir hücre düzenlenirken COM çağrılarını 0x800AC472 ile reddeder; ShiftFlow bunu tanımıyor ve "Excel açık mı?" diyordu. Artık "Excel şu anda meşgul… Enter veya Esc" der. Windows'ta exe paketiyle bulundu. Test: `test_excel_duzenleme_kipi_meşgul_iletisi`.
- **Düzeltme: disk dolu anlaşılır biçimde bildiriliyor.** C: doluyken Excel'e aktarma "Beklenmeyen hata: SerialisationError" veriyordu (openpyxl'in lxml yazıcısı geçici klasöre yazamayınca). Artık "diskte yer kalmamış olabilir; çıktı önce C:'deki geçici klasöre yazılır" der ve yarım kalan boş dosyayı siler. Test: `test_disk_dolu_anlasilir_ileti`.
- **Düzeltme: kendi çıktı raporu kaynak sanılmıyor.** Akışın çıktı klasöründeki kitap (ör. Excel'de açık kalan 'Günlük toplama raporu' › Detay) artık rapor tanımına aday sayılmaz. Detay sayfası kaynağın sütunlarını taşıdığı için tanımaya uyuyor ve rapor açık kaldığında her çalıştırma 'Birden çok uygun rapor' soruyordu. Windows'ta gerçek Excel (COM) denemesinde bulundu. Kod: `engine/autorun.py` (`_own_output`, `output_folder`). Test: `test_own_output_workbook_is_not_a_source` (düzeltme olmadan düşüyor).

## 3.12.0 — 2026-12-07 (İngilizce arayüz)

Windows paketi: [Releases](https://github.com/ysfdurak/ShiftFlow/releases/tag/v3.12.0). Görünüm → "English interface" ile İngilizce açılır.

- **Koruma: İngilizce arayüz taraması testte.** `tools/dil_tarama.py` bütün pencereleri İngilizce açıp Türkçe kalan metni listeler (Türkçe harf ya da kaynak kodda yazılı metnin olduğu gibi kalması); `tests/test_ui_dil_tarama.py` bunu `tests/dil_izinli.txt` (veri, varsayılan adlar, örnekler) ile karşılaştırır. Yeni bir arayüz yazısı sözlüğe eklenmezse test düşer. Sözlüğün tek kaynağı `shiftflow/ui/dil_en.tsv`: yeni metin buraya elle eklenir.

- **Windows denemesi (7 Aralık 2026, Windows 11):** İngilizce arayüz gerçek bilgisayarda açıldı; Görünüm menüsünden dil değişiyor, örnek akış ve formül penceresi İngilizce, İngilizce fonksiyon adlarıyla yazılan formül (IFERROR, ROUND) doğru hesaplıyor. Denemede kalan Türkçe bulundu ve düzeltildi: seçim kutusu etiketleri (değeri ayrı saklananlar), veri kümesi ve adım listesi alt satırları, komut paleti, şerit sekmesi "Temizle", üç noktalı menü adları ("Rapor paketleri…"), kural ve rapor tanımı listeleri. Önceki denetim yalnız Türkçe harf içeren metinleri arıyordu; "Temizle", "Tip" gibi Türkçe harfsiz metinler kaçmıştı. Denetim artık kaynak koddaki metin listesiyle karşılaştırır. `calistir.bat`: Python 3.11'den eskiyse açık bir uyarı verir (önceden "numpy bulunamadı" ile bitiyordu).
- **Formüllerde İngilizce fonksiyon adları öne çıktı (7 Aralık 2026):** Motor İngilizce Excel adlarını (ROUND, IF, VLOOKUP, IFERROR…) zaten eş anlamlı olarak kabul ediyordu; eksik kalan ShiftFlow'a özgü fonksiyonlara da ad verildi (TABLESUM, TABLECOUNT, TABLEAVERAGE, TABLEMAX, TABLEMIN, NEXT). İngilizce arayüzde otomatik tamamlama, fonksiyon listesi, örnekler ve yazarken çıkan imza ipucu İngilizce adlarla gösterilir (`IF(condition; if_true; if_false)`, "BU" yerine "THIS"). Türkçe adlar iki arayüzde de çalışmaya devam eder; kayıtlı iş akışları değişmez. Ayırıcı her iki dilde `;` (ondalık virgülle karışmasın diye). Test: Türkçe ve İngilizce yazılan aynı formül aynı sonucu verir, her Türkçe adın İngilizce eşi aynı fonksiyonu çağırır.
- **Masaüstü uygulaması da İngilizce açılır (7 Aralık 2026):** Görünüm menüsü → "English interface / İngilizce arayüz" seçimi kaydedilir, uygulama yeniden açılınca İngilizce gelir (ya da `SHIFTFLOW_LANG=en`). Kod Türkçe kaldı: `shiftflow/ui/dil.py` pencereler oluşmadan önce Qt'nin metin yöntemlerini (QLabel, QPushButton, QAction, menü, sekme, ipucu, ileti kutuları, tablo başlıkları…) sarar ve ekrana giden metni `shiftflow/ui/dil_en.tsv` sözlüğüyle çevirir (1.645 girdi; tarayıcı demosunun sözlüğü de içinde). Sayılar ve tırnaklı adlar kalıpla çözülür ("'Toplanan' için yeni ad:" → "New name for 'Toplanan':"); motorun hata, uyarı ve önizleme iletileri de çevrilir. Seçim kutuları ve tablo hücreleri sarılmaz: sütun adları, değerler ve formüller kullanıcı verisidir, Türkçe kalır. Türkçe seçiliyken hiçbir şey sarılmaz. Kullanım kılavuzu Türkçe kalır (pencere başlığında belirtilir). Sözlük exe paketine eklendi. Test: `tests/test_ui_dil.py`; ana pencere, 21 adım penceresi, birleştir/alt alta/grupla/pivot, arşiv, gösterge, klasör, paket ve komut paleti İngilizcede tarandı, kalan Türkçe yalnız veri ve örnek değerler.
- **Tarayıcı demosu İngilizce de açılır (7 Aralık 2026):** `?lang=en` ya da üst çubuktaki "English" rozeti; seçim tarayıcıda saklanır, sayılar İngilizce biçimde (1,234) yazılır. `web/i18n.js` ekrana yazılan metni boyamadan önce `web/i18n-en.js` sözlüğüyle çevirir (MutationObserver); `app.js` ve motor değişmedi. Adım özetlerinde fiil ve işleçler çevrilir ("Filtre: Toplanan Adet büyüktür 0" → "Filter: Toplanan Adet is greater than 0"); sütun adları, veri kümesi adları, değerler ve formüller kullanıcı verisi olduğu için Türkçe kalır (`translate="no"`). Değeri metninden okunan seçenekler (sütun ve veri kümesi listeleri) de `translate="no"`: çevrilseydi seçilen değer bozulurdu. Formül fonksiyonları Türkçe Excel adlarıyla kalır (YUVARLA = ROUND); ekranda belirtilir. Masaüstü uygulaması Türkçe kalır. Test: `tools/dil-kontrol.mjs` (CI `web` işinde); Playwright ile tüm adım formları İngilizcede tarandı, kalan Türkçe yalnız veri ve formül.
- **Performans (denetim GH-004):** Excel çıktısı lxml ile yazılır (openpyxl otomatik kullanır): 50 bin satır 20,5 sn → 5,2 sn. lxml exe paketine de girer (önceden `shiftflow.spec` dışlıyordu). Ölçüm aracı `tools/performans.py`, bütçe testleri `tests/test_performans.py`, sonuçlar [docs/PERFORMANS.md](docs/PERFORMANS.md).
- **Windows kabul listesi (GH-003):** `docs/TEST_DURUMU.md`'ye dosya kilidi, uzun/Türkçe yol, yüksek DPI, meşgul Excel ve büyük dosya maddeleri eklendi.

## Güvenlik taraması bulguları — 2026-11-25

- **Zamanlanmış görev oluşturma kabuk kullanmıyor.** `schtasks` artık argüman listesiyle çalıştırılıyor (`shell=True` kaldırıldı). Önceden dosya ya da vardiya adındaki `"` ve `&` gibi karakterler komut olarak yorumlanabilirdi; şimdi tek bir argümanın parçası kalıyor. Gösterilen (kopyalanabilir) komut metni aynı. Test: tehlikeli karakterli vardiya adı tek argüman kalıyor.
- **Bağımlılık sürümleri sabit** (`==`, son başarılı Windows derlemesindeki sürümler). Dependabot haftalık güncelleme önerir.
- `.gitignore` `.env` dosyalarını dışarıda tutuyor.

## Tarayıcı demosu: canonical — 2026-11-25

Masaüstü uygulaması değişmedi.

- Demo sayfasına `canonical` ve `og:url` (https://shiftflow.ysfdurak.com/) eklendi. Google aynı sayfanın parametreli adreslerini tek adreste toplar.

## Tarayıcı demosu yayını — 2026-11-23

Masaüstü uygulaması değişmedi (3.11.2).

- Demo canlıda: https://shiftflow.ysfdurak.com/ (Cloudflare Workers, `main`'e her birleştirmede yayın).
- Pyodide 314.0.8, pandas ve numpy artık CDN'den değil sitenin kendisinden yükleniyor (`web/vendor`, SHA-256 denetimli). Sayfa hiçbir dış adrese istek atmıyor; CSP'den `cdn.jsdelivr.net` ve `'unsafe-eval'` çıktı.
- micropip kaldırıldı; openpyxl tekerlekleri doğrudan yükleniyor. Derleme ağ gerektirmiyor.
- Gerçek Pyodide ile uçtan uca test (`web/e2e_test.py --pyodide`) ve her PR'da çalışan "Tarayıcı demosu" iş akışı. Test, dış adrese ve işlem sırasındaki ağ isteklerini de denetliyor.
- HSTS ve Cross-Origin-Opener-Policy başlıkları; Referrer-Policy same-origin.

## 3.11.2 — 2026-11-23

Denetim bulguları (D12, D16).

- 16 ve daha uzun haneli kodlar (barkod, seri no) CSV'den ve açık Excel'den metin olarak okunur. Önceden sayıya çevriliyor, son hanesi farklı kodlar aynı değere düşüyordu.
- "1.2.34,56" gibi bozuk binlik gruplama artık 1.234,56 sayılmaz; sütun metin kalır, kaynak değer olduğu gibi görünür. Düzgün "1.234,56", "1,234.56", "1.234.567,89" eskisi gibi sayıdır.
- Tarayıcı demosuna içerik güvenlik politikası (CSP) eklendi; bağımlılık botu (dependabot) açıldı. Depo haftalık portföy güvenlik taramasına alındı.

## 3.11.1 — 2026-11-22

GitHub deposu açıldı; Windows CI'ın ilk çalışmasında çıkanlar düzeltildi.

- **Örnekle dene** temiz kurulumda da çalışır: sentetik örnek veri artık depoda. Örnek dosyalar eksikse hata kutusu yerine bilgi verilir.
- Outlook kurulu değilse **Outlook'ta taslak aç** ve **Gönder** kapalı gelir; mail .eml olarak kaydedilebilir.
- Kılavuzdaki ekran görüntüleri exe paketinde de var (`tools/ekran_goruntuleri.py` ile yeniden üretilir).
- Excel çıktısında sütun genişliği kalın başlığı, filtre okunu ve binlik ayırıcılı sayıları hesaba katar (gerçek Excel'de "Toplanan", "Hatalı" başlıkları kesiliyordu).
- Gerçek Windows + Excel denemesi: açık Excel'den iki kaynak okundu, rapor 3 sayfa ve grafikle üretildi ve Excel'de açıldı.
- Dönem etiketinde gece yarısı 24:00 olarak yazılır (mail ve dosyada "Tüm gün (00:00–00:00)" görünüyordu).
- pandas 4 için eskiyen çağrılar değiştirildi (`day_of_week`, `read_excel`).
- Testler: takılan test 120 sn'de düşer, beklenmeyen ileti kutusu testi kilitlemez, ayarlar kayıt defterine değil geçici dosyaya yazılır, Windows'ta testler üretilen dosyaları gerçek uygulamada açmaz.
- Lisans: PolyForm Shield 1.0.0. `v*` etiketiyle sürüm paketi (zip + SHA-256) Sürümler sayfasına eklenir.

## 3.11.0 — 2026-11-20

Gerçek Windows bilgisayarda uçtan uca denemeden çıkan düzeltmeler ve sade düzen.

**Düzeltmeler**
- Açık Excel: pywin32'de `Range.Resize(a, b)` tek hücre döndürüyordu; önizleme, rapor tanıma, ▶ Rapor oluştur, paketler, zamanlanmış görev ve formüllü sütun okuma ilk hücrede kalıyordu. `GetResize` kullanılıyor; test sahte Excel'i aynı tuzağı taşıyor.
- Korumalı Görünüm'de açık (e-postadan/internetten gelen) kitaplar listede görünür ("Korumalı Görünüm" notuyla).
- Excel'den gelen tam sayılar tam sayı (1001, 1001.0 değil).
- Dondurulmuş sütun varken tablo yatay kaydırılınca başlık sağ tık menüsü yanlış sütunu açıyordu.
- Excel çıktısında grafik eksenleri görünür (openpyxl eksenleri "silinmiş" yazıyordu).
- Toplam satırı yüzde/oran/ortalama ve kimlik (No, ID, Kod) sütunlarını toplamaz (önceden "Gerçekleşme %" toplamı 385,50 çıkıyordu).
- Personel listesi gibi tarihsiz ana veriler için "son çalıştırmayla aynı veri" uyarısı verilmez.
- Outlook'ta hesap yoksa Outlook açılmaz (kurulum sihirbazında takılıyordu); zamanlanmış çalıştırma .eml'e geçer.
- `calistir.bat`: kurulum hatası ve SSL sorunu (Anaconda) yakalanır, ne yapılacağı yazılır; yarım kurulum sonraki açılışta tamamlanır.
- Qt'nin kendi düğmeleri Türkçe (Tamam, İptal…); açılır listede seçili öğe görünür; tarih alanına klavyeyle yazılabilir.
- Tarih sütunu bölünürken ekrandaki biçim (01.11.2026) kullanılır; mail tablosunda ondalıklar sütun içinde tutarlı; yollar Windows biçiminde; WMS penceresinde biçim etiketleri metin olarak görünmüyor; şeritten açılan adım seçili sütunla gelir; birleştirmede iki tarafta aynı küme seçilemez; çöp kutusundan geri yüklemede onay ve açık sonuç; dosya adı örneği seçili dönemle.

**Sade düzen ve rehber**
- Ayrı üst araç çubuğu kaldırıldı: ▶ Rapor oluştur, dönem, İşlem ara, Geri al/Yinele şerit satırında. Tablonun üstünde iki satır kalır.
- Sütun bilgisi paneli başlangıçta kapalı (Görünüm menüsü veya başlık sağ tık ile açılır).
- Adımlar kısa adla (formül ipucunda); veri kümelerinde uzun rapor adı ipucunda.
- Dönem: "(otomatik)" yazısı ve Otomatik düğmesi yerine yalnız elle değiştirilince çıkan ↺.
- Otomasyon sekmesi başlangıçta gizli (Görünüm → Otomasyon sekmesi).
- Yeni: **Ekran rehberi** (7 adım, ilgili bölüm vurgulanır; ? düğmesi), **Örnekle dene** (sentetik veri + hazır akış, kendi dosyalara dokunmaz), karşılama penceresinde başlangıç seçenekleri, boş ekranda tıklanabilir başlangıç bağlantıları.
- Kılavuza "İlk raporunu 10 dakikada kur" bölümü.

## 3.10.0 — 2026-11-10

- Tarayıcı demosu (`web/`): aynı motor Pyodide ile tarayıcıda çalışır; sunucu gerekmez, veri tarayıcıdan çıkmaz.
  - Örnek akışı tek tıkla kurma (sentetik vardiya verisi + personel listesi), kendi CSV/XLSX dosyasını yükleme.
  - Adım ekleme (filtre, sırala, metin temizle, yazımı birleştir, sütun kaldır, tekrarları kaldır, hesapla, EĞER, DÜŞEYARA, doğrula, grupla, pivot), adımda önizleme, aç/kapa, taşı, sil, geri al/yinele.
  - Farklı yazılış uyarısı ve düzeltme; hatalı adımın reddedilip önerinin gösterilmesi; "Raporu durdur" doğrulaması.
  - "Yeni günün verisiyle çalıştır": aynı adımlar ertesi günün verisiyle.
  - Biçimli Excel indirme (toplam satırı), akış tanımını JSON indirme.
- `web/build_web.py` yayın klasörünü üretir; `web/README_WEB.md` Cloudflare Pages yayın kılavuzu ve ilk deneme listesi.
- Önizlemede baştaki/sondaki boşluklar görünür işaretlenir.

## 3.9.0 — 2026-11-10

- Komut satırı modu: `--paket` / `--akis`, `--donem otomatik|tarih:vardiya`, `--mail outlook|eml|yok`; pencere açmadan çalışır, günlük dosyası, çakışma kilidi, sorun olursa uyarı taslağı. Mail asla gönderilmez.
- Zamanlanmış görev penceresi: vardiya bitişlerine göre Windows Görev Zamanlayıcı komutları, "Şimdi bir kez dene", görevleri oluşturma.
- WMS ekran teşhisi: masaüstü WMS penceresinin ekran otomasyonuna uygunluğunu ölçer (yalnız okur, alan içeriği ve tablo verisi kaydedilmez).
- Outlook taslağını Taslaklar klasörüne kaydetme.
- Yeni "Otomasyon" sekmesi.

## 3.8.0 — 2026-11-10

- Çöp kutusu (30 gün): silinen rapor tanımları, referans tablolar, arşiv dönemleri/kümeleri ve üzerine yazılan kayıtlar (eski referans içeriği, yeniden oluşturulan dönemin eski hâli) geri yüklenebilir.
- Sütun dondurma: soldaki sütunlar yatay kaydırmada sabit kalır.

## 3.7.0 — 2026-11-10

- Rapor paketleri: birden çok iş akışını aynı dönem için sırayla çalıştırma; sorunlu akış atlanır ve özette yazılır; isteğe bağlı tek mail (tüm çıktılar ekte).
- Klasörden çoklu dosya: desene uyan tüm dosyalar alt alta, "Kaynak dosya" sütunuyla; her çalıştırmada klasör yeniden taranır.
- Excel çıktısında toplam satırı (ALTTOPLAM) ve koşullu renk (Excel'in kendi koşullu biçimi; parametreyle).
- Excel'de aç: seçili tabloyu kaydetmeden geçici dosyayla Excel'de açma.
- Gösterge paneli: sayı, sütun/çubuk/çizgi grafiği ve tablo kutucukları; iş akışıyla kaydedilir; PNG olarak kaydetme.
- Değer dağılımı: sütunun en sık değerleri ve özeti; değere çift tıklayarak filtre.
- "Sütun bulunamadı" mesajında en yakın sütun önerisi.

## 3.6.0 — 2026-11-10

- Formüller yalnız dolu satırlara uygulanır: Excel'de aşağı çekilmiş formüllerin ürettiği boş satırlar atılır ("Boş satırları kaldır" adımı); Hesapla'da "Yalnız dolu satırlar" seçeneği.
- Excel gibi sekmeli şerit: Giriş, Dönüştür, Temizle, Formül, Özet ve birleştir, Rapor; dar ekranda (1366) hiçbir düğme gizlenmez.
- Tabloda Ctrl+F ile bul; başlıkta ▾ filtre oku; sütunu yalnız görünümde gizleme.
- Uygulama içi kılavuz (F1, işleme göre bölüm, arama) ve ilk açılış rehberi.
- Koşullu sütun ve kural değerlerinde büyük formül düzenleyici (…).
- Pivot ve Grupla: tarihleri saat/gün/hafta/ay/yıl/haftanın günü olarak gruplama, yüzde gösterimi, değere göre sıralama, ilk N; pivotta alanları sürükle-bırak.
- Doğrula adımı: boş, tekrar, satır sayısı, aralık ve formül kontrolleri; "Uyar" veya "Raporu durdur".
- Durum çubuğundaki satır/sütun bilgisi tablo altında tekrar edilmiyor.

## 3.5.0 — 2026-11-10

**Güvenli kullanım**
- Uzun işlemler arka planda: pencere donmaz, ilerleme penceresi ve İptal (yarım değişiklik geri alınır).
- Otomatik yedek ve çökme sonrası kurtarma (veriler dahil, yalnız bu bilgisayarda).
- Adımı silmeden geçici kapatma (onay kutusu), adım notu, adım kopyası.

**Veri doğruluğu**
- Aynı değerin boşluk/harf farkıyla farklı yazılışları (filtre, gruplama, pivot, tekrar, karşılaştırma) uyarılır ve düzeltme sorulur; "Yazımı birleştir" adımı.

**Excel'den taşıma**
- Excel'deki formüllü sütunları tek seferde alma (açık Excel veya .xlsx), Excel değerleriyle karşılaştırma, yüklenmemiş sayfayı aynı kitaptan tek tıkla yükleme.
- Formül kutusuna Excel formülü yapıştırınca otomatik çeviri.
- "Excel'e bırak": karşılığı olmayan formül çıktıya Excel formülü olarak yazılır.
- Formülde kullanılan sütunlar renkli (formülde, önizleme başlığında, sütun listesinde).
- 24 yeni fonksiyon: ÇOKEĞERORTALAMA, MAKEĞER, MİNEĞER, BUL, MBUL, DEĞİŞTİR, YİNELE, METİNBİRLEŞTİR, ÖZDEŞ, ESAYIYSA, EMETİNSE, SEÇ, KAREKÖK, ÇARPIM, ORTANCA, BAĞ_DEĞ_SAY, BAĞ_DEĞ_DOLU_SAY, ZAMAN, SERİTARİH, SERİAY, İŞGÜNÜ, TAMİŞGÜNÜ, ETARİHLİ, TARİHSAYISI.
- Satırlar arası hesap: ÖNCEKİ, SONRAKİ, KÜMÜLATİF, SIRA (grup içinde de); çevirici `D3-D2`, `TOPLA($D$2:D2)`, `EĞERSAY($A$2:A2;A2)`, `RANK` kalıplarını tanır.
- İş akışı parametreleri (`{Hedef Oran}`); Excel'deki `$H$1` sabit hücreleri parametreye bağlama.

**Yeni adımlar**
- Aşağı doldur, Boşları doldur, Sütunlara böl, Sütunları satırlara çevir.

**Düzeltmeler**
- Formül önerilerinde IF/EĞER gibi adların iki kez görünmesi.
- SOLDAN/SAĞDAN/PARÇAAL satıra göre değişen karakter sayısıyla çalışıyor.
- Tarih + ZAMAN toplamında nanosaniye kayması.

## 3.4.0 — 2026-11-10

- Formül düzenleyici: çok satırlı kutu, renklendirme, parantez eşi vurgusu, fonksiyon ve sütun önerileri, imleçteki fonksiyonun yazımı.
- Düzenle (Ctrl+Shift+F) / Tek satır: iç içe formülleri girintili gösterir; uzun Excel formülleri yapıştırılınca otomatik düzenlenir.
- Seçimi dene: formülün seçili parçasının sonucu önizlenir.
- Hatanın yeri işaretlenir (satır, karakter); kapanmamış parantezde ilgili fonksiyon adı söylenir.
- Hesapla penceresi yeniden düzenlendi (formül tam genişlikte, sütun ve fonksiyon listeleri altta).
- `docs/DEGERLENDIRME.md`: kullanılabilirlik ve işlevsellik değerlendirmesi, öncelikli eksik listesi.

## 3.3.0 — 2026-11-10

- Formülde tablo fonksiyonları: DÜŞEYARA, ÇAPRAZARA, EĞERSAY, ÇOKEĞERSAY, ETOPLA, ÇOKETOPLA, ORTALAMAEĞER, TABLOTOPLA/SAY/ORT/MAK/MİN; ayrıca ÇOKEĞER, METNEÇEVİR, EĞERYOKSA. Tek formülde iç içe kullanılabilir; başvurulan tablolar bağımlılık olarak izlenir.
- Excel formülü çevirici: hücre/sayfa başvurularını sütun/tablo adlarına çevirir; DÜŞEYARA, İNDİS+KAÇINCI, ÇAPRAZARA, EĞERSAY/ETOPLA aileleri, TOPLA(D:D), TOPLA(D2:F2) kalıpları; Türkçe ve İngilizce Excel; çevrilemeyenleri uyarır.
- İşlem ara (Ctrl+K): yazdıkça işlemleri süzen liste; eş anlamlılar, Türkçe karaktersiz arama, seçili sütuna uygun hazır formüller.
- Tablo yeniden adlandırılınca formüllerdeki tablo adı da güncellenir.

## 3.2.0 — 2026-11-10

**Excel alışkanlıkları**
- Formül fonksiyonları (Türkçe/İngilizce): EĞER, VE, YADA, DEĞİL, EĞERHATA, EBOŞSA, YUVARLA, YUKARIYUVARLA, AŞAĞIYUVARLA, MUTLAK, TAMSAYI, MOD, MAK, MİN, TOPLA, ORTALAMA, SOLDAN, SAĞDAN, PARÇAAL, UZUNLUK, KIRP, BÜYÜKHARF, KÜÇÜKHARF, YAZIMDÜZENİ, BİRLEŞTİR, YERİNEKOY, SAYIYAÇEVİR, YIL, AY, GÜN, SAAT, DAKİKA, HAFTANINGÜNÜ, HAFTASAY, BUGÜN, ŞİMDİ, TARİH; karşılaştırma işleçleri, `^`, tarih farkı.
- Eşleştir (DÜŞEYARA) adımı: satır sayısı değişmez, harf duyarsız, eksik/tekrar raporu.
- Kural tablosu adımı; koşullarda sütunla sütun karşılaştırma (`[Hedef]`).
- Referans tablolar: bir kez kaydedilen sabit tablolar, her çalıştırmada otomatik kullanılır.

**Vardiya ve geçmiş**
- Vardiya tanımları; araç çubuğunda dönem seçimi (varsayılan saatten otomatik, elle değiştirilebilir).
- Dönem filtresi adımı.
- Rapor arşivi: dönem bazında yazma/değiştirme; arşivden önceki vardiya, dünün aynı vardiyası, önceki N gün, bu ay, tarih aralığı.
- "Aynı veri" kuralı dönemleri dikkate alıyor (günlük tek rapor + vardiya filtresi yanlış alarm vermez).

**Çıktı ve mail**
- Excel çıktısına gerçek Excel grafikleri; sayı/tarih biçimleri.
- Kendi Excel şablonuna yazma (biçim ve formüller korunur), şablon hücrelerine dönem bilgisi.
- Vardiya maili: çoklu alıcı, vardiyaya göre ek alıcı, mail içinde özet tablo, Excel eki; Outlook taslağı veya onaylı gönderim; .eml yedeği.
- Dosya adında {vardiya}; {tarih} artık seçili dönemin tarihi.
- İş akışı biçimi 3 (eski dosyalar otomatik dönüştürülür).

## 3.1.0 — 2026-11-10

**Açık raporları tanıma ve tek tıkla rapor oluşturma**
- Rapor tanımları: rapor bir kez tanımlanır ve yerel kütüphanede (SQLite) saklanır. Tanıma sütun başlıklarıyla yapılır; kitap/sayfa adı ipucu isteğe bağlıdır.
- Açık Excel kitaplarını listeleme (kaydedilmemişler dahil, Windows COM), başlık satırını otomatik bulma (üstteki başlık satırları atlanır).
- ▶ Rapor oluştur (F9): açık raporları bul → kontrol et → çalıştır → çıktı klasörüne tarihli dosya yaz. Sorun yoksa ek pencere açılmaz.
- Değişiklik yakalama: eksik/yeni/yazımı farklı/tipi değişen sütun, sütun sırası, iki uygun rapor, rapor bulunamadı, son çalıştırmayla aynı veri.
- Sütun eşlemeleri rapor tanımına öğretilir; aynı raporu kullanan tüm iş akışları yararlanır.
- Hatalı veri kümesi varsa çıktı yazılmaz. Çalıştırma geçmişi tutulur.
- İş akışı biçimi 2: rapor bağlantısı, çıktı ayarları, gömülü tanımlar (başka bilgisayara taşınabilir). Biçim 1 dosyaları otomatik dönüştürülür.

**Düzeltmeler**
- `01.11.2026` gibi metin tarihler kod sanılıp metin kalıyordu; artık tarih olarak tanınıyor. Çok noktalı değerler yalnızca 3'lü binlik gruplarıysa sayı sayılıyor.
- Yalnızca veri yenilendiğinde iş akışı "değişti" olarak işaretlenmiyor.

## 3.0.0 — 2026-11-10

Önceki V1/V2 prototipleri ve Excel Asistanı tek ürün olarak ShiftFlow altında toplandı. Kod sıfırdan yazıldı; V1/V2 kapsamı korunup genişletildi.

**Mimari**
- Arayüzden bağımsız motor (`shiftflow/engine`), Qt olmadan test edilebilir.
- Veri kümeleri arasında DAG, veri kümesi içinde doğrusal adımlar; döngü kontrolü.
- İmza tabanlı önbellek; geri al/yinele yeniden hesaplama gerektirmez.
- Her değişiklik önce denenir; yeni hata çıkarsa (bağlı veri kümeleri dahil) geri alınır.
- Sürümlü JSON biçimi (`schema_version`), sürüm geçiş altyapısı.

**Yeni**
- Sanal tablo modeli (milyon satır), Türkçe sayı/tarih gösterimi, seçimde Toplam/Ortalama.
- Sütun başlığı ve hücre sağ tık menüleri; Excel benzeri değer listesi filtresi.
- Tüm işlemlerde canlı önizleme.
- Adım düzenleme, silme, sıra değiştirme (bağımlılık kontrolüyle); ara sonuç görüntüleme ve araya adım ekleme.
- Formül dili: `[Sütun]`, `+ - * / ( )`, `&` metin birleştirme; koşullu sütun (EĞER).
- Tip dönüştürme, metin temizleme (Türkçe i/İ), bul-değiştir, tekrar kaldırma.
- Birleştirmede tanı bilgisi, çoktan-çoğa onayı, boş ve tipi farklı anahtar koruması, eşleşme durumu sütunu, çok anahtar.
- Çok alanlı ve çok değerli pivot, genel toplam, "(Boş)" grubu.
- Yeni raporla çalıştırma: kayıtlı yollardan yükleme, sütun eşleme önerisi, tip değişikliği uyarısı.
- Kayıtlı çıktı listesi (çok sayfalı Excel); kaynak dosyanın üzerine yazma koruması.
- calamine ile hızlı Excel okuma; PySide6-Essentials ile daha küçük paket.
- Windows için GitHub Actions: test, .exe, açılış kontrolü.
