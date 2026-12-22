"""Excel çıktısı: toplam satırı ve koşullu renk; 'Excel'de aç'."""

import os

import pandas as pd
import pytest
from openpyxl import load_workbook

from shiftflow.engine.session import Session

DF = pd.DataFrame({"Ad": ["a", "b", "c"], "Oran": [0.8, 1.1, 0.95], "Adet": [10, 20, 30]})


def test_totals_and_rules(tmp_path):
    s = Session()
    s.add_source("T", DF)
    s.set_parameters({"Hedef": 0.9})
    p = tmp_path / "o.xlsx"
    s.export(str(p), [("T", "S", {"totals": True, "rules": [
        {"column": "Oran", "op": "<", "value": "{Hedef}", "color": "red"},
        {"column": "Ad", "op": "=", "value": "b", "color": "green", "whole_row": True},
        {"column": "Yok", "op": ">", "value": "1"}]})])
    ws = load_workbook(p)["S"]
    # "Oran" toplanmaz (oranların toplamı anlamsız), "Adet" toplanır
    assert [c.value for c in ws[5]] == ["Toplam", None, "=SUBTOTAL(109,C2:C4)"]
    assert ws.auto_filter.ref == "A1:C4"  # toplam satırı filtreye girmez
    rules = {str(r.sqref): [(x.type, x.operator, x.formula) for x in r.rules] for r in ws.conditional_formatting}
    assert rules["B2:B4"] == [("cellIs", "lessThan", ["0.9"])]
    assert rules["A2:C4"] == [("expression", None, ['$A2="b"'])]


def test_export_dialog_keeps_format(qtbot):
    pytest.importorskip("PySide6")
    from shiftflow.ui.source_dialogs import ExportDialog
    s = Session()
    s.add_source("T", DF)
    s.set_outputs([{"dataset": "T", "sheet": "S", "totals": True,
                    "rules": [{"column": "Oran", "op": "<", "value": "0,9", "color": "yellow"}]}])
    d = ExportDialog(s)
    qtbot.addWidget(d)
    (name, sheet, opts), = d.items()
    assert opts["totals"] and opts["rules"][0]["color"] == "yellow"
    assert "toplam" in d.table.cellWidget(0, 5).text()


def test_output_format_dialog_spec(qtbot):
    pytest.importorskip("PySide6")
    from shiftflow.ui.stage_dialogs import OutputFormatDialog
    d = OutputFormatDialog(DF, {"rules": [{"column": "Adet", "op": ">=", "value": "20", "color": "green"}]})
    qtbot.addWidget(d)
    d._add({"column": "Ad", "value": ""})  # boş değerli kural yok sayılır
    assert d.spec() == {"rules": [{"column": "Adet", "op": ">=", "value": "20", "color": "green",
                                   "whole_row": False}]}


def test_open_in_excel_writes_temp(qtbot, tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    import tempfile
    from PySide6.QtWidgets import QMessageBox
    from shiftflow.engine.library import ReportLibrary
    from shiftflow.ui import main_window as mw
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Discard)
    msgs = []
    monkeypatch.setattr(mw, "info", lambda parent, text, *a: msgs.append(text))
    opened = []
    monkeypatch.setattr(mw.os, "startfile", lambda p: opened.append(p), raising=False)
    w = mw.MainWindow(library=ReportLibrary(str(tmp_path / "l.db")))
    qtbot.addWidget(w)
    w.session.add_source("Toplama/Gece", DF)
    w.refresh_all("Toplama/Gece")
    w.open_in_excel()
    files = os.listdir(tmp_path / "ShiftFlow")
    assert len(files) == 1 and files[0].startswith("Toplama_Gece") and opened


def test_totals_skip_percent_and_id_columns_and_chart_axes_visible(tmp_path):
    df = pd.DataFrame({"Personel": ["a", "b"], "Sipariş No": [101, 102], "Gerçekleşme %": [95.5, 110.0],
                       "Toplanan Adet": [40, 60]})
    s = Session()
    s.add_source("T", df)
    p = tmp_path / "g.xlsx"
    s.export(str(p), [("T", "S", {"totals": True, "chart": {"type": "col", "category": "Personel",
                                                             "values": ["Toplanan Adet"]}})])
    ws = load_workbook(p)["S"]
    assert [c.value for c in ws[4]] == ["Toplam", None, None, "=SUBTOTAL(109,D2:D3)"]
    import zipfile
    xml = zipfile.ZipFile(p).read("xl/charts/chart1.xml").decode()
    assert 'delete val="1"' not in xml and xml.count('delete val="0"') == 2


def test_column_width_fits_bold_header_with_filter_and_thousands():
    """Başlık kalın ve filtre oklu; '31.488' gibi binlikli sayı da sığmalı (gerçek Excel'de kesiliyordu)."""
    from openpyxl import Workbook
    from shiftflow.engine.excel_out import _write_table
    ws = Workbook().active
    df = pd.DataFrame({"Toplanan Adet": [31488, 14241], "Hatalı": [260, 140], "Açıklama": ["uzun bir not metni", "x"]})
    _write_table(ws, df, 1, 1, True, False)
    w = {c: ws.column_dimensions[c].width for c in "ABC"}
    assert w["A"] >= len("Toplanan Adet") * 1.1 + 3
    assert w["B"] >= len("Hatalı") * 1.1 + 3
    assert w["C"] >= len("uzun bir not metni") + 2


def test_disk_dolu_anlasilir_ileti(tmp_path, monkeypatch):
    """8 Aralık 2026: C: doluyken 150 bin satırlık dışa aktarma 'Beklenmeyen hata: SerialisationError' verdi."""
    import errno

    import openpyxl
    import pandas as pd
    import pytest
    from shiftflow.engine import excel_out
    from shiftflow.engine.errors import ExportError

    class SerialisationError(Exception):  # lxml.etree.SerialisationError ile aynı ad
        pass

    df = pd.DataFrame({"a": [1, 2]})
    for hata in (SerialisationError("serializer.pxi"), OSError(errno.ENOSPC, "No space left on device")):
        def save(self, path, _h=hata):
            open(path, "wb").close()  # yarım (boş) dosya kalır
            raise _h
        monkeypatch.setattr(openpyxl.Workbook, "save", save)
        out = tmp_path / "cikti.xlsx"
        with pytest.raises(ExportError) as ei:
            excel_out.write_excel(str(out), [("V", df)])
        assert "yer kalmamış" in ei.value.message
        assert not out.exists()


def test_grafik_basligi_ve_gostergesi_cizimin_ustune_binmez(tmp_path):
    """22 Aralık 2026 Windows denemesi: overlay yazılmayınca Excel başlığı ve göstergeyi çubukların üstüne koyuyordu."""
    import re
    import zipfile

    import pandas as pd
    from shiftflow.engine import excel_out

    df = pd.DataFrame({"Ekip": ["A", "B"], "Toplanan": [5, 7], "Hedef": [6, 8]})
    for typ in ("col", "bar", "line", "pie"):
        p = tmp_path / f"{typ}.xlsx"
        excel_out.write_excel(str(p), [("V", df, {"chart": {"type": typ, "category": "Ekip"}})])
        xml = zipfile.ZipFile(p).read("xl/charts/chart1.xml").decode()
        assert re.search(r'</tx>(<layout ?/>)?<overlay val="0" ?/></title>', xml), typ
        assert re.search(r'<legend>.*<overlay val="0" ?/></legend>', xml), typ
