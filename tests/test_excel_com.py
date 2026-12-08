"""Gerçek Excel'de (Windows) bulunan COM hatalarının Linux'ta da yakalanması."""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from fake_excel import FakeApp, FakeWorkbook  # noqa: E402

from shiftflow.engine.excel_live import ComExcelProvider  # noqa: E402

ROWS = [["Tarih", "Personel", "Adet"]] + [[f"0{i}.11.2026", f"P{i}", i * 10] for i in range(1, 6)]


def test_preview_is_full_table_not_single_cell():
    # pywin32'de Resize(a, b) tek hücre döndürür; önizleme ilk hücrede kalmamalı.
    p = ComExcelProvider(lambda: [FakeApp([FakeWorkbook("Rapor", {"S": ROWS})])])
    wb = p.list_workbooks()[0]
    sh = wb.sheets[0]
    assert (sh.n_rows, sh.n_cols) == (6, 3)
    assert len(sh.preview) == 6 and sh.preview[0] == ["Tarih", "Personel", "Adet"]


class _PVW:
    def __init__(self, wb):
        self.Workbook = wb


def test_protected_view_workbooks_are_listed():
    normal = FakeWorkbook("Acik", {"S": ROWS}, path="C:\\x")
    guarded = FakeWorkbook("Ekten", {"S": ROWS})
    app = FakeApp([normal])
    app.ProtectedViewWindows = [_PVW(guarded)]
    books = ComExcelProvider(lambda: [app]).list_workbooks()
    assert [b.name for b in books] == ["Acik", "Ekten"]
    assert books[1].note == "Korumalı Görünüm" and books[0].note == ""
    assert len(books[1].sheets[0].preview) == 6


def test_excel_duzenleme_kipi_meşgul_iletisi():
    """8 Aralık 2026: F2 kipindeki gerçek Excel 0x800AC472 döndürdü; ileti 'Excel açık mı?' kalıyordu."""
    from shiftflow.engine.excel_live import _com_message
    for kod in ("(-2146777998, 'OLE error 0x800ac472', None, None)", "x 0x8001010A y"):
        assert "meşgul" in _com_message(Exception(kod))
    assert "Excel açık mı" in _com_message(Exception("başka bir hata"))


def test_meşgul_kodu_pywin32_bicimiyle():
    """pywin32 com_error: args = (hresult, metin, excepinfo, argerr); kod onluk ve işaretli gelir."""
    from shiftflow.engine.excel_live import _com_message

    class com_error(Exception):
        pass
    assert "meşgul" in _com_message(com_error(-2147417846, "Call was rejected by callee.", None, None))
    assert "meşgul" in _com_message(com_error(-2147352567, "Exception occurred.",
                                              (0, None, None, None, 0, -2146777998), None))
    assert "meşgul" in _com_message(com_error(0x8001010A, "x", None, None))  # işaretsiz gelirse de
    assert "Excel açık mı" in _com_message(com_error(-2147221021, "Operation unavailable", None, None))


def test_meşgul_excel_attributeerror_verir():
    """Windows'ta günlükte görülen gerçek hata: Excel F2 kipindeyken AttributeError('Excel.Application.Workbooks')."""
    from shiftflow.engine.excel_live import _com_message
    assert "meşgul" in _com_message(AttributeError("Excel.Application.Workbooks"))
    assert "Excel açık mı" in _com_message(AttributeError("'NoneType' object has no attribute 'x'"))
