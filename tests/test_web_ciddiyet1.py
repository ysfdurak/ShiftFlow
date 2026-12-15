"""Tarayıcı demosu: çok gözlü tarama (15 Aralık 2026) ciddiyet 1 toplu düzeltmeleri.

Geliştirme sunucusu (Pyodide'siz) + Playwright Chromium; fikstürler `test_web_sayfa_cikis.py` ve
`test_web_klavye.py` ile aynı. Her test düzeltme olmadan düşer; adındaki M numarası bulgudur.
"""
import re

import pytest

from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü


def _ac(tarayici, adres, w=1350, h=900, lang="tr"):  # noqa: F811
    pg = tarayici.new_page(viewport={"width": w, "height": h}, accept_downloads=True)
    pg.goto(adres + f"?dev=1&lang={lang}")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    return pg


def _demo(pg):
    pg.click("[data-act=demo]")
    pg.wait_for_selector(".step")


def _kume(pg, ad):
    pg.click(f"#ds-list .ds-pick:has-text('{ad}')")
    pg.wait_for_selector(f"#steps-title:has-text('{ad}')")


def _hucreler(pg, satir):
    return pg.eval_on_selector_all(f"#grid tbody tr:nth-child({satir}) td", "els => els.map(e => e.textContent)")


# ---------------------------------------------------------------- İngilizce ve sayı biçimi
def test_ingilizce_onizleme_sayi_bicimi_ve_genel_toplam(tarayici, adres):  # noqa: F811
    """M47: İngilizce önizlemede 5,247 ve 122.7; pivotun toplam satırı ve sütunu 'Grand Total'."""
    pg = _ac(tarayici, adres, lang="en")
    _demo(pg)
    son = pg.eval_on_selector("#grid tbody tr:last-child", "e => [...e.cells].map(c => c.textContent)")
    assert son[1] == "Grand Total" and "5,247" in son, son
    assert "Genel Toplam" not in pg.inner_text("#grid")
    assert pg.eval_on_selector("#grid thead th:last-child", "e => e.firstChild.textContent") == "Grand Total"
    # Tablo çevrilmez (translate=no) ama içindeki ekran okuyucu metni (translate=yes) çevrilir (M60)
    assert pg.get_by_role("columnheader", name=re.compile(r"^Bölge\s*\(text\)$")).count() == 1
    _kume(pg, "Vardiya verisi")
    metin = pg.inner_text("#grid")
    assert "122.7" in metin and "122,7" not in metin
    # Türkçede değişmedi
    tr = _ac(tarayici, adres)
    _demo(tr)
    assert "Genel Toplam" in tr.inner_text("#grid") and "5.247" in tr.inner_text("#grid")


# ---------------------------------------------------------------- Erişilebilirlik
def _kontrast(pg, sec):
    # Yeniden çizim sırasında öğe kopabilir: bağlı öğede ölçülene kadar beklenir.
    return pg.wait_for_function("""(sec) => {
        const el = document.querySelector(sec);
        if (!el || !el.isConnected || !getComputedStyle(el).color) return null;
        const rgb = (s) => s.match(/\\d+(\\.\\d+)?/g).slice(0, 3).map(Number);
        const lum = ([r, g, b]) => [r, g, b].map((c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; })
          .reduce((a, c, i) => a + c * [0.2126, 0.7152, 0.0722][i], 0);
        let b = 'rgb(255, 255, 255)';
        for (let e = el; e; e = e.parentElement) {
            const c = getComputedStyle(e).backgroundColor;
            if (c && c !== 'transparent' && !/^rgba\(.*, 0\)$/.test(c)) { b = c; break; }
        }
        const L1 = lum(rgb(getComputedStyle(el).color)), L2 = lum(rgb(b));
        return (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    }""", arg=sec).json_value()


def test_erisilebilirlik_adlar_hedefler_ve_canli_bolge(tarayici, adres):  # noqa: F811
    """M55, M56, M58, M59, M60, M61: sil düğmesi adı, 24px hedef, canlı uyarı bölgesi, adım durumu metni,
    tablo başlığı (scope, caption, ayrı tip adı) ve uyarı metni kontrastı."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    # M55: veri kümesi adıyla
    adlar = pg.eval_on_selector_all("#ds-list [data-del]", "els => els.map(e => e.getAttribute('aria-label'))")
    assert "'Bölge özeti' veri kümesini sil" in adlar, adlar
    # M56: en az 24x24
    boy = pg.eval_on_selector_all("#ds-list [data-del]", "els => els.map(e => [e.offsetWidth, e.offsetHeight])")
    assert all(w >= 24 and h >= 24 for w, h in boy), boy
    # M58: uyarı canlı bölgede, engelleyen hata role=alert
    assert pg.get_attribute("#notice", "aria-live") == "polite"
    # M59: durum simgesinin metin karşılığı
    sr = pg.eval_on_selector_all("#step-list .sr-only", "els => els.map(e => e.textContent)")
    assert sr and all(t.endswith(": ") for t in sr), sr
    assert pg.get_by_role("button", name=re.compile(r"^Uyarı: Pivot:")).count() == 1  # simge değil durum okunur
    # M60: başlık adı ve tipi ayrı; scope ve caption
    assert pg.get_attribute("#grid thead th:nth-child(2)", "scope") == "col"
    assert pg.get_by_role("columnheader", name=re.compile(r"^Bölge\s*\(metin\)$")).count() == 1
    assert pg.eval_on_selector("#grid caption", "e => e.textContent").startswith("Önizleme")
    # M61: seçili adımdaki uyarı metni ≥ 4.5:1
    _kume(pg, "Vardiya verisi")
    pg.click("#step-list .step-pick[data-i='5']")
    pg.wait_for_selector("#step-list li.step.active .step-msg.warn")
    assert _kontrast(pg, "#step-list li.step.active .step-msg.warn") >= 4.5
    # M58: hata role=alert
    pg.click("#step-list .step-pick[data-i='1']")
    pg.click("#step-list li.step.active [data-t=del]")
    pg.wait_for_selector("#notice .notice.err")
    assert pg.get_attribute("#notice .notice.err", "role") == "alert"


# ---------------------------------------------------------------- Telefon düzeni ve açılış
def _ac_telefon(tarayici, adres, w=390, h=844):  # noqa: F811
    pg = tarayici.new_page(viewport={"width": w, "height": h})
    pg.goto(adres + "?dev=1&lang=tr")
    pg.evaluate("() => window.__sfStart()")  # telefonda motor ilk işlemde yüklenir
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    return pg


def test_telefonda_tablo_kaydirma_ipucu_ve_bildirim(tarayici, adres):  # noqa: F811
    """M63: telefonda yana taşan tablo kaç sütunun gizli olduğunu söyler; sona kayınca ipucu kalkar.
    M64: bildirim yön oku göstermez, diyalog açılınca kapanır ve diyaloğun altında kalır."""
    pg = _ac_telefon(tarayici, adres)
    _demo(pg)
    assert "↑" not in pg.inner_text("#toast")
    assert pg.is_visible("#scroll-hint")
    assert "sütun daha" in pg.inner_text("#scroll-hint")
    pg.eval_on_selector(".table-wrap", "e => { e.scrollLeft = e.scrollWidth; e.dispatchEvent(new Event('scroll')); }")
    pg.wait_for_selector("#scroll-hint", state="hidden")
    z = pg.evaluate("() => [getComputedStyle(document.querySelector('#toast')).zIndex, getComputedStyle(document.querySelector('#modal')).zIndex].map(Number)")
    assert z[0] < z[1], z
    pg.click("[data-act=add-menu]")
    pg.click("#add-menu button:has-text('Hesaplanan sütun')")
    pg.wait_for_selector("#modal:not([hidden])")
    assert not pg.is_visible("#toast")


def test_uzun_veri_kumesi_adi_sayfayi_kaydirmaz(tarayici, adres):  # noqa: F811
    """M62: 60 karakterlik boşluksuz ad sayfayı yana kaydırmaz; daha uzunu açık iletiyle reddedilir."""
    for w in (1350, 390):
        pg = _ac_telefon(tarayici, adres, w=w, h=900)
        _demo(pg)
        _kume(pg, "Vardiya verisi")
        for n, hata in ((200, True), (60, False)):
            pg.click("[data-act=add-menu]")
            pg.click("#add-menu button:has-text('Grupla')")
            pg.wait_for_selector("#f_dname")
            assert pg.get_attribute("#f_dname", "maxlength") == "60"
            pg.evaluate(f"() => {{ const i = document.querySelector('#f_dname'); i.value = 'Ç'.repeat({n}); i.dispatchEvent(new Event('input')); }}")
            pg.check("[data-multi=by][value='Bölge']")
            pg.click("#modal-form button[type=submit]")
            if hata:
                pg.wait_for_selector("#modal-error:has-text('en fazla 60 karakter')")
                pg.click("[data-act=modal-cancel]")
            else:
                pg.wait_for_selector("#modal", state="hidden")
                pg.wait_for_selector(f"#steps-title:has-text('{'Ç' * 60}')")
        assert pg.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), w


def test_arka_planda_yukleme_karsilamayi_kapatmaz(tarayici, adres):  # noqa: F811
    """M78: masaüstünde motor arka planda iner; tam ekran yükleyici karşılama metninin yerini almaz."""
    pg = tarayici.new_page(viewport={"width": 1366, "height": 800})
    pg.add_init_script("""
        window.__loaderGoruldu = false;
        document.addEventListener('DOMContentLoaded', () => {
          const l = document.querySelector('#loader');
          new MutationObserver(() => { if (!l.hidden) window.__loaderGoruldu = true; })
            .observe(l, { attributes: true, attributeFilter: ['hidden'] });
        });""")
    pg.goto(adres + "?dev=1&lang=tr")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    assert pg.evaluate("() => window.__loaderGoruldu") is False
    assert pg.is_visible("#welcome h2")


# ---------------------------------------------------------------- Sıralama ve gösterim
def test_onizleme_basligi_adim_sayisi_ve_yeni_adim_gorunur(tarayici, adres):  # noqa: F811
    """M68: pivot veri kümesinde başlık 'başlangıç' değil 'pivot sonucu'. M69: 'Kaynak · 6 adım'.
    M66: eklenen 7. adım kaydırılan adım listesinin görünen kısmına getirilir. M41: Sabah, Akşam, Gece."""
    pg = _ac(tarayici, adres, h=900)
    _demo(pg)
    assert pg.inner_text("#preview-title") == "Önizleme — pivot sonucu"
    basliklar = pg.eval_on_selector_all("#grid thead th", "els => els.map(e => e.firstChild.textContent)")
    assert basliklar[1:] == ["Bölge", "Sabah", "Akşam", "Gece", "Genel Toplam"]
    turler = pg.eval_on_selector_all("#ds-list .ds-kind", "els => els.map(e => e.textContent)")
    assert turler[0] == "Kaynak · 6 adım", turler
    _kume(pg, "Vardiya verisi")
    assert pg.inner_text("#preview-title") == "Önizleme — 6. adımdan sonra"
    pg.click("[data-act=add-menu]")
    pg.click("#add-menu button:has-text('Tekrarları kaldır')")
    pg.wait_for_selector("#modal:not([hidden])")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#step-list .step-pick[data-i='6']")
    olcu = pg.evaluate("""() => { const ol = document.querySelector('#step-list'), li = ol.querySelector('.step.active');
        const a = ol.getBoundingClientRect(), b = li.getBoundingClientRect();
        return [ol.scrollHeight > ol.clientHeight, b.top >= a.top - 1 && b.bottom <= a.bottom + 1, li.querySelector('.step-pick').dataset.i]; }""")
    assert olcu == [True, True, "6"], olcu  # liste taşıyor ve yeni adım görünür


# ---------------------------------------------------------------- Metinler, düğmeler, iletiler
def test_bos_dosya_karsilamada_ileti_verir(tarayici, adres, tmp_path):  # noqa: F811
    """M5: karşılamadan yüklenen boş dosya sessizce geçmez; sayfada 'Dosya boş' görünür."""
    pg = _ac(tarayici, adres)
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    with pg.expect_file_chooser() as fc:
        pg.click("[data-act=pick-file][data-input=file]")
    fc.value.set_files(str(p))
    pg.wait_for_selector("#welcome-error:not([hidden])")
    assert "Dosya yüklenmedi." in pg.inner_text("#welcome-error") and "Dosya boş" in pg.inner_text("#welcome-error")


def test_ornek_gun_dugmeleri_ve_ileti_metinleri(tarayici, adres):  # noqa: F811
    """M52/M53: gün baştan, vardiya günü olarak yazılır. M51: çift tıklama bir gün ilerletir.
    M54: 'Örnek veriyle yeniden başla'. M71: Düzelt bildirimi adımın yerini söyler."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    assert pg.inner_text("#day-info").startswith("Şu an: 02.11.2026 vardiya günü (07:00 → ertesi gün 07:00)")
    assert pg.inner_text("[data-act=sample-add]") == "Örnek veriyle yeniden başla"
    assert pg.is_disabled("[data-act=prevday]")
    pg.dblclick("[data-act=nextday]")
    pg.wait_for_selector("#day-info:has-text('03.11.2026')")
    pg.wait_for_timeout(400)
    assert "03.11.2026" in pg.inner_text("#day-info")
    pg.click("[data-act=prevday]")
    pg.wait_for_selector("#day-info:has-text('02.11.2026')")
    pg.click("#notice [data-x=fix]")
    pg.wait_for_selector("#toast:has-text('7. adım olarak')")
    assert "'Vardiya verisi' akışına 7. adım olarak 'Yazımı birleştir' eklendi" in pg.inner_text("#toast")


def test_filtre_yazim_uyarisi_filtreye_gore_yazilir(tarayici, adres, tmp_path):  # noqa: F811
    """M43: filtre adımındaki yazım uyarısı 'ayrı gruplar olarak hesaplar' demez (filtre gruplamaz)."""
    pg = _ac(tarayici, adres)
    p = tmp_path / "bolge.csv"
    p.write_text("Bölge;Adet\nSoğuk Oda;1\nSoğuk  Oda;2\nA Blok;3\n", encoding="utf-8")
    with pg.expect_file_chooser() as fc:
        pg.click("[data-act=pick-file][data-input=file]")
    fc.value.set_files(str(p))
    pg.wait_for_selector("#ds-list .ds-pick:has-text('bolge')")
    pg.click("[data-act=add-menu]")
    pg.click("#add-menu button:has-text('Filtre')")
    pg.wait_for_selector("#modal:not([hidden])")
    pg.fill("[data-cs=conds][data-ci='0'][data-part=value]", "Soğuk Oda")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#notice .notice.warn")
    metin = pg.inner_text("#notice")
    assert "(filtre)" in metin and "ayrı gruplar" not in metin, metin


# ---------------------------------------------------------------- Formlar
def _form(pg, ad):
    pg.click("[data-act=add-menu]")
    pg.click(f"#add-menu button:has-text('{ad}')")
    pg.wait_for_selector("#modal:not([hidden])")


def test_grupla_birden_cok_hesaplama_ve_ad_cakismasi(tarayici, adres):  # noqa: F811
    """M28: Grupla'da '+ Hesaplama ekle' ile birden çok hesaplama ve sonuç adı. M67: var olan adla (harf/boşluk
    farkıyla da) yeni veri kümesi sessizce 'Bölge özeti 2' olmaz, açık iletiyle reddedilir."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    _kume(pg, "Vardiya verisi")
    _form(pg, "Grupla")
    pg.fill("#f_dname", "bölge özeti ")
    pg.check("[data-multi=by][value='Bölge']")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal-error:has-text(\"'Bölge özeti' adlı bir veri kümesi zaten var\")")
    pg.fill("#f_dname", "Bölge performansı")
    assert pg.input_value("[data-agg='0'][data-part=column]") == "Toplanan Adet"  # ilk sayısal sütun
    pg.fill("[data-agg='0'][data-part=name]", "Toplam Adet")
    pg.click("[data-agg-add]")
    pg.select_option("[data-agg='1'][data-part=column]", "Adet/Saat")
    pg.select_option("[data-agg='1'][data-part=func]", "mean")
    pg.fill("[data-agg='1'][data-part=name]", "Ort. Adet/Saat")
    pg.click("[data-agg-add]")
    pg.click("[data-agg-del='2']")
    assert pg.locator(".agg-row").count() == 2
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#steps-title:has-text('Bölge performansı')")
    basliklar = pg.eval_on_selector_all("#grid thead th", "els => els.map(e => e.firstChild.textContent)")
    assert basliklar[1:] == ["Bölge", "Toplam Adet", "Ort. Adet/Saat"], basliklar
    assert pg.locator("#ds-list .ds-pick:has-text('Bölge özeti 2')").count() == 0


def test_pivot_tarih_gunluk_ve_varsayilan_sayisal_deger(tarayici, adres):  # noqa: F811
    """M20: pivotta Tarih 'Gün' ile gruplanır (183 zaman damgası satırı değil). M45: değer alanı varsayılanı
    ilk sayısal sütun; 'Adet' seçeneği satır saydığını söyler."""
    pg = _ac(tarayici, adres)
    pg.click("[data-act=sample]")
    pg.wait_for_selector("#steps-title:has-text('Vardiya verisi')")
    _form(pg, "Pivot")
    assert pg.input_value("#f_vcol") == "Toplanan Adet"
    assert "Adet (satır sayısı)" in pg.inner_text("#f_func")
    pg.select_option("#f_rows", "Tarih")
    pg.select_option("#f_cols", "Vardiya")
    pg.select_option("#f_date_group", "day")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#steps-title:has-text('pivot')")
    ilk = [c.strip() for c in _hucreler(pg, 1)]
    assert ilk[1] == "02.11.2026" and pg.inner_text("#preview-count") == "3 satır", (ilk, pg.inner_text("#preview-count"))
    assert "tarih: gün" in pg.inner_text("#step-list")


def test_adim_duzenlenir_ve_form_denetimleri(tarayici, adres):  # noqa: F811
    """M32: var olan adım 'Düzenle' (ya da çift tıklama) ile kayıtlı değerleriyle açılır ve değiştirilir.
    M80: baştaki '=' etikette '= =' yazmaz. M75: 'En az' 'En çok'tan büyükse adım reddedilir."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    _kume(pg, "Vardiya verisi")
    pg.dblclick("#step-list .step-pick[data-i='0']")
    pg.wait_for_selector("#modal:not([hidden])")
    assert "1. adımı düzenle" in pg.inner_text("#modal-title")
    assert pg.input_value("[data-cs=conds][data-ci='0'][data-part=value]") == "0"
    assert pg.inner_text("#modal-form button[type=submit]") == "Kaydet"
    pg.fill("[data-cs=conds][data-ci='0'][data-part=value]", "100")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#step-list:has-text('Toplanan Adet büyüktür 100')")
    assert pg.locator("#step-list .step-pick").count() == 7  # adım eklenmedi, değişti
    # Hesaplanan sütun: Excel'den kopyalanan "=" atılır
    _form(pg, "Hesaplanan sütun")
    pg.fill("#f_name", "C19")
    pg.fill("#f_formula", "=YUVARLA([Toplanan Adet];0)")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#step-list:has-text('C19 = YUVARLA')")
    assert "= =" not in pg.inner_text("#step-list")
    # Doğrula: ters aralık
    _form(pg, "Doğrula")
    pg.select_option("#f_check", "range")
    pg.select_option("#f_column", "Süre (dk)")
    pg.fill("#f_min", "10")
    pg.fill("#f_max", "5")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal-error:has-text('aralığı ters')")
    pg.click("[data-act=modal-cancel]")
    # Çok kontrollü doğrulama adımı demoda düzenlenemez: açıklama verilir
    pg.click("#step-list .step-pick:has-text('Doğrula:')")
    pg.wait_for_selector("#step-list .step-pick[aria-current]:has-text('Doğrula:')")
    pg.click("#step-list li.step.active [data-t=edit]")
    pg.wait_for_selector("#notice .notice.err:has-text('düzenlenemiyor')")
