# Durum

Bu tablo projenin şu anki gerçek durumudur; ayrıntı `docs/` altındaki proje rehberindedir.
Her sürümde ya da doğrulamada güncellenir; `tools/durum-kontrol.mjs` CI'da tutarlılığını denetler (şablon: ysfdurak.com/sablonlar/durum).

| Alan | Değer |
|---|---|
| **Sürüm** | 3.17.0 |
| **Son doğrulama** | 2026-12-29 · Excel adlı 58 formül 400 satırda LibreOffice ile karşılaştırıldı, yuvarlama 32.001 tutarda tam ondalık hesapla aynı; testler gerçek Windows makinesinde (CI), paket orada açılıp kapandı · önceki: 2026-12-22 · İngilizce ve ABD dosyaları: 533 gerçek CSV pandas'la karşılaştırıldı, masaüstü penceresi 100 gerçek dosyayla İngilizce sürüldü (ekransız Qt, Linux); 528 test · önceki: 2026-12-22 · ortak ekran testi kuruldu (`tests/ekran/ekran.json`, yerelde 9 denetim 0 bulgu, `web.yml`'de) · önceki: 2026-12-19 · tur 2 (kötü niyetli dosya): HTML, formül, 600 harf, 1e308, −0, NaN ve 0001 yılı içeren CSV tarayıcı demosunda yüklendi; ekranda HTML öğe yok, Excel'de yük metin hücresi (`<f>` 0); geliştirme sunucusu başka kökenden komut kabul ediyor ve kardeş klasörü okuyordu, düzeltildi (`tests/test_tur2_dev_sunucu.py`); 522 test geçti · önceki: 2026-12-15 · 3.14.0: masaüstü ve tarayıcı demosu eşitlendi (demoya 15 adım, çok koşullu filtre, formülde %, masaüstü Excel çıktısında Rapor bilgisi); 515 test ve Pyodide uçtan uca test geçti · önceki: 3.13.0: vardiya günü, TOPLAM satırını çıkarma, 'bugün'/'dün', Uyarılar sayfası ayarı; tüm testler geçti, Windows CI exe açılışını denedi · önceki: 2026-12-14 · Yardım → Geri bildirim ver (kurum geri-bildirim.json); pytest 434+4 geçti, İngilizce pencere denendi · önceki: 2026-12-07 · İngilizce arayüz: tarayıcı demosu (`?lang=en`) ve masaüstü (Görünüm → English interface); 421 test geçti, iki arayüz de İngilizcede tarandı. Windows'ta İngilizce elle deneme bekliyor |
| **Test** | `pytest` + web derleme + Pyodide uçtan uca test + Excel yazma performans bütçesi + arayüz dili denetimi |
| **Demo** | https://shiftflow.ysfdurak.com/ |
| **Yayın** | Tarayıcı demosu Cloudflare; Windows paketi `windows.yml` → GitHub Releases |
| **Bilinen sınır** | 3.14.0 paketi Windows’ta örnek akışla denendi (15 Aralık 2026); İngilizce arayüz ve gerçek kurum verisi Windows’ta denenmedi. CSV'de alan sayısı başlıktan fazla olan satır alınmaz (uyarıda sayısı, ilk 10 satırın kendisi ve toplamların eksik olduğu yazar; hepsi `df.attrs["skipped_rows"]`'ta saklanır, arayüzde indirilemez); satırların çoğu fazla alanlıysa dosya okunmaz. Harf farkı gözetmeyen eşitlik Türkçe ya da düz küçültmeyle kurulur: `KIL` ile `KİL` ayrı, `IST-01` ile `ist-01` aynı; pencere işlevlerinin gruplaması yalnız Türkçe küçültmeyi kullanır. Baştaki sıfır yalnız dosyada yazıyorsa korunur: Excel'de sayı olarak saklanıp `00000` biçimiyle gösterilen hücre sıfırsız okunur. |
| **Sonraki adım** | Windows v3.17.0 paketini gerçek kurum verisiyle ve İngilizce arayüzle Windows’ta dene. |

Commit bilgisi bilerek bu tabloda yok: belge kendi commit'ini yazamaz; doğrulanan commit, CI çalıştırmasının özetinde görünür.
