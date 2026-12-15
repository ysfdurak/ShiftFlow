"""15 Aralık 2026 kararlarının tarayıcı demosundaki karşılığı (Playwright)."""
import os

import openpyxl

from test_web_ciddiyet1 import _ac, _demo
from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü


def _goruntu(pg, ad):
    if os.environ.get("SF_GORUNTU"):
        pg.screenshot(path=os.path.join(os.environ["SF_GORUNTU"], ad + ".png"))


def test_toplam_satiri_uyarisi_tek_tikla(tarayici, adres, tmp_path):  # noqa: F811
    p = tmp_path / "wms.xlsx"
    wb = openpyxl.Workbook()
    for r in [("Tarih", "Sipariş No", "Adet"), ("02.11.2026", 5001, 10), ("03.11.2026", 5002, 20), ("TOPLAM", None, 30)]:
        wb.active.append(r)
    wb.save(p)
    pg = _ac(tarayici, adres)
    pg.set_input_files("#file", str(p))
    dugme = pg.get_by_role("button", name="Toplam satırını çıkar")
    dugme.wait_for()
    _goruntu(pg, "toplam")
    dugme.click()
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length === 2")
    assert pg.locator(".step", has_text="Toplam satırını çıkar").count() == 1
    assert pg.locator("[data-x=drop-totals]").count() == 0


def test_vardiya_gunu_secenegi_yalniz_tarih_sutununda(tarayici, adres):  # noqa: F811
    pg = _ac(tarayici, adres)
    pg.click("[data-act=sample]")
    pg.wait_for_selector("#grid tbody tr")
    pg.click("[data-act=add-menu]")
    pg.get_by_role("menuitem", name="Filtre", exact=True).or_(pg.locator("#add-menu button", has_text="Filtre")).first.click()
    pg.wait_for_selector("[data-cs][data-ci='0'][data-part=column]")
    pg.select_option("[data-cs][data-ci='0'][data-part=column]", "Bölge")
    pg.wait_for_function("() => !document.querySelector('[data-cs-day]')")
    pg.select_option("[data-cs][data-ci='0'][data-part=column]", "Tarih")
    pg.wait_for_selector("[data-cs-day]")
    pg.fill("[data-cs][data-ci='0'][data-part=value]", "02.11.2026")
    pg.check("[data-cs-day]")
    assert pg.input_value("[data-cs-time]") == "07:00"
    assert pg.input_value("[data-cs][data-ci='0'][data-part=value]") == "02.11.2026"
    _goruntu(pg, "vardiya-gunu")
    pg.click("#modal-form button[type=submit]")
    # Örnek veri tek vardiya günüdür: gece vardiyası dahil hiçbir satır düşmez
    adim = pg.locator(".step", has_text="vardiya günü 07:00")
    adim.wait_for()
    assert "189 satır" in adim.inner_text()


def test_akis_tarayicida_saklanir_veri_saklanmaz(tarayici, adres):  # noqa: F811
    pg = _ac(tarayici, adres)
    assert not pg.is_visible("#resume")
    _demo(pg)
    pg.wait_for_function("() => !!localStorage.getItem('shiftflow.akis')")
    kayit = pg.evaluate("() => localStorage.getItem('shiftflow.akis')")
    assert "Adet/Saat" in kayit and "SP-50001" not in kayit and "Ayşe" not in kayit
    pg.on("dialog", lambda d: d.accept())
    pg.reload()
    pg.wait_for_function("() => window.__sfReady === true")
    pg.wait_for_selector("#resume:visible")
    _goruntu(pg, "devam")
    pg.get_by_role("button", name="Kaldığım yerden devam et").click()
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length > 3"
                         " && !document.querySelector('[data-x=bind-sample]')")
    pg.reload()
    pg.wait_for_selector("#resume:visible")
    pg.locator("#resume [data-x=del]").click()
    assert not pg.is_visible("#resume")
    assert pg.evaluate("() => localStorage.getItem('shiftflow.akis')") is None
