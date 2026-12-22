"""Gerçek dosyalarda görülen düzenler (22 Aralık 2026 denemesi; sayılar uydurma): bölüm toplamı, üst satır, başlıksız liste."""
import random

import openpyxl
import pandas as pd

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
