"""Ortak içe aktarma paketine geçiş (ysfdurak.com/sablonlar/ice-aktarma, paket 1)."""
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.errors import DataImportError


def _oku(tmp_path, bayt, **k):
    p = tmp_path / "rapor.csv"
    p.write_bytes(bayt)
    return sio.read_csv(str(p), **k)


def test_tek_sutunda_ondalik_virgul_ayrac_sayilmaz(tmp_path):
    df = _oku(tmp_path, "Tutar\n1,5\n2,5\n3,5\n".encode())
    assert list(df.columns) == ["Tutar"]
    assert df["Tutar"].tolist() == [1.5, 2.5, 3.5]


def test_aciklamada_virgul_olan_noktali_virgullu_dosya(tmp_path):
    df = _oku(tmp_path, "Kod;Açıklama;Adet\nA1;x, y, z;5\nA2;q, w, e;6\n".encode("cp1254"))
    assert list(df.columns) == ["Kod", "Açıklama", "Adet"]
    assert df["Açıklama"].tolist() == ["x, y, z", "q, w, e"]


def test_excel_ayrac_bildirimi_ve_inc_isareti(tmp_path):
    df = _oku(tmp_path, 'sep=;\nAd;Adet\n12" boru;5\n3" vana;6\n'.encode())
    assert df["Ad"].tolist() == ['12" boru', '3" vana']


def test_yil_basliklari_sutun_kalir(tmp_path):
    assert _oku(tmp_path, b"2024,2025,2026\n1,2,3\n4,5,6\n").shape == (2, 3)


def test_metin_olmayan_ve_bos_dosya(tmp_path):
    with pytest.raises(DataImportError, match="Metin dosyası değil"):
        _oku(tmp_path, b"PK\x03\x04\x00\x00")
    with pytest.raises(DataImportError, match="Dosya boş"):
        _oku(tmp_path, b"")
