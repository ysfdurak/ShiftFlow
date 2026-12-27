"""Eski kayıtlı akış baştaki sıfırları atan okumayla koşar; şerit ve önizlemeli geçiş iki arayüzde aynı (27 Aralık 2026)."""
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.session import READING_NOTE
from dosya_sec import dosya_sec
from test_web_ciddiyet1 import _ac
from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü
from test_zor_veri_27_ara import _eski_akis

ADIM = [("calc", {"name": "Alan", "formula": "SOLDAN([Tel]; 3)"}), ("filter", {"conditions": [{"column": "Alan", "op": "eq", "value": "532"}]})]


@pytest.mark.parametrize("dil,not_,gecir,onay,satir", [
    ("tr", READING_NOTE, "Yeni okumaya geçir", "Akışı geçir", "2 satır yerine 0 satır"),
    ("en", "This flow drops leading zeros when it reads.", "Switch to the new reading", "Switch the flow", "0 rows instead of 2")])
def test_demoda_eski_akis_seridi_onizleme_ve_geri_alma(tarayici, adres, tmp_path, dil, not_, gecir, onay, satir):  # noqa: F811
    akis, veri = _eski_akis(tmp_path, ADIM)
    pg = _ac(tarayici, adres, lang=dil)
    pg.set_input_files("#flowfile", akis)
    pg.wait_for_selector("[data-bind]")
    dosya_sec(pg, lambda: pg.click("[data-bind]"), veri)
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length === 2")
    kutu = pg.locator(".notice", has=pg.locator("[data-x=reading]"))
    assert not_ in kutu.inner_text() and gecir in kutu.inner_text()
    pg.click("[data-x=reading]")
    pg.wait_for_selector("[data-x=reading-ok]")
    metin = pg.locator(".notice", has=pg.locator("[data-x=reading-ok]")).inner_text()
    assert satir in metin and "5328543752" in metin and "0532 854 37 52" in metin and onay in metin
    pg.click("[data-x=reading-ok]")
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length !== 2")
    assert pg.locator("[data-x=reading]").count() == 0
    pg.click("[data-act=undo]")
    pg.wait_for_selector("[data-x=reading]")
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length === 2")


def test_masaustunde_eski_akis_seridi_onizleme_ve_geri_alma(qtbot, monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from shiftflow.ui import main_window as mw
    akis, veri = _eski_akis(tmp_path, ADIM)
    sorulan, yanit = [], [False]
    monkeypatch.setattr(mw, "ask", lambda _p, metin, _b="": sorulan.append(metin) or yanit[0])
    w = mw.MainWindow()
    qtbot.addWidget(w)
    w.show()
    assert w.reading_bar.isHidden()
    w.session.load_workflow(akis)
    w.session.bind_source("M", sio.read_source(veri))
    w.refresh_all()
    dugme = lambda: w.reading_bar._dugmeler[0]   # noqa: E731
    assert not w.reading_bar.isHidden() and w.reading_bar.yazi.text() == READING_NOTE
    dugme().click()                                  # vazgeçilirse hiçbir şey değişmez, şerit kalır
    assert "'M': 2 satır yerine 0 satır" in sorulan[0] and "0532 854 37 52" in sorulan[0]
    assert w.session.workflow.reading == 1 and not w.reading_bar.isHidden()
    yanit[0] = True
    dugme().click()
    assert w.session.workflow.reading == 2 and len(w.session.result("M")) == 0 and w.reading_bar.isHidden()
    w.undo()
    assert len(w.session.result("M")) == 2 and not w.reading_bar.isHidden()
    w.session.dirty = False
