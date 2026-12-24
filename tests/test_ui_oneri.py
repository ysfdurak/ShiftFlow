"""Masaüstü: kendi dosyasıyla ilk rapor önerisi, demodakiyle aynı (24 Aralık 2026).

SHI-05 yalnız demoya eklenmişti; "masaüstü ve demo her zaman eşit" kararı bozulmuştu. Toplamlar dosyadan ayrıca hesaplanır."""
import json

import openpyxl
import pandas as pd
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QDialog, QFileDialog  # noqa: E402

from shiftflow.engine import Session, suggestion  # noqa: E402
from shiftflow.ui import dil  # noqa: E402
from shiftflow.ui import main_window as mw  # noqa: E402
from test_ui import no_modal  # noqa: E402,F401 - pytest fikstürü
from test_web_oneri import _satis, web  # noqa: E402,F401 - pytest fikstürü


@pytest.fixture
def pencere(qtbot, monkeypatch):
    def onayla(self):
        self.load()
        assert self.df is not None, self.status.text()
        return QDialog.Accepted
    monkeypatch.setattr(mw.ImportDialog, "exec", onayla)
    w = mw.MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def _yaz(monkeypatch, yol):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(yol), "")))


def test_dosya_gelince_onerir_ve_excele_yazar(pencere, monkeypatch, tmp_path):
    tekil, _ = _satis(tmp_path / "satis.xlsx")
    _yaz(monkeypatch, tmp_path / "rapor.xlsx")
    pencere.open_file(str(tmp_path / "satis.xlsx"))
    ad = pencere.current
    assert pencere.suggest_box.isVisible()
    assert "'Tutar' toplamı, her 'Depo' için ayrı" in pencere.suggest_text.text() and "7 tekrarlı satır" in pencere.suggest_text.text()
    pencere.suggest_xlsx.click()
    assert not pencere.suggest_box.isVisible() and pencere.current == "Depo özeti"
    wb = openpyxl.load_workbook(tmp_path / "rapor.xlsx")
    ws = next(w for w in wb if any(c.value == "Toplam Tutar" for r in w.iter_rows(max_row=5) for c in r))
    assert {r[0]: r[1] for r in ws.iter_rows(values_only=True) if r[0] in tekil} == tekil
    pencere.session.undo()   # tek geri al hepsini alır
    assert list(pencere.session.workflow.datasets) == [ad] and not pencere.session.workflow.dataset(ad).steps


def test_kendim_kurarim_ve_adim_eklenince_kutu_kapanir(pencere, tmp_path):
    _satis(tmp_path / "a.xlsx")
    pencere.open_file(str(tmp_path / "a.xlsx"))
    pencere.suggest_no.click()
    pencere.refresh_all(pencere.current)
    assert not pencere.suggest_box.isVisible() and len(pencere.session.workflow.datasets) == 1
    pencere.open_file(str(tmp_path / "a.xlsx"))
    assert pencere.suggest_box.isVisible()
    pencere.quick_step("dedupe", {"columns": [], "keep": "first"})
    assert not pencere.suggest_box.isVisible(), "kişi kendi adımını ekledi"


def test_yazim_farki_varsa_excel_sorulmadan_yazilmaz(pencere, monkeypatch, tmp_path):
    (tmp_path / "y.csv").write_text("Şehir;Tutar\n" + "\n".join(f"{['İzmir', 'izmir ', 'Ankara'][i % 3]};{i}" for i in range(30)), encoding="utf-8")
    _yaz(monkeypatch, tmp_path / "olmasin.xlsx")
    pencere.open_file(str(tmp_path / "y.csv"))
    pencere.suggest_xlsx.click()
    assert not (tmp_path / "olmasin.xlsx").exists() and "sarı uyarıya" in pencere.statusBar().currentMessage()


def test_sutun_adindaki_html_metin_kalir(pencere, tmp_path):
    from PySide6.QtCore import Qt
    (tmp_path / "h.csv").write_text("Depo;<img src=x> Tutar\n" + "\n".join(f"{'ABC'[i % 3]};{i * 3 % 7}" for i in range(30)), encoding="utf-8")
    pencere.open_file(str(tmp_path / "h.csv"))
    assert "<img src=x>" in pencere.suggest_text.text() and pencere.suggest_text.textFormat() == Qt.PlainText


def test_ingilizcede_turkce_kalmaz():
    dil.set_language("en")
    try:
        assert dil.T("Hazır rapor önerisi: 'Tutar' toplamı, her 'Depo' için ayrı.\n7 tekrarlı satır atılır.") \
            == "Suggested report: total of 'Tutar' for each 'Depo'.\nDuplicate rows dropped: 7."
        assert dil.T("Hazır rapor önerisi: satır sayısı, her 'Depo' için ayrı.") == "Suggested report: row count for each 'Depo'."
    finally:
        dil.set_language("tr")


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_iki_arayuz_ayni_akisi_kurar(web, tmp_path, lang):  # noqa: F811
    """Demo köprüsü ve masaüstünün çağırdığı motor aynı dosyada aynı adımları ve aynı sayıları verir."""
    _satis(tmp_path / "s.xlsx", toplam=True)
    ad = web("load_file", path=str(tmp_path / "s.xlsx"))["focus"]
    demo = web("suggest", dataset=ad)["suggestion"]
    odak = web("apply_suggestion", dataset=ad, lang=lang)["focus"]
    import sfweb
    demo_akis, demo_df = sfweb._session.workflow, sfweb._session.result(odak)
    s = Session()
    df = sfweb._session.data[demo_akis.dataset(ad).origin.source]
    n = s.add_source(ad, df, kind="file", path="s.xlsx")
    assert suggestion.find(s, n) == demo
    baslik, _ = suggestion.apply(s, n, lang)
    adimlar = lambda wf, d: json.dumps([[x.op, x.params] for x in wf.dataset(d).steps], sort_keys=True)  # noqa: E731
    assert baslik == odak and adimlar(s.workflow, n) == adimlar(demo_akis, ad)
    pd.testing.assert_frame_equal(s.result(baslik).reset_index(drop=True), demo_df.reset_index(drop=True))
