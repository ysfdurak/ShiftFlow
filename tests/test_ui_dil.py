"""Masaüstü arayüzünün İngilizce sözlüğü (shiftflow/ui/dil.py).

install() Qt sınıflarını yamadığı için aynı süreçteki diğer testleri etkilemesin diye
pencere denetimleri ayrı bir Python sürecinde çalışır."""
import os
import subprocess
import sys
import textwrap

import pytest

from shiftflow.ui import dil


@pytest.fixture
def en():
    dil.set_language("en")
    yield
    dil.set_language("tr")


def test_turkish_is_untouched():
    dil.set_language("tr")
    assert dil.T("Rapor oluştur") == "Rapor oluştur"


def test_dictionary_loads_and_has_no_empty_values():
    d = dil.load()
    assert len(d) > 900
    assert all(v.strip() for v in d.values())


def test_exact_template_and_splits(en):
    assert dil.T("Rapor oluştur") == "Create report"
    assert dil.T("✓ Yüklendi (1.250 satır)") == "✓ Loaded (1.250 rows)"
    assert dil.T("'Toplanan' için yeni ad:") == "New name for 'Toplanan':"
    assert dil.T("Klasör: C:/x") == "Folder: C:/x"
    assert dil.T("  Rapor oluştur  ") == "  Create report  "


def test_html_keeps_tags(en):
    assert dil.T("<b>Veri kümeleri</b>") == "<b>Datasets</b>"


def test_unknown_text_and_non_text_pass_through(en):
    assert dil.T("Toplama_Ekip_A") == "Toplama_Ekip_A"
    assert dil.T(None) is None
    assert dil.T("") == ""


def test_settings_and_env(monkeypatch):
    class S:
        def __init__(self, v):
            self.v = v

        def value(self, key, default=None):
            return self.v

    monkeypatch.delenv("SHIFTFLOW_LANG", raising=False)
    assert dil.chosen_language(S("en")) == "en"
    assert dil.chosen_language(S("xx")) == "tr"
    monkeypatch.setenv("SHIFTFLOW_LANG", "en")
    assert dil.chosen_language(S("tr")) == "en"


def _run(code: str) -> str:
    pytest.importorskip("PySide6")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")  # Windows konsolu cp1252
    out = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, encoding="utf-8",
                         env=env, timeout=120)
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_widgets_translated_but_data_kept():
    out = _run("""
        from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QTableWidget, QTableWidgetItem
        from shiftflow.ui import dil
        dil.set_language("en"); dil.install(); dil.install()  # ikinci çağrı etkisiz olmalı
        app = QApplication([])
        lbl = QLabel("Veri kümeleri"); btn = QPushButton("Rapor oluştur"); btn.setToolTip("Çalıştır")
        cb = QComboBox(); cb.addItem("Rapor oluştur")
        t = QTableWidget(1, 1); t.setHorizontalHeaderLabels(["Sütun"]); t.setItem(0, 0, QTableWidgetItem("Rapor oluştur"))
        print(lbl.text(), "|", btn.text(), "|", btn.toolTip(), "|", cb.itemText(0), "|", t.item(0, 0).text())
    """)
    assert out.strip() == "Datasets | Create report | Run | Rapor oluştur | Rapor oluştur"


def test_main_window_opens_in_english():
    out = _run("""
        from PySide6.QtWidgets import QApplication, QAbstractButton, QLabel
        from shiftflow.ui import dil
        dil.set_language("en"); dil.install()
        app = QApplication([])
        from shiftflow.ui.main_window import MainWindow
        w = MainWindow()
        menus = [a.text() for a in w.menuBar().actions()]
        print("|".join(menus))
    """)
    assert "&File" in out and "&Help" in out and "Yardım" not in out
