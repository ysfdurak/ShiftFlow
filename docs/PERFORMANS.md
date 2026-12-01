# Performans: büyük WMS raporları

Denetim GH-004 (1 Aralık 2026). Ölçüm aracı: `python tools/performans.py` · bütçe testi: `tests/test_performans.py` (CI'da Windows ve Linux).

## Ne ölçüldü

Sentetik toplama raporu (13 sütun; sipariş, personel, bölge, adet, tarih) + 400 kişilik personel listesi. Örnek iş akışının adımları: boş bölge filtresi, gerçekleşme % hesabı, koşullu sütun, personelle birleştirme, vardiya × bölge pivotu, ekip özeti gruplama ve sıralama. Linux, tek çekirdek, Python 3.13.

| Kaynak satır | Hesap (tüm akış) | Excel'e yazma, "Detay" sayfası (lxml ile) | Tepe bellek (Python) |
| ---: | ---: | ---: | ---: |
| 50.000 | 0,8 sn | 5,4 sn | 19 MB |
| 200.000 | 3,1 sn | 23 sn | 73 MB |
| 500.000 | 7,5 sn | (ölçülmedi) | 192 MB |

## Ne bulundu, ne yapıldı

- **Darboğaz hesap değil, Excel'e yazma.** openpyxl hücre hücre yazar. lxml kurulu değilken saf Python XML yazıcısı kullanılıyordu: 50 bin satır **20,5 sn**. lxml eklendi (`requirements.in`) ve exe'den çıkarılması kaldırıldı (`shiftflow.spec`): **5,2 sn** (4 kat). `test_lxml_kurulu_openpyxl_hizli_yazar` bu kazancın sessizce kaybolmasını engeller.
- **Arayüz donmaz:** akış ayrı iş parçacığında çalışır (`tests/test_worker.py`); uzun yazımda ilerleme gösterilir.
- Bellek, 500 bin satırda bile 200 MB civarında; bir depo bilgisayarı için sorun değil.

## Hedefler (bütçe)

| | Hedef | Test |
| --- | --- | --- |
| 200 bin satır hesap | < 30 sn | `test_200_bin_satir_hesap_butcesi` |
| 30 bin satır Excel çıktısı (2 sayfa) | < 60 sn | `test_30_bin_satir_excel_yazma_butcesi` |
| Tepe bellek | < 1,5 GB | iki testte de |

> ⚠️ **Şöyle daha iyi olur:** 100 binin üzerinde satırlık çıktılar için şablonsuz yazımda `xlsxwriter` (sabit bellekli, C hızında) ayrı bir yol olabilir; şablonlu yazım openpyxl'de kalmak zorunda (şablonu okuyup üstüne yazar). Gerçek kullanımda bu boyutta çıktı görülürse ele alınır.
>
> 🧪 **Bir test daha:** Windows'ta, gerçek bir WMS dışa aktarımıyla (en büyük günlük dosya) `python tools/performans.py --satir <dosyadaki satır>` yerine uygulamada akışı çalıştırıp süreyi not et; Windows Defender'ın gerçek zamanlı taraması yazımı yavaşlatabilir.
