# ShiftFlow Data Studio — proje dokümanı (hâkimiyet rehberi)

Bu belge projenin merkezidir: ne yaptığını, neden böyle kurulduğunu, nasıl test edildiğini ve mülakatta nasıl savunulacağını anlatır. Kodun ayrıntılı haritası [MIMARI.md](MIMARI.md)'dedir; burada tekrar edilmez, gerektiği yerde bağlantı verilir. Ortak konular (GitHub, Cloudflare, testler, mimari) ysfdurak.com Hâkimiyet el kitaplarındadır.

## 0. Nasıl okunur

| Katman | Süre | Ne okunur |
|---|---|---|
| Özet | 15 dk | 1, 2, 9 (ilk 5 soru) |
| Tur | 1 saat | 1–4, 5'in ilk iki dersi, 7, 8 |
| Derin | birkaç oturum | 5'in tamamı, MIMARI.md, 11a laboratuvarı |

İlerleme tablosu (sen doldur: ✓ / tarih):

| Bölüm | Okudum | Kendi cümlemle anlattım | Bozup düzelttim |
|---|---|---|---|
| 2. Sorun ve kararlar | | | — |
| 5.1 İmza ve önbellek | | | |
| 5.2 Güvenli değişiklik (`_commit`) | | | |
| 5.3 Açık raporu tanıma | | | |
| 5.4 İngilizce arayüz katmanı | | | |
| 5.5 Tarayıcı demosu | | | — |
| 7. Testler | | | |

## 1. Bir bakışta

| | |
|---|---|
| **Ne** | Excel'de her gün elle yapılan rapor hazırlığını (temizle, filtrele, hesapla, birleştir, pivot, çıktı) bir kez tanımlayıp sonraki günlerde tek tıkla yeniden çalıştıran Windows masaüstü uygulaması |
| **Kimin için** | WMS'ten (depo yönetim sistemi) her vardiya rapor alan şef ve uzmanlar; Excel'i iyi bilen ama kod yazmayan kullanıcı |
| **Teknoloji** | Python 3.10+, pandas, openpyxl, PySide6 (Qt); tarayıcı demosu Pyodide |
| **Canlı demo** | https://shiftflow.ysfdurak.com/ (İngilizce: `?lang=en`) |
| **Depo** | https://github.com/ysfdurak/ShiftFlow |
| **Sürüm** | 3.17.0 (29 Aralık 2026, masaüstü ve tarayıcı demosu eşit) |
| **Boyut** | ~21.400 satır Python (motor + arayüz), 614 otomatik test (24 Aralık 2026'da sayıldı) |
| **Durum** | Çalışır; gerçek Excel/Outlook COM ve gerçek WMS raporuyla saha denemesi bekliyor |

## 2. Sorun ve senin kararların

**Sahadaki sorun.** WMS masaüstü bir program; zamanlanmış dışa aktarma yok, BT'den veritabanı ya da API erişimi almak zor. Rapor çalıştırılınca Excel'de *kaydedilmemiş* bir kitap olarak açılıyor (Kitap1, Kitap3…). Şef bu kitabın yanına her gün aynı formüllü sütunları (DÜŞEYARA, EĞER, EĞERSAY), ayrı sayfadaki referans listeleriyle eşleştirmeleri ve kuralları elle ekliyor; vardiya sonu raporunu, önceki vardiyayla kıyası ve maili hazırlıyor. Hata payı yüksek, iş tekrar ediyor, kişiye bağlı.

**Kullanıcının (senin) koyduğu kurallar** — mülakatın asıl konusu bunlar:

1. Açık (kaydedilmemiş) WMS raporu **bir kez tanımlanmış** tanımdan tanınsın; biçim değişikliği yakalansın; "Rapor oluştur" tek tuş olsun.
2. Excel'deki formüllü sütunlar ve referans eşleştirmeleri taşınabilsin; kurallar tablo olarak yazılabilsin.
3. Günlük arşiv, geçmişe dönük rapor, görseller, özel sütun adları, önceki vardiya verisiyle vardiya sonu raporu ve mail.
4. Dönem/vardiya kullanıcı seçimli, varsayılan otomatik hesaplanan vardiya. Arşiv tek kullanıcılı; vardiya maili çok alıcılı.
5. Önce alternatifler önerilsin, onaydan sonra başlansın; V2 dosyaları paylaşılmadı, sıfırdan Claude'un önerdiği yaklaşımla yazıldı.
6. Windows denemesini izledikten sonra ekran kalabalık bulundu → sadeleştirme + uygulama içi rehber (tanıtım turu, örnekle başla, bağlamsal yardım).
7. Tarayıcı sürümü portföy demosu olarak sitede yayınlansın (Kasım 2026); BT'ye proje amacını anlatan bir brifing.
8. İngilizce sürüm (Aralık 2026): Excel/rapor otomasyonu evrensel bir konu, yabancı işveren de görebilir. Veri ve sütun adları Türkçe kalır (Türkçe WMS raporu için yapıldı).

**Ürünü benzerlerinden ayıran ne?**

| Benzer | Ne yapar | ShiftFlow'un farkı |
|---|---|---|
| Excel Power Query | Dönüşüm adımlarını kaydeder | Açık, *kaydedilmemiş* kitabı başlıktan tanımaz; bayat veri, vardiya/dönem, arşiv ve mail yok; Excel formülünü adıma çevirmez |
| Excel makrosu (VBA) | Tıklamaları tekrarlar | Hücre adresine bağlı, sütun yeri değişince sessizce yanlış hesaplar; ShiftFlow sütun adına bağlı ve değişikliği durdurup sorar |
| KNIME / Alteryx | Görsel veri akışı | Ağır, lisanslı ya da öğrenmesi uzun; Excel kullanıcısının diliyle konuşmaz |
| RPA (UiPath) | Ekranı tıklar | Veriyi dönüştürmez; ShiftFlow'da RPA yalnız sonraki aşama (WMS teşhisi hazır) |

## 3. Mimari ve veri akışı

```mermaid
flowchart LR
  WMS[WMS masaüstü] -->|rapor çalıştır| XL[Excel: Kitap3 kaydedilmemiş]
  XL -->|COM, yalnız okuma| ID[Tanıma: başlık satırı + puan]
  ID --> S[Session]
  subgraph Motor [shiftflow/engine — Qt yok]
    S --> WF[Workflow: kaynak · veri kümesi · adım]
    S --> C[(LRU önbellek, SHA-1 imza)]
    WF --> OP[operations: saf fonksiyonlar]
    OP --> EX[expression: güvenli formül dili]
  end
  S --> OUT[excel_out: Excel + grafik + şablon]
  S --> AR[(archive.db: dönem arşivi)]
  S --> ML[mailer: taslak / Outlook]
  UI[shiftflow/ui — PySide6] <--> S
  WEB[web/ — Pyodide köprüsü] <--> S
```

Üç katman: **arayüz** (Qt ya da tarayıcı) yalnız `Session`'ı çağırır; **Session** hesaplama, önbellek ve geri almayı yönetir; **işlemler** girdiyi değiştirmeyen saf fonksiyonlardır. Ayrıntı: [MIMARI.md §1–2](MIMARI.md).

### 3a. Veri modeli dersi

Veri saklanmaz, **tarif** saklanır. İş akışı JSON'unda üç şey vardır:

| Kavram | Ne tutar | Örnek |
|---|---|---|
| Kaynak (`SourceSpec`) | Dosya yolu, sayfa, beklenen sütunlar, sütun eşleme | "Toplama": `toplama_*.xlsx`, `Toplanan Miktar → Toplanan Adet` |
| Veri kümesi (`Dataset`) | Bir başlangıç + doğrusal adım listesi | "Detay" = Toplama ⨝ Personel, sonra filtre |
| Adım (`Step`) | `id`, `op`, `params`, `enabled`, `note` | `{"op": "filter", "params": {"column": "Bölge", ...}}` |

Depo benzetmesi: kaynak "rampaya gelen palet", veri kümesi "hat", adım "hattaki istasyon". Hatlar birbirine bağlanabilir (birleştirme), ama her hattın içi düz bir sıradır. Kullanıcı Excel'deki gibi "bu tabloya şunu yap" diye düşünür; aradaki bağımlılık grafiği (DAG) arka planda kalır.

**Neden böyle?** Girdiler adım kimliğine değil *veri kümesi adına* bağlı. "Toplama"ya filtre eklenince ona bağlı pivot bunu kendiliğinden görür. Kimliğe bağlansaydı pivot eski adımda takılı kalırdı.

## 4. Teknoloji seçimleri

| Karar | Seçilen | Elenenler ve neden |
|---|---|---|
| Dil | Python | C#/.NET: Excel'e yakın ama veri işleme kütüphanesi zayıf; VBA: test yok, sürüm yönetimi zor |
| Veri | pandas | Polars: daha hızlı ama Pyodide desteği ve kullanıcı/BT tanışıklığı az; saf Python: 500 bin satırda yavaş |
| Arayüz | PySide6 (Qt, LGPL) | Tkinter: tablo ve şerit zayıf; Electron: ağır, ikinci dil (JS); PyQt: GPL lisansı |
| Excel yazma | openpyxl + lxml | xlsxwriter: hızlı ama şablon okuyamaz (şablona yazma şart); COM ile yazma: Excel açık olmak zorunda, yavaş |
| Excel okuma (açık kitap) | pywin32 COM, ROT taraması | Dosyadan okuma: WMS kitabı kaydedilmemiş, diskte yok |
| Formül dili | Kendi küçük ayrıştırıcısı | `eval`: kullanıcı formülü kod çalıştırabilirdi; pandas `query`: Excel diline benzemiyor |
| Yerel kayıt | SQLite (kütüphane, arşiv) | JSON dosyaları: dönem bazında silme/değiştirme ve aralık sorgusu zor; sunucu DB: tek kullanıcılı iş için fazla |
| Paket | PyInstaller (klasör) | MSI kurulumu: yönetici izni ister; tek dosya exe: her açılışta açılması yavaş |
| Demo | Pyodide (tarayıcıda Python) | Sunucuda çalıştırma: veri sunucuya gider, VPS gerekir; JS'e yeniden yazma: iki motor |

## 5. Kod turu (ders biçiminde)

### 5.1 İmza ve önbellek: neden geri al anında olur?

1. **Neden var:** 500 bin satırda her tıklamada bütün akışı baştan hesaplamak saniyeler sürer. Geri al da yeniden hesap gerektirirdi.
2. **Kavram:** Her ara sonuca, onu üreten tarifin parmak izi (SHA-1) ad olarak verilir. Aynı tarif → aynı ad → hazır sonuç. Depo benzetmesi: palete takılan etiket; etiket aynıysa paleti yeniden toplamazsın, raftan alırsın.

```mermaid
flowchart LR
  K["kaynak imzası = özet(ad, veri sürümü, eşleme)"] --> A1["adım1 imzası = özet(önceki, op, params)"] --> A2[adım2 imzası] --> A3[...]
```

3. **İçeride ne oluyor:** `shiftflow/engine/session.py`

```python
def _h(*parts) -> str:
    m = hashlib.sha1()
    for p in parts:
        m.update(json.dumps(p, sort_keys=True, ensure_ascii=False, default=str).encode())
        m.update(b"|")
    return m.hexdigest()
```

   - `json.dumps(..., sort_keys=True)`: sözlük anahtarlarının sırası farklı olsa da aynı metin çıkar; aynı tarif hep aynı imzayı verir.
   - `b"|"`: parçalar arasına ayraç; `("ab","c")` ile `("a","bc")` karışmaz.
   - Sonuç `_cache` adlı `OrderedDict`'te LRU (en eski kullanılan atılır) olarak 48 tabloya kadar tutulur.
   - Yeni gün verisi bağlanınca (`bind_source`) kaynağın sürüm numarası artar → bütün zincirin imzası değişir → eski sonuçlar kendiliğinden kullanılmaz. Ayrı bir "önbelleği temizle" mantığı yok.
4. **Karar ve sonucu:** Bedeli bellek (her ara sonuç ayrı tablo, 500 bin satırda ~190 MB tepe). Kazanç: geri al/yinele ve parametre değişikliği yalnız etkilenen adımı hesaplar.
5. **Yanlış / doğru:**

```python
# Yanlış: önbelleği adım numarasına göre tutmak
cache[(dataset, step_index)] = df   # adım silinince/taşınınca başka adımın sonucu döner
# Doğru: tarifin içeriğine göre
cache[_h(prev_sig, step.op, step.params)] = df
```

6. **Kendin dene:** `python -m pytest -q tests -k "cache or undo"`. Beklenen: hepsi geçer. Bir testte "hesaplama sayacı" artıyorsa önbellek ıskalıyor demektir.
7. **Kontrol soruları:**
   - Geri al neden yeniden hesap gerektirmez? <details><summary>Cevap</summary>Eski tanımın imzaları önbellekte duruyor.</details>
   - Parametre `{Hedef Oran}` değişince hangi adımlar yeniden hesaplanır? <details><summary>Cevap</summary>Yalnız `uses_params` olan adımlar ve sonrası; parametre yalnız onların imzasına girer.</details>

### 5.2 Güvenli değişiklik: `_commit` hatalı adımı nasıl reddeder?

1. **Neden var:** Kullanıcı bir sütunu yeniden adlandırınca ona bağlı pivot bozulabilir. Bunu ancak rapor günü fark etmek pahalıdır.
2. **Kavram:** "Önce prova, sonra uygulama." Değişiklik tanımın **kopyasında** denenir, bağlı tüm veri kümeleri hesaplanır; yeni hata çıkarsa eski tanıma dönülür.
3. **İçeride ne oluyor:** `session.py` → `_commit`

```python
before = self._snapshot()                      # geri alma noktası
before_errors = set(self._errors_for(...))     # zaten bozuk olanlar
trial = self.workflow.clone(); mutate(trial); trial.validate()   # döngü vb. kontrol
self.workflow = trial
for t in targets:                              # değişen küme + ona bağlı olanlar
    if t in before_errors: continue            # eski sorun yeni düzeltmeyi engellemesin
    try: self._compute(t, None)
    except ShiftFlowError as exc:
        self.workflow = old                    # geri dön
        raise ShiftFlowError(f"Bu değişiklik '{t}' veri kümesini bozuyor: ...")
```

4. **Karar ve sonucu:** Her değişiklikte bağlı kümeler hesaplanır; önbellek sayesinde çoğu anında gelir. Zaten bozuk kümeler kontrol dışı: aksi hâlde kullanıcı bir hatayı düzeltmeye çalışırken başka eski hata yüzünden hiçbir şey yapamazdı.
5. **Yanlış / doğru:** Yanlış: değişikliği doğrudan `self.workflow` üzerinde yapıp hata olursa elle geri sarmak (yarım kalan değişiklik riski). Doğru: kopyada dene, başarılıysa değiştir.
6. **Kendin dene:** Demoda örnek akışı aç, "Detay"daki bir sütunu yeniden adlandır; pivot o sütunu kullanıyorsa "Bu değişiklik 'Vardiya x Bölge' veri kümesini bozuyor" iletisi gelir ve hiçbir şey değişmez.
7. **Kontrol:** Kapalı bir adımın ürettiği sütunu sonraki adım kullanıyorsa ne olur? <details><summary>Cevap</summary>`_commit` doğrulamada hata görür ve kapatmayı reddeder.</details>

### 5.3 Açık raporu tanıma: "Kitap4" nasıl bulunur?

1. **Neden var:** WMS kitabının adı her gün değişir, sayfa adı "Sheet1"dir, üstünde 2–3 başlık/tarih satırı olabilir. Değişmeyen tek şey sütun başlıkları.
2. **Kavram:** Her açık sayfanın ilk 30 satırına bakılır; "tanımın anahtar sütunlarının yüzde kaçı bu satırda?" En yüksek oranlı satır başlıktır. Oran ≥ 0,80 ise aday.
3. **İçeride ne oluyor:** `shiftflow/engine/reports.py`

```python
def score_sheet(defn, workbook_name, sheet_name, preview):
    header, score = find_header_row(preview, defn.key_columns, defn.column_map)
    if defn.workbook_hint:
        score += 0.05 if norm(defn.workbook_hint) in norm(workbook_name) else -0.2
    ...
out.sort(key=lambda c: (-c.score, c.saved))   # eşit puanda kaydedilmemiş (yeni açılan) önce
```

   - İpucu uyarsa küçük ödül (+0,05), uymazsa büyük ceza (−0,2): ad bilgisi yardımcıdır, belirleyici değildir.
   - İlk iki aday arasında 0,05'ten az fark → "birden çok uygun rapor", kullanıcı seçer. **ShiftFlow tahmin yürütmez.**
   - Açık kitaplar Windows'un çalışan nesneler tablosu (ROT) taranarak bulunur; WMS raporu ayrı bir Excel örneğinde açtığında `GetActiveObject` yalnız birini görürdü.
   - Sayfa `UsedRange.Value` ile tek çağrıda okunur (hücre hücre okumak dakikalar sürerdi).
4. **Karar ve sonucu:** Başlık tabanlı tanıma, kitap adı değişse de çalışır; bedeli, sütun adı değişince kullanıcıya eşleme ekranı açılması. Onaylanan eşleme rapor tanımına yazılır ve o raporu kullanan bütün akışlar öğrenir.
5. **Yanlış / doğru:** Yanlış: "adı Kitap ile başlayan son kitap" kuralı (dünkü rapor açık kalırsa onu alır). Doğru: puan + belirsizlikte sor + bayat veri kontrolü (içerik özeti son çalıştırmayla aynıysa uyar).
6. **Kendin dene:** `python -m pytest -q tests -k "report or tani"` (sahte Excel nesneleriyle 21 motor + 10 arayüz testi).
7. **Kontrol:** Kullanıcı raporu WMS'ten yenilemeyi unuttu; nasıl yakalanır? <details><summary>Cevap</summary>İçerik özeti son başarılı çalıştırmayla aynı → "son çalıştırmayla aynı veri".</details>

### 5.4 İngilizce arayüz katmanı (3.12.0)

1. **Neden var:** Kaynak kodda ~1.800 Türkçe arayüz metni var. Her birini `tr("...")` gibi bir fonksiyona sarmak yüzlerce dosyada değişiklik ve kaçırma riski demekti.
2. **Kavram:** "Görüntü katmanında çeviri." Kod Türkçe kalır; İngilizce seçilince Qt'nin ekrana metin yazan yöntemleri (`QLabel.setText`, düğme oluşturma, mesaj kutuları, menüler, ipuçları) sarılır ve her metin sözlükten (`shiftflow/ui/dil_en.tsv`, ~1.730 satır) geçirilir. Türkçede hiçbir şey sarılmaz.
3. **İçeride ne oluyor:** `shiftflow/ui/dil.py`

```python
def _wrap_method(cls, name, positions=(0,), keywords=()):
    original = getattr(cls, name)
    if getattr(original, "_sf_dil", False):   # iki kez sarma
        return
    @wraps(original)
    def wrapper(self, *args, **kwargs):
        args = list(args)
        for p in positions:
            if p < len(args) and isinstance(args[p], str):
                args[p] = T(args[p])            # metni sözlükten geçir
        return original(self, *args, **kwargs)
    wrapper._sf_dil = True
    setattr(cls, name, wrapper)                  # sınıfın yöntemini değiştir (monkeypatch)
```

   `T()` sırası: birebir eşleşme → `&` kısayolsuz → HTML parçaları → şablon (`{n}` sayı, `{q}` tırnaklı ad, `{m}`) → satırlar → " · " parçaları → cümleler → "a: b" → kalıplar. Böylece "12 satır silindi" gibi sayılı metinler tek sözlük satırıyla (`{n} satır silindi`) çevrilir.
   - Excel fonksiyon adları ayrı: formül ekranında İngilizce adlar (`VLOOKUP`, `IF`) gösterilir; motor iki dili de kabul eder (`expression.EN_NAMES`, `english_names()`).
   - Kullanıcı verisi (tablo hücresi, sütun adı, açılır liste değeri) bilerek çevrilmez.
4. **Karar ve sonucu:** Kod değişikliği küçük, Türkçe sürüm risk almadı. Bedeli: Qt'nin iç sınıflarına bağımlılık ve "ekrana nereden metin çıkıyor" listesinin eksik kalma riski. Bu risk testle kapatıldı (aşağıda).
5. **Yanlış / doğru:** İlk tarama yalnız Türkçe harf (ç, ğ, ı…) arıyordu; "Temizle", "Tip", "Rapor paketleri" bu harfleri içermediği için kaçtı ve Windows denemesinde görüldü. Doğru ölçüt: ekrandaki metin **kaynak koddaki bir metin sabitiyle aynıysa** çevrilmemiştir (`tools/dil_tarama.py`, `ast` ile kaynak metin kümesi). **İkinci ders (24 Aralık 2026):** ekranı gezen tarama, açmadığı pencereyi görmez; "Rapor oluştur" pencereleri böyle kaçtı. `tools/dil_statik.py` pencere açmadan kaynak koddaki bütün metinleri sözlükten geçirir. İki tarama birbirini tamamlar: biri "ekranda ne görünüyor", öbürü "kodda ne yazıyor" diye sorar.
6. **Kendin dene:** `QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_ui_dil_tarama.py`. Sonra `dil_en.tsv`'den "Temizle" satırını sil ve yeniden çalıştır: test düşmeli. Satırı geri koy.
7. **Kontrol:** Açılır listedeki "Toplam" neden İngilizceye çevrilmez? <details><summary>Cevap</summary>QComboBox bilerek sarılmaz; değer metniyle okunur, çevirmek seçilen değeri bozar. Etiketler `addItem(metin, değer)` ile ayrı tutulur.</details>

### 5.5 Tarayıcı demosu: aynı motor tarayıcıda

- Motor Qt'ye bağlı olmadığı ve Windows'a özgü içe aktarmalar (COM, pywinauto) yalnız kullanıldıkları fonksiyonun içinde olduğu için **motorda tek satır değişmeden** Pyodide ile tarayıcıda çalıştı.
- `web/app.js` (ekran) → `sfweb.dispatch(komut, json)` (köprü) → `Session`. Köprü her zaman JSON döner.
- **Hazır rapor önerisi** (`engine/suggestion.py`, iki arayüzde): dosya gelince en uygun kategori ve tutar sütunu adına ve içeriğine göre seçilir. Birim fiyat, oran, yıl ve sıra numarası toplanmaz. Emin olunamazsa öneri çıkmaz. *Bu yapı uygun değil:* tekrarlı satırı her zaman atmak; kayıt numarası olmayan dosyada aynı iki satır iki gerçek satış olabilir. Onun için yalnız numara varsa atılır, yoksa söylenir. Öneri bir gün yalnız demoda kaldı: kural köprüye (`sfweb.py`) yazıldığı için masaüstü onu göremiyordu. Karar veren kod motorda durur, arayüzler yalnız gösterir.
- Dosya Pyodide'nin bellekteki sanal diskine yazılır; sayfa kapanınca silinir. Ağ isteği yok: Playwright testi yükleme/indirme sırasında ağı izler.
- Ayrıntı: [MIMARI.md §13g](MIMARI.md), [web/README_WEB.md](../web/README_WEB.md).

### 5.6 Adı Excel, içi başka: dosyayı uzantısından değil baytlarından tanımak

1. **Neden var:** WMS ve ERP ekranlarının çoğu "Excel'e aktar" deyince `.xls` adlı bir **web sayfası** indirir. Excel uyarıp açar, program "Excel dosyası okunamadı" derdi. Parolalı ve yarım inmiş dosya da aynı cümleyi alıyordu; kullanıcı ne yapacağını bilmiyordu.
2. **Kavram:** Uzantı kolinin üstündeki etikettir, ilk baytlar içindeki üründür. Etikete değil ürüne bakılır.
3. **İçeride ne oluyor:** `shiftflow/engine/io.py › _file_kind`

```python
head = fh.read(4096)
if head.startswith(_OLE):                      # eski Excel kabı: parolalı .xlsx de böyle başlar
    return "parola" if "EncryptedPackage".encode("utf-16le") in head + fh.read(1 << 20) else "xls"
if head.startswith(b"PK"):                     # .xlsx aslında zip'tir
    return "zip"
…                                              # "<html", "<table" ile başlıyorsa web sayfası
```

   Web sayfasıysa en dolu tablo okunur (`_Tables`, Python'un kendi `html.parser`'ı; ek kütüphane yok). Birleşik hücre (`rowspan`) boş kalan satırlarıyla bildirilir. Geri kalanında ileti ne olduğunu ve ne yapılacağını söyler.
4. **Karar ve sonucu:** Dosya adı iletide tırnak içinde yazılır; çeviri katmanı tırnaklı adı `{q}` sayar, böylece ileti İngilizcede de çıkar. Bedeli: gerçek `.xls` parolası ancak okuma motorunun hatasından anlaşılır.
5. **Yanlış / doğru:** Yanlış: her hatada "bozuk, parola korumalı veya kilitli olabilir" demek. Doğru: tek neden, tek adım.
6. **Kendin dene:** `python -m pytest -q tests/test_dosya_turu.py`.
7. **Kontrol:** WMS `.xls` indirdi, Excel "biçim ve uzantı eşleşmiyor" dedi. ShiftFlow ne yapar? <details><summary>Cevap</summary>İçinin web sayfası olduğunu görür, en büyük tabloyu okur ve bunu kaynak adımında yazar.</details>

### 5.7 Çeviride sayının sırası

"3.000 satırın ilk 200 satırı" İngilizcede ters sırayla söylenir. Sözlük sayıları soldan sağa doldurduğu için "first 3,000 of 200 rows" yazıyordu. Daha kötüsü birleştirme uyarısındaydı: "Satır sayısı 100 yerine 160 olacak" cümlesi "100 instead of 160" oluyordu. Artık sözlükte sıra numarası yazılabilir: `first {n2} of {n1} rows`. Numarasız `{n}` eskisi gibi soldan sağa dolar.

### 5a. "Şunu değiştirmek istersem" haritası

| Değişiklik | Dokunulacak yerler (sırayla) |
|---|---|
| Yeni işlem türü (ör. "Boşları doldur") | `engine/operations.py` (`register`) → `ui/dialogs.py` (diyalog) → `ui/main_window.py` (`step_acts`) → `ui/palette.py` (arama) → `dil_en.tsv` → `tests/test_operations.py` |
| Yeni formül fonksiyonu | `engine/expression.py` (`FUNCTIONS`, `FUNCTION_HELP`, `EN_NAMES`) → çeviriciye gerekiyorsa `excel_formula.py` (`NAME_MAP`) → test |
| Yeni arayüz metni | Kodu yaz → `dil_en.tsv`'ye satır ekle → `test_ui_dil_tarama` ve `test_dil_statik` geçmeli; tırnaksız ad `{s}`, iç içe ileti `{t}`, yalnız tablo başlığı `başlık:` |
| İş akışı JSON'una alan | `workflow.py` → `schema_version` artır → `MIGRATIONS`'a dönüştürücü → eski dosya testi |
| Demo ekranı | `web/app.js` + `web/i18n-en.js` → `python web/build_web.py` → `python web/e2e_test.py --pyodide` |

## 6. Sunucu ve yayın

Sunucu yok; iki yayın yolu var:

| Ne | Nasıl | Nerede izlenir |
|---|---|---|
| Tarayıcı demosu | `main`'e her gönderimde Cloudflare Workers derler (`python3 web/build_web.py`), `web/dist` statik varlık olarak yayınlanır (`wrangler.jsonc`) | Cloudflare → Workers & Pages → shiftflow |
| Windows paketi | `.github/workflows/windows.yml`: testler Windows'ta, PyInstaller exe, açılış testi; GitHub'da sürüm yayımlanınca zip Releases'a eklenir | https://github.com/ysfdurak/ShiftFlow/actions |
| Güvenlik başlıkları | `web/_headers`: sıkı CSP, Pyodide için `wasm-unsafe-eval` | Tarayıcı geliştirici araçları |

**Sürüm çıkarma:** `__init__.py`, `DURUM.md`, `CHANGELOG.md` → PR → birleştir → https://github.com/ysfdurak/ShiftFlow/releases/new adresinde `vX.Y.Z` etiketiyle "Publish release". (Bu oturumdaki vekil, etiket göndermeyi engellediği için 3.12.0 yayını kullanıcıya bırakıldı.)

## 7. Testler ve kontroller

| Katman | Komut | Ne yakalar |
|---|---|---|
| Motor | `python -m pytest -q tests -k "not ui"` | İşlem, birleştirme, pivot, JSON, okuma/yazma, Türkçe sayı/tarih |
| Arayüz (ekransız Qt) | `QT_QPA_PLATFORM=offscreen python -m pytest -q` | Gerçek diyaloglar ve pencere akışları |
| Dosya türü | `tests/test_dosya_turu.py` | Web sayfası olan .xls, parolalı, yarım inmiş, eski XML; her birinin iletisi iki dilde |
| Demo İngilizcesi | `tests/test_web_dil_iletileri.py` | Uzun dosyada sayı sırası, hata iletisi, tarih yazımı |
| Dil denetimi | `tests/test_ui_dil_tarama.py` | İngilizcede Türkçe kalan arayüz metni |
| Dil denetimi (koddan) | `tests/test_dil_statik.py` | Sözlükte karşılığı olmayan ya da hiç eşleşmeyen metin |
| Performans bütçesi | `tests/test_performans.py` | 200 bin satır hesap < 30 sn, 30 bin satır Excel < 60 sn, bellek < 1,5 GB |
| Tarayıcı uçtan uca | `python web/e2e_test.py --pyodide` | Gerçek Pyodide + CSP; konsol hatası ve dış ağ isteği olmaması |
| Windows CI | `windows.yml` | Windows'ta testler + exe açılış/kapanış |

**Ekransız Qt'nin bir tuzağı:** Windows CI'da süreç kapanırken ara sıra `0xC0000005` (erişim hatası) veriyor; testler geçmiş olsa da çıkış kodu bozuk. Çözüm: sonuç JUnit raporundan okunur (`tests>0, failures=0, errors=0`). Bu, "çıkış kodu = test sonucu" varsayımının her zaman doğru olmadığını gösterir.

**Örneklem testi (7 Aralık 2026, Windows 11, kaynak koddan, taşınabilir Python 3.12):**

| Adım | Beklenen | Gözlenen | Durum |
|---|---|---|---|
| `calistir.bat` ile açılış | Pencere açılır | Anaconda Python 3.9 bulundu, kurulum anlaşılmaz hatayla bitti | Düzeltildi: bat artık 3.11+ ister ve açıklar |
| Görünüm → English interface | Arayüz İngilizce | "Temizle" sekmesi, rapor paketleri, açılır listeler Türkçe kaldı | Düzeltildi + kalıcı test |
| Excel formülü ekranı | İngilizce fonksiyon adları | Türkçe ad gösteriliyordu | Düzeltildi (`english_names`) |
| Gösterge paneli kutucukları | "Total X", K/M kısaltma | "Toplam X", B/Mn | Düzeltildi |
| Gerçek Excel: kaydedilmemiş Book1 + kayıtlı dosya açıkken F9 | İki adayda sor, seçileni oku, çıktı yaz | "Birden çok uygun rapor" sordu; Book1'den 1.500 satır; bayat veri uyarısı; 4 sayfalı çıktı Excel'de açıldı | ✓ |
| Çıktı ayarı yokken ilk F9 | Ayar → kaynak kontrolü | Devam ediyor ama ~10–20 sn ilerleme göstermeden (açık kitaplar COM ile taranıyor) | ⚠️ ilerleme iletisi önerilir |
| Çıktı raporu açıkken ikinci çalıştırma | Kaynak = WMS raporu | Kendi çıktısının Detay sayfası da aday sayıldı → "birden çok uygun rapor" | Düzeltildi: çıktı klasörü aday değil |

### 7a. Ölçülmüş sayılar

Kaynak: [PERFORMANS.md](PERFORMANS.md) (Linux, tek çekirdek).

| Satır | Hesap | Excel'e yazma | Tepe bellek |
|---:|---:|---:|---:|
| 50.000 | 0,8 sn | 5,4 sn | 19 MB |
| 200.000 | 3,1 sn | 23 sn | 73 MB |
| 500.000 | 7,5 sn | ölçülmedi | 192 MB |

Darboğaz hesap değil, Excel'e yazma: lxml eklenince 50 bin satır 20,5 sn'den 5,2 sn'ye indi. Demo açılışı (Pyodide indirme dahil) ~7 sn. Windows'ta gerçek WMS dosyasıyla süre: **[doğrulanacak]**.

### 7b. Sorun giderme kitabı

| Belirti | Olası neden | Bakılacak yer | Ne yap |
|---|---|---|---|
| `calistir.bat` hata verip kapanıyor | Python 3.10'dan eski ya da PATH'te başka Python (Anaconda) | Komut penceresi çıktısı | `py -3.12 --version`; python.org'dan 3.12 kur, "Add to PATH" |
| "Açık Excel'den al" listesi boş | Excel ayrı kullanıcıyla/yönetici olarak açık; ROT görünmüyor | Görev Yöneticisi'nde EXCEL.EXE kullanıcısı | Excel'i ve ShiftFlow'u aynı yetkiyle aç |
| "Excel meşgul" | Bir hücre düzenleme modunda (F2) | Excel penceresi | Esc, sonra yeniden dene |
| "Son çalıştırmayla aynı veri" | WMS raporu yenilenmedi | WMS | Raporu yeniden çalıştır |
| Sütun eşleme ekranı açıldı | WMS sütun adını değiştirdi | Eşleme önerisi | Onayla; tanıma öğrenilir |
| Çıktı yazılamadı | Çıktı dosyası Excel'de açık | Hata iletisi | Dosyayı kapatıp F9 |
| Demo açılmıyor | Eski tarayıcı (WebAssembly yok) ya da kurum ağı CDN'i engelliyor | Konsol (F12) | Güncel Chrome/Edge; kurum dışı ağ |
| İngilizcede bir metin Türkçe | Sözlükte yok | `QT_QPA_PLATFORM=offscreen python tools/dil_tarama.py` çıktısı | `dil_en.tsv`'ye satır ekle |

### 7c. "Ya şöyle olsaydı"

- **1000 eş zamanlı kullanıcı?** Masaüstü uygulama: her kullanıcı kendi bilgisayarında, ortak sunucu yok, yük sorunu yok. Demo statik + tarayıcıda hesap: Cloudflare dağıtır, sunucuya yük binmez. Darboğaz kullanıcının kendi tarayıcı belleği (Pyodide + pandas; ölçüm [doğrulanacak]).
- **Veri 10 kat (5 milyon satır)?** Hesap doğrusal büyür (~75 sn tahmini), bellek ~2 GB'ı aşar; Excel'in 1.048.576 satır sınırı çıktıyı zaten engeller. Çözüm: çıktıda özet sayfalar, ham veriyi CSV'ye yaz.
- **Çok kullanıcı (ortak kütüphane/arşiv)?** SQLite yerine şirket sunucusunda PostgreSQL; kullanıcı ve yetki gerekir. Şartnamede sonraki aşama.
- **WMS'ten otomatik veri?** `wms_probe.py` ekran teşhisi hazır; pywinauto ile rapor penceresini doldurma sonraki aşama. API/DB erişimi gelirse doğrudan okunur.
- **Cloudflare kapanırsa?** Demo başka statik barındırmaya (GitHub Pages) taşınır; masaüstü sürüm etkilenmez.

## 8. Bilinen sınırlar ve sonraki adımlar

- Gerçek Excel COM'un ana yolu 7 Aralık 2026'da denendi (7. bölüm); ayrı Excel örneği (ROT), gerçek Outlook ve gerçek WMS raporuyla saha denemesi yapılmadı ([TEST_DURUMU.md](TEST_DURUMU.md) kontrol listesi, 29 madde).
- Raporun altındaki ve arasındaki toplam satırları bulunup uyarılır; çıkarmak için "Toplam satırını çıkar" adımı eklenir.
- Eski `.xls` dosyasını yalnız masaüstü okur; tarayıcı demosu .xlsx olarak kaydetmenizi söyler.
- Bir sayfada birden çok tablo varsa yalnız başlığı bulunan tablo okunur.
- openpyxl şablondaki resim, grafik, PivotTable ve makroları koruyamaz (seçilirken uyarılır).
- ⚠️ **Şöyle daha iyi olur:** 100 bin satırı aşan şablonsuz çıktılarda `xlsxwriter` yolu; gerçek kullanımda bu boyut görülürse.
- 🧪 **Burada bir test daha yapalım:** Windows'ta exe paketiyle (3.12.0 sürüm zip'i) İngilizce arayüz + Rapor oluştur, %150 ölçek.

## 9. Mülakat soruları

1. **Bu proje neyi çözüyor?** WMS raporunun her gün elle hazırlanmasını; tarif bir kez kurulur, yeni gün verisiyle tek tuşla çalışır, değişiklik ve bayat veri yakalanır.
2. **Neden Power Query yetmedi?** Kaydedilmemiş açık kitabı başlıktan tanımıyor, vardiya/dönem, arşiv, mail ve Excel formülünü adıma çevirme yok.
3. **En zor teknik problem?** Açık raporu adı değişse de bulmak: başlık satırı puanı, belirsizlikte sormak, ROT taraması.
4. **Veri güvenliği?** Ağ yok, kaynak dosya hiç değişmez, günlükte hücre değeri yok, JSON'da veri değil tarif var; mail onaysız gitmez.
5. **Nasıl test ettin?** 600'den çok otomatik test (sahte Excel/Outlook nesneleriyle COM mantığı), Windows CI, Pyodide uçtan uca, performans bütçesi, dil taraması; Windows'ta elle deneme.
6. **İngilizce sürümü nasıl yaptın?** Görüntü katmanında Qt yöntemlerini sararak; kaynak metin kümesine dayalı tarama testiyle kaçanları yakalayarak.
7. **Formül dilini neden kendin yazdın?** `eval` güvensiz; Excel kullanıcısının diline yakın, vektörel ve konumlu hata veren bir dil gerekti.

**Zor sorular:**

- *"Kodu yapay zekâ yazdıysa sen ne yaptın?"* — Sorunu, saha kurallarını (kaydedilmemiş kitap, vardiya mantığı, mail onayı) ben koydum; alternatifler arasından seçtim; Windows'ta deneyip ekranın kalabalık olduğunu, İngilizcede kalan metinleri buldum. Mimariyi bu belgede ve MIMARI.md'de anlatabiliyorum.
- *"Neden C# değil?"* — Veri dönüştürme kütüphanesi (pandas) ve aynı motorun tarayıcıda çalışabilmesi (Pyodide) için Python. Bedeli: exe paketinin büyüklüğü (Python + pandas + Qt birlikte gelir) ve Windows'a özgü COM kodunun ayrı tutulması.
- *"Bugün baştan yapsan neyi değiştirirdin?"* — Arayüz metinlerini baştan tek bir sözlükten çeker, İngilizceyi sonradan sarmazdım; gerçek WMS örneğiyle daha erken saha testi yapardım.
- *"Monkeypatch kırılgan değil mi?"* — Evet; Qt sürümü değişince sarılan yöntem adı değişebilir. Bu yüzden tarama testi her CI'da çalışıyor ve sarma tek dosyada.

## 10. Kendini test et

1. `engine` neden Qt içe aktarmaz? <details><summary>Cevap</summary>Arayüzsüz çalışma (komut satırı, zamanlanmış görev), test edilebilirlik ve tarayıcı demosu.</details>
2. Boş anahtarlı iki satır birleştirmede neden eşleşmez? <details><summary>Cevap</summary>`normalize_key` boşu boş bırakır; birleştirme işlemi (`operations.py`) ona satıra özel benzersiz değer verir. Pandas aksi hâlde NaN'ları eşleştirip satır çoğaltırdı.</details>
3. Hatalı bir veri kümesi varken Rapor oluştur ne yapar? <details><summary>Cevap</summary>Dosya hiç yazılmaz, geçmişe "error" düşer.</details>
4. Saat 16:30'da varsayılan dönem neden Gündüz? <details><summary>Cevap</summary>Akşam vardiyası başlayalı 120 dakikadan az; vardiya sonu raporu biten vardiya içindir.</details>
5. İngilizce taraması neden harf değil kaynak metin ölçütüyle yapılır? <details><summary>Cevap</summary>Türkçe harf içermeyen Türkçe sözcükler ("Temizle") harf taramasından kaçar.</details>

MIMARI.md §15'te 46 soru daha var.

## 11. Elle yapılacak alıştırma

**Küçük değişiklik:** `expression.FUNCTIONS`'a `ÇİFTMİ` (sayı çiftse DOĞRU) ekle, `EN_NAMES`'e `ISEVEN`, `FUNCTION_HELP`'e bir satır, `tests/`'e bir test. `python -m pytest -q -k ISEVEN` ile doğrula.

**5 dakikalık demo akışı:**
1. https://shiftflow.ysfdurak.com/ → "Örnek akışı kur" (sorun: her gün aynı Excel işi).
2. "A Blok / a blok" uyarısı → Düzelt (farklı yazılış yakalama).
3. Hatalı formül dene → konumlu Türkçe hata (güvenli formül dili).
4. "Yeni günün verisi" → adımlar aynı, sonuç yeni (tarif saklanır, veri değil).
5. Excel'e aktar → 5 sayfa, ALTTOPLAM; F12 Ağ sekmesinde istek yok (veri tarayıcıdan çıkmıyor).

### 11a. Bozarak öğren laboratuvarı (yerel kopyada)

| Boz | Beklenen belirti | Düzelt |
|---|---|---|
| `_h` içinde `sort_keys=True`'yu kaldır | Bazı önbellek testleri ıskalama sayar | Geri koy |
| `operations.py`'de birleştirmedeki boş anahtar korumasını ("benzersiz değer verilir" satırı) kaldır | Birleştirme testi satır çoğalması yakalar | Geri koy |
| `dil_en.tsv`'den "Temizle" satırını sil | `test_ui_dil_tarama` düşer, bulguyu yazar | Satırı geri ekle |
| `reports.AMBIGUITY_MARGIN = 0` yap | "İki aday" testi düşer: tahmin yürütülür | 0.05'e döndür |
| `expression`'a `eval` ile kısayol ekle | Güvenlik testi `__import__` kabul edildiği için düşer | Kaldır |

### 11b. Kendi cümlenle anlat

Sesli ya da yazılı anlat, Claude eksikleri işaretlesin: (1) imza zinciri ve geri al; (2) `_commit`; (3) açık rapor tanıma ve bayat veri; (4) İngilizce katmanı ve tarama testi; (5) tarayıcı demosunda verinin neden dışarı çıkmadığı.

## 12. Kavram sözlüğü

| Terim | Sade anlamı | Depo benzetmesi |
|---|---|---|
| DAG | Döngüsüz bağımlılık grafiği | Hatların birbirini beslediği ama geri dönmediği akış |
| SHA-1 imza | İçerikten üretilen sabit uzunlukta parmak izi | Palet etiketi |
| LRU önbellek | Dolunca en uzun süre kullanılmayanı atan depo | Rampaya en yakın raf |
| COM | Windows programlarının birbirini yönetme arayüzü | Programlar arası telsiz |
| ROT | Windows'un çalışan COM nesneleri listesi | Sahadaki forkliftlerin listesi |
| Monkeypatch | Bir sınıfın yöntemini çalışırken değiştirmek | İstasyona ara bir kontrol masası eklemek |
| Pyodide | Tarayıcıda çalışan Python (WebAssembly) | Sahaya taşınabilir mini depo |
| CSP | Sayfanın hangi kaynaktan kod yükleyebileceğini sınırlayan başlık | Kapıdaki giriş listesi |
| Vektörel hesap | Sütunun tamamında tek seferde işlem | Paletin tamamını tek seferde taşımak |

Ortak terimler: ysfdurak.com Hâkimiyet → Altyapı ve Mimari el kitapları; çeviri için "Çok dilli arayüz" el kitabı.

## 13. Soru bankası

| Soru | Cevap |
|---|---|
| Masaüstü sürüm de İngilizce oldu mu? | Evet: Görünüm → English interface (yeniden başlatınca). Tarayıcıda `?lang=en`. |
| Formüllerde İngilizce Excel adı yazabilir miyim? | Evet; ROUND, IF, VLOOKUP… ve Türkçe adlar birlikte kabul edilir. |
| Veri ve sütun adları neden İngilizceye çevrilmiyor? | Kullanıcı verisi; çevirmek WMS raporundaki sütunla eşleşmeyi bozar. |
| Exe'yi nereden indiririm? | GitHub Releases'ta `ShiftFlow-windows-<sürüm>.zip`. |

## 14. Değişiklik günlüğü

| Tarih | Değişiklik |
|---|---|
| 2026-12-24 | Tarayıcı demosunda kendi dosyasıyla ilk rapor iki işlem (öneri kutusu); dosya penceresi .xls seçtirir (SHI-05). |
| 2026-12-24 | Hazır rapor önerisi masaüstüne de geldi; kural motora taşındı, iki arayüz aynı akışı kurar. |
| 2026-12-24 | Okunamayan dosyanın nedeni söylenir, web sayfası olan .xls okunur; İngilizcede sayı sırası, hata iletileri ve tarih düzeldi (5.6, 5.7). |
| 2026-12-22 | Tarayıcı sürümünde ortak arayüz ve tarih parçaları bağlandı: odaktaki sayı alanı tekerlekle değişmez, dosya tarihi cihazın günüdür. |
| 2026-12-22 | CSV kodlaması, ayracı ve ayrıştırması ortak pakette (`shiftflow/engine/ice_aktarma.py`; kaynağı `ysfdurak.com/sablonlar/ice-aktarma`; kopya elle değişmez). Tek sütunda "1,5" iki sütuna bölünmüyor, `sep=;` satırı veri sayılmıyor. |
| 2026-12-15 | 3.13.0: vardiya günü, TOPLAM satırını çıkarma, göreli tarih, Uyarılar sayfası ayarı. |
| 2026-12-22 | 3.14.1: Excel çıktısında formül enjeksiyonu kapandı, eksik uyarılar kitapta; Windows paketi yayımlandı (3.12.0'dan sonraki ilk) |
| 2026-12-29 | 3.17.0: yuvarlama ve hafta numarası Excel'le aynı, telefon ve kodda baştaki sıfır korunur (akış dosyası okuma sürümünü taşır), bozuk CSV sessizce okunmaz, Eşleştir I/İ harf farkını gözetmez |
| 2026-12-24 | 3.16.0: yeni sürüm haberi (izinle, haftada bir), hazır rapor önerisi masaüstünde de, İngilizce "Rapor oluştur" pencereleri |
| 2026-12-23 | 3.15.0: ABD tarihli ve virgüllü binlikli dosyalar doğru okunur, İngilizce pencere baştan sona İngilizce, gerçek raporların iç toplamları tanınır; Windows paketi yayımlandı |
| 2026-12-15 | 3.14.0: masaüstü ve tarayıcı demosu eşitlendi (demoya 15 adım, çok koşullu filtre, formülde %, iki yolda aynı Excel kitabı); `tests/test_esitleme.py` farkı CI'da yakalar. |
| 2026-12-07 | Doküman oluşturuldu (3.12.0: İngilizce arayüz, dil taraması testi, Windows örneklem testi, Python sürüm kontrolü). |
