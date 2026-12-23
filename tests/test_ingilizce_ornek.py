"""İngilizce arayüzde "Örneği aç": örnek veri, akış, yer tutucular ve Excel çıktısı baştan sona İngilizce (23 Aralık 2026)."""
import json
import os
import re
import subprocess
import sys

import pytest
from openpyxl import load_workbook
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMessageBox

from shiftflow.engine.autorun import format_file_name
from shiftflow.engine.excel_out import FIELDS_EN, fields_en, fill_placeholders
from shiftflow.engine.library import ReportLibrary
from shiftflow.ui import dil
from shiftflow.ui import help as help_ui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TURKCE = re.compile(r"[çğışöüÇĞİŞÖÜ]|Toplama|Personel|Ekip|Vardiya|Hedef|Gece|Tarih|Blok|\{(?:akis|tarih|donem)\}")


def test_ornek_turkcesiyle_ayni_kaynaktan():
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(ROOT, "ornekler", "ornek_ingilizce.py"), "kontrol"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr


def test_yer_tutucular_iki_dilde():
    from datetime import datetime
    now = datetime(2026, 12, 23, 7, 30)
    tr = "{akis} {tarih} {saat} {gun} {ay} {yil}"
    assert "{flow} {date}" in fields_en(tr)
    assert format_file_name(tr, "Rapor", now) == format_file_name(fields_en(tr), "Rapor", now) == "Rapor 2026-12-23 0730 23 12 2026"
    assert fill_placeholders("{shift} {period} {x}", {"vardiya": "Night", "donem": "P"}) == "Night P {x}"
    assert len(set(FIELDS_EN.values())) == len(FIELDS_EN)


@pytest.fixture
def en(qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Discard)
    from shiftflow.ui.main_window import MainWindow
    dil.set_language("en")
    win = MainWindow(library=ReportLibrary(str(tmp_path / "l.db")))
    qtbot.addWidget(win)
    yield win
    dil.set_language("tr")


def test_ornek_ingilizce_acilir_ve_sonuc_turkcesiyle_ayni(en, tmp_path):
    en.open_sample()
    s = en.session
    assert en.current == "Picking" and list(s.workflow.datasets) == ["Picking", "Staff", "Team Summary", "Performance Breakdown"]
    akis = json.load(open(help_ui.sample_workflow(), encoding="utf-8"))
    metin = json.dumps(akis, ensure_ascii=False).replace('"Gece"', "")  # Gece: program ayarındaki vardiyanın adı
    assert not TURKCE.search(metin), TURKCE.search(metin)
    for ad in s.workflow.datasets:
        df = s.result(ad)
        kalan = [str(v) for v in [*df.columns, *(x for c in df.columns for x in df[c].dropna().unique())] if TURKCE.search(str(v))]
        assert not kalan, (ad, kalan[:5])
    en_sayi = {ad: s.result(ad).select_dtypes("number").sum().round(4).sort_values().tolist() for ad in s.workflow.datasets}
    dil.set_language("tr")
    en.open_sample()
    tr_sayi = [en.session.result(ad).select_dtypes("number").sum().round(4).sort_values().tolist() for ad in en.session.workflow.datasets]
    assert list(en_sayi.values()) == tr_sayi and sum(map(sum, tr_sayi)) > 1000


def test_ornegin_excel_ciktisinda_turkce_kalmaz(en, tmp_path):
    from shiftflow.engine.excel_en import LABELS_EN  # noqa: F401  (İngilizce etiketler dışa aktarmada lang="en" ile gelir)
    en.open_sample()
    yol = str(tmp_path / "out.xlsx")
    en.session.export(yol, lang="en", translate=dil.T)
    kalan = [(ws.title, c.coordinate, c.value) for ws in load_workbook(yol).worksheets
             for row in ws.iter_rows() for c in row if isinstance(c.value, str) and TURKCE.search(c.value)]
    assert not kalan, kalan[:8]
