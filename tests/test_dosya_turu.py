"""Portföy denetimi SHI-06 ve SHI-04 (24 Aralık 2026): adı Excel, içi başka dosya; İngilizcede sayı sırası ve hata iletileri."""
import re

import openpyxl
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.errors import DataImportError
from shiftflow.engine.session import Session

HTML = """<html><head><meta charset="utf-8"><style>td{color:red}</style></head><body>
<table><tr><td>Oluşturan: WMS</td></tr></table>
<table border=1><tr><th>Tarih</th><th>Depo</th><th>Miktar</th></tr>
<tr><td>01.02.2026</td><td rowspan=2>Gebze</td><td>1.250,5</td></tr>
<tr><td>02.02.2026</td><td>8</td></tr>
<tr><td>03.02.2026</td><td>Tuzla&nbsp;<br>A</td><td>12</td></tr></table></body></html>"""


def _html(tmp_path, ad="stok.xls", kod="utf-8"):
    p = tmp_path / ad
    p.write_bytes(HTML.replace("utf-8", kod).encode(kod))
    return str(p)


@pytest.mark.parametrize("kod", ["utf-8", "windows-1254", "utf-16"])
def test_web_sayfasi_olan_xls_okunur(tmp_path, kod):
    df = sio.read_source(_html(tmp_path, kod=kod))
    assert list(df.columns) == ["Tarih", "Depo", "Miktar"] and df["Miktar"].sum() == pytest.approx(1270.5)
    assert str(df["Tarih"].dtype).startswith("datetime") and df["Depo"].iloc[2] == "Tuzla A"
    assert df.attrs["read_messages"][0] == sio.HTML_NOTE
    assert df.attrs["merged_cols"] == {"Depo": 1}, "birleşik hücrenin boş kalan satırı söylenir"
    assert sio.list_sheets(_html(tmp_path, kod=kod)) == []


def test_web_sayfasi_akista_yenilenir(tmp_path):
    p = _html(tmp_path)
    s = Session()
    s.add_source("Stok", sio.read_source(p), path=p)
    assert len(s.load_source_file("Stok")) == 3


def _parolali(p):
    p.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 1016 + "EncryptedPackage".encode("utf-16le") + b"\0" * 3000)


@pytest.mark.parametrize("ad, yaz, beklenen", [
    ("parola.xlsx", _parolali, "parola korumalı"),
    ("yarim.xlsx", lambda p: p.write_bytes(b"PK\x03\x04" + b"\0" * 200), "bozuk ya da yarım inmiş"),
    ("resim.xlsx", lambda p: p.write_bytes(b"\x89PNG\r\n" + b"\0" * 200), "Excel dosyası değil"),
    ("eski.xls", lambda p: p.write_text('<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"/>'), "Excel XML"),
    ("bos.xls", lambda p: p.write_text("<html><body>Oturum süresi doldu</body></html>"), "tablo yok"),
])
def test_neden_okunamadigi_soylenir(tmp_path, ad, yaz, beklenen):
    p = tmp_path / ad
    yaz(p)
    with pytest.raises(DataImportError) as e:
        sio.read_source(str(p))
    assert beklenen in e.value.message and f"'{ad}'" in e.value.message, e.value.message


def test_olmayan_sayfa_iletisi_degismedi(tmp_path):
    p = tmp_path / "a.xlsx"
    openpyxl.Workbook().save(p)
    with pytest.raises(DataImportError, match="'Yok' adlı çalışma sayfası bulunamadı"):
        sio.read_source(str(p), "Yok")


def test_ingilizcede_sayi_sirasi_ve_hata_iletisi():
    dil = pytest.importorskip("shiftflow.ui.dil")
    dil.set_language("en")
    try:
        assert dil.T("3.000 satırın ilk 200 satırı").startswith("first 200 of 3")
        r = dil.T("Çoktan-çoğa eşleşme var: 4 anahtar her iki tabloda da tekrar ediyor. Satır sayısı 100 yerine 160 olacak. "
                  "Bu genellikle yanlış anahtar seçiminden kaynaklanır.")
        assert "will be 160 instead of 100" in r and "4 keys" in r
        for kalip in re.findall(r'msg = f"([^"]+)"', open(sio.__file__, encoding="utf-8").read()):
            en = dil.T(kalip.replace("{ad}", "rapor.xlsx"))
            assert "'rapor.xlsx'" in en and not re.search("[çğıöşüÇĞİÖŞÜ]", en), en
        assert dil.T(sio.HTML_NOTE) != sio.HTML_NOTE
    finally:
        dil.set_language("tr")
