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
    return pg.eval_on_selector(sec, """el => {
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
    }""")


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
