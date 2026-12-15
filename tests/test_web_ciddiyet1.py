"""Tarayıcı demosu: çok gözlü tarama (15 Aralık 2026) ciddiyet 1 toplu düzeltmeleri.

Geliştirme sunucusu (Pyodide'siz) + Playwright Chromium; fikstürler `test_web_sayfa_cikis.py` ve
`test_web_klavye.py` ile aynı. Her test düzeltme olmadan düşer; adındaki M numarası bulgudur.
"""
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
    _kume(pg, "Vardiya verisi")
    metin = pg.inner_text("#grid")
    assert "122.7" in metin and "122,7" not in metin
    # Türkçede değişmedi
    tr = _ac(tarayici, adres)
    _demo(tr)
    assert "Genel Toplam" in tr.inner_text("#grid") and "5.247" in tr.inner_text("#grid")
