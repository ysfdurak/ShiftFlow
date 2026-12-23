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
    # Windows denemesi (22 Aralık 2026): çift iki nokta ve çevrilmeyen "(adım 4)"; veri kümesinin adı olduğu gibi kalır
    assert dil.T("Çalışılan veri kümesi: <b>Toplama (adım 4)</b>") == "Working dataset: <b>Toplama (step 4)</b>"
    assert dil.T("Çalışılan veri kümesi: <b>Toplama</b>") == "Working dataset: <b>Toplama</b>"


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


def test_english_function_names_work_and_show():
    import pandas as pd
    from shiftflow.engine import expression as e
    df = pd.DataFrame({"A": [1.26, -2.5], "B": ["x", None]})
    tr = e.evaluate("EĞER([A] > 0; YUVARLA([A]; 1); EĞERHATA(1/0; 9))", df)
    en = e.evaluate("IF([A] > 0; ROUND([A]; 1); IFERROR(1/0; 9))", df)
    tr, en = (r[0] if isinstance(r, tuple) else r for r in (tr, en))
    assert pd.Series(tr).tolist() == pd.Series(en).tolist()
    assert e.english_names('EĞER(koşul; doğruysa; yanlışsa)') == "IF(condition; if_true; if_false)"
    assert e.english_names('EĞERSAY("BU"; "Personel No"; [Personel No])') == 'COUNTIF("THIS"; "Personel No"; [Personel No])'
    assert e.english_names("[EĞER] & \"EĞER\"") == "[EĞER] & \"EĞER\""  # sütun adı ve metin değişmez
    assert e.signature_text("YUVARLA", 1, "en") == "ROUND(number; <b>digits</b>)"
    assert e.signature_text("ROUND", 0) == "YUVARLA(<b>sayı</b>; basamak)"
    for name, en in e.EN_NAMES.items():  # her Türkçe fonksiyonun İngilizce adı aynı fonksiyonu çağırır
        assert e.FUNCTIONS[en] is e.FUNCTIONS[name]


def test_numbers_and_dates_follow_the_window_language():
    """22 Aralık 2026: İngilizce pencerede önizleme "1.250,5" ve "02.03.2026" yazıyor, kopyalanan sayı Excel'de metin oluyordu."""
    import pandas as pd
    from shiftflow.ui.common import fmt_n
    from shiftflow.ui.table_model import copy_value, format_value
    d = pd.Timestamp("2026-03-02 07:30")
    try:
        dil.set_language("en")
        assert [format_value(1250.5), format_value(1250), format_value(d), format_value(True), fmt_n(12500), copy_value(1250.5)] == \
            ["1,250.5", "1,250", "2 Mar 2026 07:30", "Yes", "12,500", "1250.5"]
    finally:
        dil.set_language("tr")
    assert [format_value(1250.5), format_value(1250), format_value(d), format_value(True), fmt_n(12500), copy_value(1250.5)] == \
        ["1.250,5", "1.250", "02.03.2026 07:30", "Evet", "12.500", "1250,5"]


def test_screen_dates_in_english_use_month_names():
    """Gösterge paneli ekseni, tarayıcı önizlemesi ve rapor bilgisi (hata defteri: İngilizce sürümde tarih gg/aa)."""
    from datetime import datetime
    from shiftflow.engine import io as sio
    d = datetime(2026, 3, 2, 7, 30)
    try:
        dil.set_language("en")
        assert [sio.screen_date(d), sio.screen_date(d, year=False, time=False)] == ["2 Mar 2026 07:30", "2 Mar"]
    finally:
        dil.set_language("tr")
    assert [sio.screen_date(d), sio.screen_date(d, year=False, time=False)] == ["02.03.2026 07:30", "02.03"]


def test_windows_trial_leftovers_are_english(en):
    """Gerçek veriyle Windows denemesinde (23 Aralık 2026) İngilizce arayüzde Türkçe kalanlar."""
    from datetime import date, datetime

    import pandas as pd

    from shiftflow.engine import io, operations
    from shiftflow.engine.periods import Period
    from shiftflow.engine.session import data_period

    for tr, eng in {"Veriyi al": "Import", "İptal": "Cancel", "hepsi": "all", "Sayfalar:": "Sheets:", "Yeni iş akışı": "New workflow",
                    "Gündüz (08:00–16:00)": "Day (08:00–16:00)", "Toplam": "Sum"}.items():
        assert dil.T(tr) == eng
    io.set_header_language("en")
    try:
        assert operations._fmt_n(84711) == "84,711"
        df = pd.DataFrame({"t": [datetime(2011, 11, 1), datetime(2011, 11, 30)]})
        assert data_period(df)[2] == "1 Nov 2011 – 30 Nov 2011"
        assert "23 Dec 2026" in Period(date(2026, 12, 23), "Day", datetime(2026, 12, 23, 8), datetime(2026, 12, 23, 16)).label
    finally:
        io.set_header_language("tr")
    assert operations._fmt_n(84711) == "84.711"


def test_automatic_summary_column_name_is_english(en):
    from shiftflow.ui.dialogs import _english_value_name

    assert _english_value_name({"column": "Quantity", "func": "sum"}) == "Quantity (Sum)"


def test_grand_total_label_is_translated_on_screen_only(en):
    """Pivotun toplam adı ekranda İngilizce; veri aynı kalır (gerçek Windows denemesi, 23 Aralık 2026, ikinci tur)."""
    import pandas as pd
    from PySide6.QtCore import Qt

    from shiftflow.ui.table_model import DataFrameModel

    m = DataFrameModel()
    m.set_frame(pd.DataFrame({"Country": ["Genel Toplam", "UK", "Genel Toplam"], "Akşam | Genel Toplam": [1, 2, 3]}))
    assert [m.data(m.index(r, 0)) for r in range(3)] == ["Genel Toplam", "UK", "Grand Total"]  # ilk satır kullanıcı verisi
    assert m.headerData(1, Qt.Horizontal) == "Akşam | Grand Total"
    assert m.frame().iloc[-1, 0] == "Genel Toplam"


def test_file_name_mail_and_counts_follow_the_language(en):
    from datetime import date, datetime

    import pandas as pd

    from shiftflow.engine import io, mailer
    from shiftflow.engine.autorun import DEFAULT_FILE_NAME, format_file_name
    from shiftflow.engine.periods import Period

    p = Period(date(2026, 12, 23), "Akşam", datetime(2026, 12, 23, 16), datetime(2026, 12, 24))
    own = Period(p.date, "Vardiya A", p.start, p.end)
    now = datetime(2026, 12, 23, 18, 1)
    ctx = {"akis": "Sales", "tarih": io.screen_date(p.date, time=False), "vardiya": p.shift_text, "vardiya_adi": p.shift_label, "donem": p.label}
    settings = {"to": "a@b.com", "per_shift": {"Akşam": {"to": "gece@b.com"}}, "intro": mailer.DEFAULT_INTRO}
    df = pd.DataFrame({"Country": ["UK", "Genel Toplam"], "Quantity": [84711, 1250.5]})
    assert format_file_name(DEFAULT_FILE_NAME, "New workflow", now, p) == "New workflow 2026-12-23 Evening"
    assert format_file_name(DEFAULT_FILE_NAME, "New workflow", now, own).endswith("Vardiya A")
    assert p.key == "2026-12-23|Akşam"  # arşiv anahtarı dile göre değişmez
    d = mailer.build_draft(settings, ctx, None, df)
    assert "gece@b.com" in d.to and d.subject == "Sales – Evening 23 Dec 2026"
    assert "84,711.00" in d.html and "1,250.50" in d.html and "Grand Total" in d.html
    assert not any(w in d.html for w in ("Merhaba", "Bu mail", "Akşam", "Genel Toplam"))
    dil.set_language("tr")
    assert format_file_name(DEFAULT_FILE_NAME, "Yeni iş akışı", now, p) == "Yeni iş akışı 2026-12-23 Akşam"
    assert "1.250,50" in mailer.table_html(df) and "Merhaba" in mailer.build_draft({**settings, "intro": mailer.DEFAULT_INTRO_EN}, ctx).html


def test_no_fixed_turkish_thousands_separator_in_messages():
    """Motorda ve arayüzde binlik ayracı elle noktaya çevrilmez; `io.count` dili bilir."""
    import re
    from pathlib import Path

    kok = Path(__file__).resolve().parents[1] / "shiftflow"
    kalan = [f"{p.name}:{i}" for p in kok.rglob("*.py") for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
             if re.search(r':,\}.*\.replace\(",", "\."\)', line)]
    assert not kalan, kalan
