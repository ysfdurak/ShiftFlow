// İngilizce arayüz katmanının (web/i18n.js + i18n-en.js) denetimi. Çalıştırma: node tools/dil-kontrol.mjs
// Tarayıcı nesneleri en az hâliyle taklit edilir; çevirinin kurallarını örnek ekran metinleriyle sınar.
import { readFileSync } from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const kok = new URL("../web/", import.meta.url);
function yukle(lang) {
  const window = { alert() {}, confirm() { return true; }, prompt() { return null; } };
  const ctx = {
    window,
    location: { search: lang ? "?lang=" + lang : "", href: "http://x/" },
    localStorage: { getItem: () => null, setItem() {} },
    document: { documentElement: {}, addEventListener() {}, title: "" },
    MutationObserver: class { observe() {} },
    URLSearchParams,
    NodeFilter: {},
  };
  vm.createContext(ctx);
  // Motor iletileri: yayında build_web.py dil_en.tsv'den i18n-motor-en.js üretir; burada aynı kuralla okunur.
  const motor = {};
  for (const satir of readFileSync(new URL("../shiftflow/ui/dil_en.tsv", import.meta.url), "utf8").split("\n")) {
    if (!satir.trim() || satir.startsWith("#") || !satir.includes("\t")) continue;
    const i = satir.indexOf("\t");
    const k = satir.slice(0, i);
    // build_web._motor_iletisi ile aynı süzgeç: yalnız ileti; "Tarih" gibi kısa girdi sütun adını çevirirdi.
    if (!k.startsWith("@") && (k.includes("{") || (k.length >= 30 && k.includes(" ")))) motor[k.replaceAll("\\n", "\n")] = satir.slice(i + 1).replaceAll("\\n", "\n");
  }
  window.SF_EN_MOTOR = motor;
  for (const f of ["i18n-en.js", "i18n.js"]) vm.runInContext(readFileSync(new URL(f, kok), "utf8"), ctx);
  return window;
}

const tr = yukle("");
assert.equal(tr.SF_LANG, "tr");
assert.equal(tr.SF_T("Adımlar"), "Adımlar", "Türkçede metin değişmez");

const en = yukle("en");
const T = en.SF_T;
const ornek = [
  ["Adımlar", "Steps"],
  ["Önizleme — 6. adımdan sonra", "Preview — after step 6"],
  ["189 → 186 satır", "189 → 186 rows"],
  ["Filtre: Toplanan Adet büyüktür 0", "Filter: Toplanan Adet is greater than 0"],
  ["Koşullu: Durum = EĞER(Adet/Saat büyük veya eşittir 90; \"Hedefte\"; \"Hedef altı\")", "Conditional: Durum = IF(Adet/Saat is greater than or equal to 90; \"Hedefte\"; \"Hedef altı\")"],
  ["21 satırın karşılığı arama tablosunda yok (örn. P020, P019).", "21 rows have no match in the lookup table (e.g. P020, P019)."],
  ["Pivot: satır [Bölge], sütun [Vardiya], değer [Toplanan Adet (Toplam)]", "Pivot: rows [Bölge], columns [Vardiya], values [Toplanan Adet (Sum)]"],
  ["'Yeni sütunun adı' alanını doldurun.", "Fill in 'New column name'."],
  ["Örnek akış kuruldu: 'Vardiya verisi' üzerinde 6 adım ve iki özet tablo. Önizlemedeki sarı uyarıya bakın.", "Sample flow set up: 6 steps on 'Vardiya verisi' and two summary tables. See the yellow warning in the preview."],
  ["→ 1 sütun daha: tabloyu yana kaydırın", "→ 1 more column: scroll the table sideways"],
  ["Dil değişince sayfa yeniden yüklenir; yüklediğiniz veri ve akış adımları silinir. Gerekirse önce Excel'e aktarın. Devam edilsin mi?", "Changing the language reloads the page; your uploaded data and flow steps will be deleted. Export to Excel first if needed. Continue?"],
  ["Bu değişiklik 'Personel performansı' veri kümesini bozuyor", "This change breaks dataset 'Personel performansı'"],
  // Çok gözlü tarama (15 Aralık 2026) ile gelen motor iletileri
  ["'Tarih' sütununda 1 hücre tarih olarak okunamadı ve boş bırakıldı: satır 7 ('xxx'). Sütun tarih olarak kaldı.",
   "1 cell in column 'Tarih' could not be read as dates and were left empty: row 7 ('xxx'). The column stays a date column."],
  ["Başlık 4. satırda bulundu; üstteki 3 satır atlandı ('WMS Toplama Raporu', 'Oluşturma: 04.11.2026 06:10').",
   "Header found in row 4; the 3 rows above were skipped ('WMS Toplama Raporu', 'Oluşturma: 04.11.2026 06:10')."],
  ["'Tarih' sütununda saat de var; '03.11.2026' günün tamamıyla (00:00–23:59) karşılaştırıldı.",
   "Column 'Tarih' also has times; '03.11.2026' was compared with the whole day (00:00–23:59)."],
  ["'Adet/Saat' adlı sütun zaten var. Başka bir ad seçin veya 'üzerine yaz'ı işaretleyin.",
   "A column named 'Adet/Saat' already exists. Choose another name or tick 'overwrite'."],
  ["1 veri uyarısı 'Uyarılar' sayfasına yazıldı.",
   "1 data warning was written to the 'Uyarılar' sheet."],
  // Çok gözlü tarama ciddiyet 1: motor iletisi İngilizce (M24, sözlük dil_en.tsv'den), tekil (M48), virgül ipucu (M23)
  ["Formül anlaşılamadı, şu kısımda sorun var: ', 1)'. Bağımsız değişkenleri virgülle değil ';' ile ayırın (virgül ondalık ayırıcıdır). Sütun adlarını köşeli parantez içinde yazın, örn. [Miktar] * 2; fonksiyon bağımsız değişkenlerini ';' ile ayırın.",
   "Could not understand the formula; there is a problem at: ', 1)'. Separate arguments with ';', not a comma (the comma is the decimal separator). Write column names in square brackets, e.g. [Quantity] * 2; separate function arguments with ';'."],
  ["Doğrulama: 'Hata %' 0 – 10 aralığında: 1 satır dışında (satır 175)", "Validation: 'Hata %' 0 – 10 range: 1 row outside (row 175)"],
  ["Doğrulama: 'Hata %' 0 – 10 aralığında: 21 satır dışında (satır 1, 2)", "Validation: 'Hata %' 0 – 10 range: 21 rows outside (row 1, 2)"],
  ["Genel Toplam", "Grand Total"],
  ["'Vardiya verisi' akışına 7. adım olarak 'Yazımı birleştir' eklendi. Geri almak için ↶.", "Added to the 'Vardiya verisi' flow as step 7: 'Merge spellings'. Press ↶ to undo."],
  ["Şu an: 02.11.2026 vardiya günü (07:00 → ertesi gün 07:00), örnek veri", "Now: shift day 2 Nov 2026 (07:00 → next day 07:00), sample data"],
  ["sütununda 'A Blok', 'a blok' ayrı değer sayılıyor. 7. adım (filtre) bu yazılışları aynı değer saymaz; koşul bazı satırları kaçırabilir.",
   "column: 'A Blok', 'a blok' are counted as separate values. Step 7 (filter) does not treat these spellings as the same value; the condition may miss some rows."],
  ["Bu değişiklik 'Personel performansı' veri kümesini bozuyor: özet 'Ad Soyad', 'Ekip' sütunlarını kullanıyor; değişiklikten sonra bu sütunlar yok. Önce 'Personel performansı' veri kümesini değiştirin ya da silin.",
   "This change breaks dataset 'Personel performansı': the summary uses columns 'Ad Soyad', 'Ekip', which no longer exist after the change. Change or delete dataset 'Personel performansı' first."],
  ["Sütun bulunamadı (7. adım): 'toplanan adet'. Bunu mu demek istediniz: 'Toplanan Adet'?", "Column not found (step 7): 'toplanan adet'. Did you mean 'Toplanan Adet'?"],
  ["Dosya boş: 'empty.csv'. İçinde okunacak satır yok.", "The file is empty: 'empty.csv'. There are no rows to read."],
  ["Dosyada birleştirilmiş hücre var ('Bölge', 'Ekip'): 3 hücre boş okundu; bu sütuna göre gruplanırsa toplamlar eksik çıkar. 'Aşağı doldur' adımını ekleyin.",
   "The file has merged cells ('Bölge', 'Ekip'): 3 cells were read as empty; grouping by this column would leave them out of the totals. Add the 'Fill down' step."],
  ["3,000 satırın ilk 200 satırı", "first 200 of 3,000 rows"],
  // Açık şablon (24 Aralık 2026): tırnaksız ad ve iç içe ileti
  ["Vardiya günü 07:00'de başlar: ertesi gün 07:00'den önceki kayıtlar önceki güne sayıldı.",
   "The shift day starts at 07:00: records before 07:00 on the next day were counted in the previous day."],
  ["Bu adlarla sütun zaten var: Ad, Soyad. Farklı ad yazın.", "Columns with these names already exist: Ad, Soyad. Write different names."],
  ["Hiç eşleşme bulunamadı. Anahtar sütunların doğru seçildiğini ve değer biçimlerinin aynı olduğunu kontrol edin (sol örnek: A1; sağ örnek: B1, B2).",
   "No match was found. Check that the key columns are right and the values are written the same way (left sample: A1; right sample: B1, B2)."],
  // Kullanıcı verisi (sütun ve veri kümesi adları) olduğu gibi kalır
  ["Vardiya verisi", "Vardiya verisi"],
  ["Toplanan Adet", "Toplanan Adet"],
];
for (const [girdi, beklenen] of ornek) assert.equal(T(girdi), beklenen, girdi);

// Sözlükteki her şablonun yer tutucu sayısı İngilizcesinde de aynı olmalı; sıra değişiyorsa {n1}, {n2}… her biri bir kez
const say = (s, k) => (s.match(new RegExp("\\{" + k + "\\}", "g")) || []).length;
for (const [k, v] of Object.entries(en.SF_EN)) {
  for (const t of ["n", "m", "q"]) {
    const sirali = (v.match(new RegExp("\\{" + t + "\\d+\\}", "g")) || []).sort();
    if (sirali.length) assert.deepEqual([say(v, t), sirali], [0, Array.from({ length: say(k, t) }, (_, i) => `{${t}${i + 1}}`)], `{${t}} sırası: ` + k);
    else assert.equal(say(v, t), say(k, t), `{${t}} sayısı: ` + k);
  }
}
console.log(`Dil denetimi geçti: ${ornek.length} örnek, ${Object.keys(en.SF_EN).length} sözlük girdisi.`);
