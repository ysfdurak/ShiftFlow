"""Gerçek dosyalarda görülen düzenler (22 Aralık 2026 denemesi; sayılar uydurma): bölüm toplamı, üst satır, başlıksız liste."""
import random
import re

import openpyxl
import pandas as pd
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.values import sum_rows


def _xlsx(tmp_path, rows):
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    p = tmp_path / "a.xlsx"
    wb.save(p)
    return str(p)


def test_bolum_toplami_bulunur(tmp_path):
    df = sio.read_excel_find_header(_xlsx(tmp_path, [["Kalem", "Tutar"], ["Boru", 100], ["Vana", 50], ["Toplam Hat", 150], ["Sayaç", 30],
                                                       ["Kablo", 20], ["Ara Toplam", 50], ["Not", 5], ["Genel Toplam", 205]]))
    assert df.attrs["total_rows"] == [2, 5, 7]


def test_bolge_satiri_ve_yan_not():
    rows = [["Batı", 430, 115, None], ["Edirne", 120, 40, None], ["Tekirdağ", 310, 75, "total of June"], ["Ege", 1285, 567, None],
            ["İzmir", 900, 410, None], ["Aydın", 205, 66, None], ["Muğla", 180, 91, None]]
    df = pd.DataFrame(rows, columns=["İl", "Kredi", "Mevduat", "Açıklama"])
    assert sum_rows(df) == ([], [0, 3])


def test_toplam_adli_urun_veri_kalir():
    df = pd.DataFrame([["Vana", 10], ["Toplam Alan", 77], ["Boru", 5], ["Toplam", 12], ["Kablo", 9]], columns=["Ad", "Adet"])
    assert sum_rows(df) == ([], [])


def test_duz_tabloda_yanlis_alarm_yok():
    r = random.Random(7)
    for k in range(200):
        df = pd.DataFrame([[f"K{i}", r.randint(0, 50 if k % 2 else 9000)] for i in range(r.randint(6, 60))], columns=["Ad", "Adet"])
        assert sum_rows(df) == ([], []), df


def test_basliksiz_listede_ilk_satir_veri_kalir(tmp_path):
    df = sio.read_excel_find_header(_xlsx(tmp_path, [[1961, 235.5, 26.8], [2000, 240, 27.1], [2100, 250, 28]]))
    assert len(df) == 3 and list(df.columns)[0] == "Sütun 1"


def test_yil_ve_gun_basligi_korunur(tmp_path):
    df = sio.read_excel_find_header(_xlsx(tmp_path, [["Ürün", 2023, 2024, 2025], ["A", 1, 2, 3], ["B", 4, 5, 6]]))
    assert list(df.columns) == ["Ürün", "2023", "2024", "2025"]


def test_iki_satirli_baslik_ve_donem_kodu(tmp_path):
    df = sio.read_excel_find_header(_xlsx(tmp_path, [["İllere göre krediler"], ["İller", "Krediler", None, None], [None, "Kamu", "Özel", "Toplam"],
                                                       ["Edirne", 1, 2, 3], ["Kars", 4, 5, 9]]))
    assert list(df.columns) == ["İller", "Krediler Kamu", "Krediler Özel", "Krediler Toplam"] and df["Krediler Özel"].sum() == 7
    (tmp_path / "b").mkdir()
    df = sio.read_excel_find_header(_xlsx(tmp_path / "b", [[None, 202401, 202402, 202403], ["İl", "Ocak", "Şubat", "Mart"], ["Edirne", 1, 2, 3], ["Kars", 4, 5, 6]]))
    assert list(df.columns) == ["İl", "Ocak", "Şubat", "Mart"]


# --- İngilizce (ABD) dosyalar: 533 gerçek CSV pandas ile karşılaştırıldı, 638 sütun sessizce yanlış okunuyordu (22 Aralık 2026) ---

def _oku(text):
    from shiftflow.engine.io import parse_text_table
    return parse_text_table(text)


def test_us_numbers_are_read_per_column():
    df = _oku('Item,Sales,Rate\nA,"1,234",1.5\nB,"12,345",1.234\nC,950,12.345')
    assert df["Sales"].tolist() == [1234, 12345, 950]
    assert df["Rate"].tolist() == [1.5, 1.234, 12.345]


def test_ambiguous_comma_follows_the_file():
    assert _oku('Item,Sales\nA,"1,234"\nB,"2,345"')["Sales"].tolist() == [1234, 2345]
    assert _oku("Ürün;Oran\nA;1,234\nB;2,345")["Oran"].tolist() == [1.234, 2.345]


def test_turkish_files_are_unchanged():
    df = _oku("Ürün;Tutar;Oran;Kg\nA;1.234;1,5;1,250\nB;12.345;2,25;0,5\nC;(1.500,50);3;2")
    assert df["Tutar"].tolist() == [1234, 12345, -1500.5]
    assert df["Oran"].tolist() == [1.5, 2.25, 3]
    assert df["Kg"].tolist() == [1.25, 0.5, 2]


def test_day_month_order_is_decided_once_per_column():
    gun = lambda df, c="Date": df[c].dt.strftime("%Y-%m-%d").tolist()
    assert gun(_oku("Date,X\n1/25/2024,1\n1/2/2024,2")) == ["2024-01-25", "2024-01-02"]
    assert gun(_oku("Date,X\n1/1/2024,1\n2/1/2024,2\n3/1/2024,3")) == ["2024-01-01", "2024-02-01", "2024-03-01"]
    assert gun(_oku("Date,Ship\n1/2/2024,1/25/2024\n3/4/2024,3/29/2024")) == ["2024-01-02", "2024-03-04"]
    assert gun(_oku("Date;X\n25.01.2024;1\n02.01.2024;2")) == ["2024-01-25", "2024-01-02"]
    assert gun(_oku("Date;X\n1/2/2024;1\n3/4/2024;2")) == ["2024-02-01", "2024-04-03"]


def test_undecidable_dates_in_an_english_file_are_reported():
    df = _oku("Date,Rate\n1/2/2024,1.5\n3/4/2024,2.25")
    assert any("ayırt edilemedi" in w for w in df.attrs.get("read_warnings", []))
    assert not _oku("Tarih;Oran\n1/2/2024;1,5\n3/4/2024;2,25").attrs.get("read_warnings")


# --- İngilizce arayüz gerçek dosyalarla (masaüstü penceresi 60 dosyayla sürüldü) ---

@pytest.fixture
def english():
    from shiftflow.ui import dil
    dil.set_language("en")
    yield dil
    dil.set_language("tr")


def test_english_headers_and_excel_notes(english, tmp_path):
    import datetime as dt
    from openpyxl import load_workbook
    from shiftflow.engine.io import parse_text_table
    from shiftflow.engine.session import Session
    df = parse_text_table("Item,,Date\nA,5,2024-01-02\nB,7,2024-01-03\nTotal,12,")
    assert list(df.columns) == ["Item", "Column 2", "Date"]
    s = Session()
    ds = s.add_source("sales", df)
    path = tmp_path / "out.xlsx"
    s.export(str(path), [(ds, "sales")], lang="en", translate=english.T)
    wb = load_workbook(path)
    text = [str(v) for ws in wb for r in ws.iter_rows(values_only=True) for v in r if isinstance(v, str)]
    assert any("total row" in t.lower() for t in text)
    assert not [t for t in text if re.search("[çğışöüÇĞİŞÖÜ]|Kaynak|Toplam", t)]
    assert next(c for r in wb["sales"].iter_rows() for c in r if isinstance(c.value, dt.datetime)).number_format == "d mmm yyyy"


def test_flow_saved_in_the_other_language_still_finds_unnamed_columns(english):
    from shiftflow.engine.io import parse_text_table
    from shiftflow.engine.session import Session
    s = Session()
    s.add_source("satis", parse_text_table("Item,\nA,5\nB,7"))
    english.set_language("tr")
    yeni = parse_text_table("Item,\nC,1\nD,2")
    assert list(yeni.columns)[1] == "Sütun 2"
    assert not s.check_source("satis", yeni)["missing"]
    s.bind_source("satis", yeni)
    assert list(s.data["satis"].columns)[1] == "Column 2"
