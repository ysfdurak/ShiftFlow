"""Satır sınırı dosya tabloya çevrilmeden denetlenir (22 Aralık 2026: 25 MB'lık CSV sayfayı 10-13 sn donduruyordu)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "web"))
import sfweb  # noqa: E402


@pytest.fixture
def sinir(monkeypatch):
    monkeypatch.setattr(sfweb, "MAX_UPLOAD_ROWS", 100)


def _yaz(tmp_path, icerik, enc="utf-8"):
    p = tmp_path / "a.csv"
    p.write_bytes(icerik.encode(enc))
    return str(p)


@pytest.mark.parametrize("son", ["\n", "\r\n", "\r"])
def test_sinir_asilinca_cozumlemeden_reddedilir(tmp_path, monkeypatch, sinir, son):
    monkeypatch.setattr(sfweb.sio, "read_source", lambda *a: pytest.fail("dosya çözümlendi"))
    with pytest.raises(sfweb.ShiftFlowError, match="en fazla 100 satır kabul eder; dosyada 101 satır var"):
        sfweb._read_upload(_yaz(tmp_path, son.join(["Ad;Adet"] + [f"x{i};{i}" for i in range(101)]) + son), None)


@pytest.mark.parametrize("satirlar", [
    [f"x{i};{i}" for i in range(100)],                       # tam sınırda
    [f'"x{i}\nikinci satır";{i}' for i in range(100)],       # tırnak içinde satır sonu
    [s for i in range(100) for s in (f"x{i};{i}", "")],      # araya boş satır
])
def test_sinirdaki_dosya_yanlislikla_reddedilmez(tmp_path, sinir, satirlar):
    assert len(sfweb._read_upload(_yaz(tmp_path, "\n".join(["Ad;Adet"] + satirlar)), None)) == 100


def test_utf16_sinir_asimi_yine_reddedilir(tmp_path, sinir):
    with pytest.raises(sfweb.ShiftFlowError, match="dosyada 101 satır var"):
        sfweb._read_upload(_yaz(tmp_path, "\n".join(["Ad;Adet"] + [f"x{i};{i}" for i in range(101)]), "utf-16"), None)


def _xlsx(tmp_path, satir, bos_bicimli=0, baslik_ustu=()):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    w = wb.active
    for x in baslik_ustu:
        w.append([x])
    w.append(["Ad", "Adet"])
    for i in range(satir):
        w.append([f"x{i}", i])
    for i in range(bos_bicimli):
        w.cell(row=w.max_row + 1, column=1).font = Font(bold=True)
    p = tmp_path / "a.xlsx"
    wb.save(p)
    return str(p)


def test_excel_siniri_asinca_okunmadan_reddedilir(tmp_path, monkeypatch, sinir):
    monkeypatch.setattr(sfweb.sio, "read_excel_find_header", lambda *a: pytest.fail("dosya okundu"))
    with pytest.raises(sfweb.ShiftFlowError, match="dosyada 300 satır var"):
        sfweb._read_upload(_xlsx(tmp_path, 300), None)


def test_excelde_bicimlenmis_bos_satir_ve_rapor_basligi_sinira_sayilmaz(tmp_path, sinir):
    yol = _xlsx(tmp_path, 100, bos_bicimli=400, baslik_ustu=("Aylık rapor", "Depo 3"))
    assert len(sfweb._read_upload(yol, None)) == 100


def test_excel_sinira_yakin_asim_yine_reddedilir(tmp_path, sinir):
    with pytest.raises(sfweb.ShiftFlowError, match="dosyada 101 satır var"):
        sfweb._read_upload(_xlsx(tmp_path, 101), None)
