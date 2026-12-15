# Karar kaydı

Bu dosya, ShiftFlow'da kullanıcının verdiği kararları gerekçeleri ve değerlendirilen alternatifleriyle tutar. Kısa özet bellekte, ayrıntı burada. Yeni karar en alta, tarihiyle eklenir.

---

## 2026-11-10 — Boşluklu/farklı yazılmış değerler: uyar ve sor

- **Karar:** "A Blok", "A Blok " ve "a blok" gibi yazılışlar sessizce birleştirilmez. Uygulama uyarı verir ve kullanıcıya "düzeltilsin mi?" diye sorar. Seçenekler: düzelt (önüne "Yazımı birleştir" adımı eklenir), şimdi değil, bu adım için sorma.
- **Gerekçe:** Sessiz düzeltme, gerçekten farklı iki değeri birleştirebilir. Spesifikasyondaki "hatalı birleştirmeler sessizce kabul edilmeyecektir" ilkesiyle de uyumludur.
- **Alternatifler:** Her zaman otomatik kırpma (veri kaybı riski, kullanıcı fark etmez); hiç uyarmama (pivotta aynı blok iki satır olur).
- **Sonuç:** 3.5'te `engine/variants.py` ve `unify` adımı geldi.

## 2026-11-10 — Formül yalnız dolu satırlara uygulanır

- **Karar:** Excel'den alınan formüllü sütunlar, verinin dolu olduğu satır sayısı kadar uygulanır.
- **Gerekçe:** Excel'de aşağı çekilmiş formüller boş satırlar üretir; ertesi gün satır sayısı değişir.
- **Alternatif:** Formülü sabit aralığa uygulamak (boş satır ve kayma üretir).
- **Sonuç:** 3.6'da "Boş satırları kaldır" adımı ve Hesapla'da "Yalnız dolu satırlar" seçeneği.

## 2026-11-10 — WMS'ten otomatik veri: arayüz otomasyonu yolu

- **Durum (kullanıcının söyledikleri):** WMS kurulu bir masaüstü programı; zamanlanmış dışa aktarma yok; BT'den veritabanı/API erişimi almak zor; rapor çalıştırılınca kaydedilmemiş Excel olarak açılıyor.
- **Karar:** Kısa vadede açık Excel'den COM ile okuma + WMS penceresinde salt okuma "uygunluk taraması" (pywinauto). Tıklama otomasyonu, tarama sonucu ve BT onayından sonra.
- **Alternatifler:** Veritabanı/API erişimi (en sağlam, ama şimdilik alınamıyor; uzun vadeli tercih olarak BT belgesine yazıldı); ekran koordinatıyla tıklayan RPA (kırılgan); elle dışa aktarma (bugünkü durum).
- **Sonuç:** 3.9'da `engine/wms_probe.py`, komut satırı modu ve Görev Zamanlayıcı penceresi.

## 2026-11-10 — BT'ye bilgilendirme ve izin talebi belgesi

- **Karar:** BT'ye projenin amacını, kod yapısını ve beklentileri anlatan bir belge hazırlansın.
- **Belge:** [docs/BT_BILGILENDIRME.md](BT_BILGILENDIRME.md) (çevrimiçi sürüm: https://claude.ai/artifact/SNWxDGS6wLPHgfDkLRAbpQ).
- **İçerik özeti:** Pilot için üç izin (exe çalıştırma, açık Excel'i COM ile salt okuma, Outlook taslağı); sonraki aşamalar (Görev Zamanlayıcı, WMS otomasyonu, açık oturumlu bilgisayar); isteğe bağlı kod imzalama; uzun vadede salt okuma DB/API ve çok kullanıcılı kullanımda şirket içi sunucu (harici VPS değil).
- **Not:** Belgenin sürüm ve test sayıları 3.9 tarihlidir; BT'ye göndermeden önce güncellenmeli.

## 2026-11-10 — Portföy için tarayıcı sürümü (Pyodide)

- **Bağlam:** Portföy değerlendirmesinde en zayıf alan "gösterilebilirlik"ti (Windows masaüstü uygulaması, görüşmeci deneyemiyor).
- **Karar:** Masaüstü uygulaması kalır; yanına aynı motoru tarayıcıda çalıştıran bir demo yapılıp kişisel sitede (ysfdurak.com) yayınlanır.
- **Seçilen yol:** Pyodide (Python tarayıcıda). Sunucu gerekmez, veri tarayıcıdan çıkmaz; projenin "veri dışarı gitmez" hikâyesiyle örtüşür.
- **Değerlendirilen alternatifler:**
  - Streamlit/FastAPI web demosu: VPS gerekir, veri sunucuya gider.
  - Yalnız demo videosu: düşük etki, etkileşim yok.
  - GitHub'dan indirilebilir .exe: görüşmeci indirip çalıştırmaz.
  - Motoru JavaScript'e yeniden yazmak: iki motorun bakımı.
- **Sonuç:** 3.10'da `web/` klasörü. Motor kodunda değişiklik gerekmedi. Demo sonradan shiftflow.ysfdurak.com'da yayına alındı.

## 2026-12-15 — Çok gözlü tarama soruları

- **Adet/Saat ağırlıklı (M9):** Toplam adet ÷ toplam saat. Düz ortalama kısa işleri şişiriyordu (Ayşe 121,76 yerine 110,77).
- **Vardiya günü (M19, M20):** Dönem ve tarih filtresinde seçenek; varsayılan başlangıç 07:00. Varsayılan davranış takvim günü olarak kaldı: kayıtlı akışların sonucu değişmez.
- **TOPLAM satırı (M7):** Sessizce atılmaz; uyarıda tek tıkla adım eklenir. Yalnız tablonun dibine bakılır, ortadaki "Toplam" değeri veri sayılır.
- **Oran sütunu (M11):** Bir sütuna bölünen değer orandır, sabite bölmek birim çevirmektir. Formülü bilinmeyen kaynak sütununda "Adet/Saat" gibi birim adları oran sayılmaya devam eder.
- **Uyarılar sayfası:** Varsayılan açık; şablon kullanan kurum Rapor ayarları'ndan kapatır.
- **Demo akışı (M30):** Adımlar localStorage'da saklanır, yüklenen veri saklanmaz.
- **M38:** Bağlı özeti bozan adımı kapatma engeli kalır (adım silmeyle aynı kural).
- **M33:** Filtrede 'bugün' ve 'dün'; çalıştırıldığı güne göre.
- **Sonraya bırakılan:** tarayıcı demosunda çok koşullu (ve/veya) filtre (M72), formülde `%` işleci (M74).

## 2026-12-15 — Masaüstü ve tarayıcı demosu her zaman eşit

- **Durum:** Demo masaüstünün alt kümesiydi: motorun 28 adımından 14'ünün demoda formu yoktu (Birleştir, Alt alta ekle, Dönem filtresi, Kural tablosu…), filtre tek koşulluydu. Excel çıktısı da ayrıktı: "Rapor bilgisi" sayfası ve bütün adım uyarıları yalnız demoda, İngilizce etiketler yalnız demoda yazılıyordu.
- **Karar (kullanıcı):** "Tarayıcı ve masaüstünü her zaman eşitle." Demoya bütün adımlar eklendi; masaüstü çıktısı demoyla aynı sayfaları taşır.
- **Ayrıntı:** Şablon kullanan kurum raporunda iki ek sayfa (Uyarılar, Rapor bilgisi) varsayılan kapalıdır; Rapor ayarları'ndan açılır. Şablonsuz raporda ve demoda açıktır. Dönem filtresinin dönemi masaüstünde araç çubuğundan, demoda adım formundan seçilir (demoda araç çubuğu yok).
- **Eşitliğin dışında kalanlar (bilerek):** Windows'a bağlı işler (açık Excel/WMS'ten okuma, Görev Zamanlayıcı, Outlook taslağı, arşiv klasörü, kurum şablonu, grafikler, parametreler) masaüstündedir; tarayıcıda karşılıkları yok ya da veri tarayıcıdan çıkmaz sözüyle çelişir.
- **Koruma:** `tests/test_esitleme.py` (motorun her adımı demoda; iki yolun Excel kitabı aynı, Türkçe ve İngilizce), `tests/test_web_esitleme.py` (formlar gerçek tıklamayla, İngilizcede Türkçe kalmaz).

