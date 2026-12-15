"""Tarayıcı demosu: klavye erişimi, adım menüsü, diyaloglar ve akış yükleme (çok gözlü tarama, 15 Aralık 2026).

Geliştirme sunucusu (Pyodide'siz) + Playwright Chromium. Sunucu ve sayfa `test_web_sayfa_cikis.py`
ile aynı fikstürlerden gelir. Her test düzeltme olmadan düşer; adındaki M numarası bulgudur.
"""
import json

import pytest

from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü


@pytest.fixture()
def tarayici():
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(args=["--no-sandbox"])
        except Exception as exc:  # noqa: BLE001 - tarayıcı kurulu değilse atla
            pytest.skip(f"Chromium açılamadı: {exc}")
        yield b
        b.close()


def _ac(tarayici, adres, w=1350, h=900):  # noqa: F811
    pg = tarayici.new_page(viewport={"width": w, "height": h}, accept_downloads=True)
    pg.goto(adres + "?dev=1&lang=tr")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    return pg


def _odak(pg):
    return pg.evaluate("""() => { const a = document.activeElement;
        return a.tagName + ':' + (a.className || '') + ':' + (a.textContent || '').trim().slice(0, 40); }""")


def _demo(pg):
    pg.click("[data-act=demo]")
    pg.wait_for_selector(".step")


def _kume(pg, ad):
    pg.click(f"#ds-list .ds-pick:has-text('{ad}')")
    pg.wait_for_selector(f"#steps-title:has-text('{ad}')")


# ---------------------------------------------------------------- M14 (ekran)
def test_sorma_denince_adim_temiz_gorunmez(tarayici, adres):  # noqa: F811
    """M14: 'Bu adım için sorma' sonrası pivot adımı ✓ değil; 'uyarı yok sayıldı' görünür."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    pg.click("[data-x=ignore]")
    pg.wait_for_selector(".step-msg.ignored")
    assert pg.locator("#step-list .st-ok").count() == 0
    assert pg.locator("#step-list .st-ignored").count() == 1
    assert "yok sayıldı" in pg.inner_text(".step-msg.ignored")
