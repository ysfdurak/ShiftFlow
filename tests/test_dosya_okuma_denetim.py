"""Portföy denetimi, C paketi (23 Aralık 2026): SHI-01 başlık araması, SHI-02 hata hücresi, SHI-03 başlıksız liste."""
import openpyxl
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.session import Session


def _xlsx(path, rows):
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    wb.save(path)
    return str(path)


UST = [["Aylık Depo Maliyeti"], ["Kasım 2026"], ["Depo", "Kalem", "Tutar"]] + [[d, k, 100 + i] for i, (d, k) in enumerate(
    (d, k) for d in ("Gebze", "Tuzla") for k in ("Kira", "Enerji", "Personel"))]


def test_masaustu_basligi_bulur(tmp_path):
    df = sio.read_source(_xlsx(tmp_path / "a.xlsx", UST))
    assert list(df.columns) == ["Depo", "Kalem", "Tutar"] and len(df) == 6 and df["Tutar"].sum() == 615
    assert "Başlık 3. satırda bulundu" in df.attrs["read_messages"][0]
    _xlsx(tmp_path / "b.xlsx", UST)
    assert len(sio.read_source(str(tmp_path / "*.xlsx"))) == 12


def test_eski_akis_bozulmaz(tmp_path):
    """Başlık aranmadan önce kaydedilmiş akış 'Aylık Depo Maliyeti, Sütun 2' adlarını bekliyorsa öyle okunur."""
    p = _xlsx(tmp_path / "a.xlsx", UST)
    s = Session()
    s.add_source("R", sio.read_excel(p), path=p)
    assert "Sütun 2" in s.load_source_file("R").columns
    yeni = Session()
    yeni.add_source("R", sio.read_source(p), path=p)
    assert list(yeni.load_source_file("R").columns) == ["Depo", "Kalem", "Tutar"]


def test_hata_hucresi_soylenir(tmp_path):
    rows = [["Kod", "Tutar"]] + [[f"K{i + 1}", 1000 + i] for i in range(20)]
    rows[5][1], rows[10][1] = "#N/A", "#REF!"
    p = _xlsx(tmp_path / "a.xlsx", [["Rapor adı"]] + rows)
    s = Session()
    ds = s.add_source("R", sio.read_source(p), path=p)
    w = s.data["R"].attrs["read_warnings"]
    assert w == ["'Tutar' sütununda 2 hücre hata veriyor ('#YOK'); boş sayıldı, toplama girmedi. Satır: 7, 12."]
    assert s.data["R"]["Tutar"].sum() == 1000 * 18 + sum(range(20)) - 4 - 9
    s.export(str(tmp_path / "o.xlsx"), [(ds, "S")])
    metin = [str(c) for ws in openpyxl.load_workbook(tmp_path / "o.xlsx") for r in ws.iter_rows(values_only=True) for c in r]
    assert any("hata veriyor" in m for m in metin)


def test_hata_metni_csv(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("Kod;Tutar\nA;5\nB;#YOK\nC;7\n", encoding="utf-8")
    df = sio.read_source(str(p))
    assert df["Tutar"].sum() == 12 and "Satır: 3." in df.attrs["read_warnings"][0]


def test_hata_iletisi_ingilizce(tmp_path):
    from shiftflow.ui import dil
    dil.set_language("en")
    try:
        df = sio.read_source(_xlsx(tmp_path / "a.xlsx", [["Code", "Amount"], ["A", "#N/A"], ["B", 5], ["C", 6]]))
        assert dil.T(df.attrs["read_warnings"][0]) == "1 cells in column 'Amount' hold an error ('#N/A'); read as blank and left out of totals. Row: 2." or \
            dil.T(df.attrs["read_warnings"][0]).startswith("1 cell")
    finally:
        dil.set_language("tr")


BASLIKSIZ = [[f"K{i + 1}", ["Hadımköy", "Gebze", "Çorlu"][i % 3], 5706 if i == 0 else 400 + i * 13] for i in range(59)]


@pytest.mark.parametrize("bicim", ["xlsx", "csv", "ust"])
def test_basliksiz_liste(tmp_path, bicim):
    if bicim == "csv":
        p = tmp_path / "a.csv"
        p.write_text("\n".join(";".join(map(str, r)) for r in BASLIKSIZ), encoding="utf-8")
    else:
        p = _xlsx(tmp_path / "a.xlsx", ([["Rapor"]] if bicim == "ust" else []) + BASLIKSIZ)
    df = sio.read_source(str(p))
    assert len(df) == 59 and df.iloc[:, 2].sum() == sum(r[2] for r in BASLIKSIZ) and list(df.columns)[2] == "Sütun 3"
    assert df.attrs["read_messages"] == [sio.NO_HEADER]


@pytest.mark.parametrize("bas", [["Kalem", 2024, 2025], ["Kalem", 2026, "Not"], ["Depo", 1, 2, 3], ["Ad", "Şehir"], ["Kod1", "Tutar"], ["Depo", "2026-01-01", "2026-02-01"]])
def test_baslikli_tablo_baslikli_kalir(tmp_path, bas):
    rows = [bas] + [[f"D{i}"] + [i * 900 + 5] * (len(bas) - 1) for i in range(6)]
    if bas[1] == "Şehir":
        rows = [bas] + [[f"Kişi {i}", "Ankara"] for i in range(6)]
    df = sio.read_source(_xlsx(tmp_path / "a.xlsx", rows))
    assert len(df) == 6 and "read_messages" not in df.attrs
