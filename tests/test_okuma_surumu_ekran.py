"""Eski kayıtlı akış baştaki sıfırları atan okumayla koşar; şerit ve önizlemeli geçiş iki arayüzde aynı (27 Aralık 2026)."""
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.session import READING_NOTE, READING_NOTE_MINUS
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


def _eksi_akisi(tmp_path):
    """Yalnız eksi yazımı olan eski akış: baştaki sıfır yok, süzgeç "0'dan küçük"."""
    import json

    from shiftflow.engine import Session
    veri, akis = tmp_path / "iade.csv", tmp_path / "eski.json"
    veri.write_text("Kod;Tutar\nA;1000\nB;\u2212250\nC;250-\nD;(100)\n", encoding="utf-8-sig")
    s = Session()
    s.add_source("M", sio.read_source(str(veri)))
    s.add_step("M", "filter", {"conditions": [{"column": "Tutar", "op": "lt", "value": "0"}]})
    s.save_workflow(str(akis))
    d = json.loads(akis.read_text(encoding="utf-8"))
    d.pop("reading")
    akis.write_text(json.dumps(d), encoding="utf-8")
    return str(akis), str(veri)


def test_demoda_eksi_yazimi_seridi(tarayici, adres, tmp_path):  # noqa: F811
    akis, veri = _eksi_akisi(tmp_path)
    pg = _ac(tarayici, adres, lang="tr")
    pg.set_input_files("#flowfile", akis)
    pg.wait_for_selector("[data-bind]")
    dosya_sec(pg, lambda: pg.click("[data-bind]"), veri)
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length === 1")
    assert READING_NOTE_MINUS in pg.locator(".notice", has=pg.locator("[data-x=reading]")).inner_text()
    pg.click("[data-x=reading]")
    pg.wait_for_selector("[data-x=reading-ok]")
    metin = pg.locator(".notice", has=pg.locator("[data-x=reading-ok]")).inner_text()
    assert "\u2212250 → -250" in metin and "1 satır yerine 3 satır" in metin
    pg.click("[data-x=reading-ok]")
    pg.wait_for_function("() => document.querySelectorAll('#grid tbody tr').length === 3")
    assert pg.locator("[data-x=reading]").count() == 0


def test_masaustunde_eksi_yazimi_seridi(qtbot, monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from shiftflow.ui import main_window as mw
    akis, veri = _eksi_akisi(tmp_path)
    sorulan = []
    monkeypatch.setattr(mw, "ask", lambda _p, metin, _b="": sorulan.append(metin) or True)
    w = mw.MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.session.load_workflow(akis)
    w.session.bind_source("M", sio.read_source(veri))
    w.refresh_all()
    assert not w.reading_bar.isHidden() and w.reading_bar.yazi.text() == READING_NOTE_MINUS
    w.reading_bar._dugmeler[0].click()
    assert "1 satır yerine 3 satır" in sorulan[0] and len(w.session.result("M")) == 3 and w.reading_bar.isHidden()
    w.session.dirty = False
