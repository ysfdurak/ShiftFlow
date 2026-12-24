"""Tarayıcı demosu, İngilizce (portföy denetimi SHI-04, 24 Aralık 2026): sayı sırası, hata iletileri, tablo başlığındaki tür."""
import datetime
import re

import openpyxl

from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres  # noqa: F401 - pytest fikstürü


def test_uzun_ve_bozuk_dosya(tarayici, adres, tmp_path):  # noqa: F811
    wb = openpyxl.Workbook()
    wb.active.append(["Day", "Block", "Qty"])
    for i in range(3000):
        wb.active.append([datetime.datetime(2026, 1, 1) + datetime.timedelta(days=i % 300), "A", i % 7])
    wb.save(tmp_path / "long.xlsx")
    (tmp_path / "bad.xlsx").write_bytes(b"PK\x03\x04" + b"\0" * 200)
    pg = tarayici.new_page(viewport={"width": 1350, "height": 900})
    pg.goto(adres + "?dev=1&lang=en")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    pg.set_input_files("#file", str(tmp_path / "long.xlsx"))
    pg.wait_for_function("() => /3,000/.test(document.querySelector('#preview-count').textContent)", timeout=15000)
    assert pg.inner_text("#preview-count") == "first 200 of 3,000 rows"
    assert pg.text_content("#grid caption") == "Preview — start: first 200 of 3,000 rows"
    assert "tarih" not in pg.text_content("#grid thead")
    pg.set_input_files("#file", str(tmp_path / "bad.xlsx"))
    pg.wait_for_selector("text=The file was not loaded.")
    govde = pg.inner_text("body")
    assert "damaged or only partly downloaded: 'bad.xlsx'" in govde and "Excel dosyası" not in govde
    pg.goto(adres + "?dev=1&lang=en")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    pg.click("[data-act=demo]")
    pg.wait_for_selector(".step")
    pg.wait_for_function("() => /shift day/.test(document.body.innerText)")
    govde = pg.inner_text("body")
    assert not re.search(r"\b\d\d\.\d\d\.\d{4}\b", govde), "tarih gün.ay.yıl yazılmış"
    assert re.search(r"shift day \d{1,2} Nov 2026", govde)
    pg.close()
