"""TARİH ay ve gün taşmasını Excel gibi çözer; 10E5 gibi kodlar sayıya dönmez (1 Ocak 2027).

TARİH([Yıl]; [Ay]+1; 0) yalnız aralık satırında uyarısız boş kalıyordu; 10E4 ile 1E5 aynı koda (100000) iniyordu."""
import datetime as dt
import json
import random

import openpyxl
import pandas as pd
import pytest

from shiftflow.engine import expression as E
from shiftflow.engine import io, session
from shiftflow.ui import dil


def hesap(f, df):
    notes = []
    return E.evaluate(f, df, "t", notes=notes)[0].tolist(), notes


def elle(y, m, d):
    """Programdan bağımsız: ayları birer birer say, günü ayın 1'ine ekle."""
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return dt.datetime(y, m, 1) + dt.timedelta(d - 1)


def test_ay_sonu_ve_sonraki_ay():
    df = pd.DataFrame({"Y": [2026, 2026, 2028], "A": [12, 2, 2]})
    assert hesap("TARİH([Y];[A]+1;0)", df) == ([pd.Timestamp(2026, 12, 31), pd.Timestamp(2026, 2, 28), pd.Timestamp(2028, 2, 29)], [])
    assert hesap("TARİH([Y];[A]+1;1)", df)[0] == [pd.Timestamp(2027, 1, 1), pd.Timestamp(2026, 3, 1), pd.Timestamp(2028, 3, 1)]
    assert hesap("TARİH([Y];[A]-12;1)", df)[0][0] == pd.Timestamp(2025, 12, 1)


def test_tasma_bagimsiz_hesapla_ayni():
    r = random.Random(7)
    rows = [(r.randint(1900, 2200), r.randint(-40, 60), r.randint(-900, 900)) for _ in range(5000)]
    got, _ = hesap("TARİH([Y];[A];[G])", pd.DataFrame(rows, columns=["Y", "A", "G"]))
    assert got == [elle(*x) for x in rows]


def test_bos_satir_bos_kalir_cikmayan_soylenir():
    got, notes = hesap("TARİH([Y];[A];[G])", pd.DataFrame({"Y": [2026, None, 20261], "A": [1, 1, 1], "G": [5, 5, 5]}))
    assert got[0] == pd.Timestamp(2026, 1, 5) and pd.isna(got[1]) and pd.isna(got[2])
    assert notes == ["TARİH: 1 satırda yıl, ay ve günden tarih çıkmadı, sonuç boş. İlk örnek: yıl 20261, ay 1, gün 5."]


def test_31_subat_tasinir_ve_soylenir():
    got, notes = hesap("TARİH([Y];[A];[G])", pd.DataFrame({"Y": [2026, 2026], "A": [2, 3], "G": [31, 31]}))
    assert got == [pd.Timestamp(2026, 3, 3), pd.Timestamp(2026, 3, 31)]
    assert notes == ["TARİH: 1 satırda ayın o günü yok, Excel gibi sonraki aya taşındı. İlk örnek: 31.02.2026 → 03.03.2026."]
    dil.set_language("en")
    try:
        assert dil.T(notes[0]) == "TARİH: in 1 row the month has no such day, so it moved into the next month as in Excel. First example: 31.02.2026 → 03.03.2026."
    finally:
        dil.set_language("tr")


KODLAR = ["10E5", "11E5", "2E3", "10E4", "1E5", "1001"]


def _xlsx(path, values):
    wb = openpyxl.Workbook()
    wb.active.append(["Kod", "Adet"])
    for i, v in enumerate(values):
        wb.active.append([v, i + 1])
    wb.save(path)
    return str(path)


def _csv(path, values):
    path.write_text("Kod;Adet\n" + "".join(f"{v};{i + 1}\n" for i, v in enumerate(values)), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("yaz,ad", [(_xlsx, "k.xlsx"), (_csv, "k.csv")])
def test_uslu_kod_metin_kalir(tmp_path, yaz, ad):
    df = io.read_source(yaz(tmp_path / ad, KODLAR))
    assert df["Kod"].tolist() == KODLAR and df["Adet"].sum() == 21
    s = session.Session()
    s.add_source("M", df)
    s.add_step("M", "filter", {"conditions": [{"column": "Kod", "op": "eq", "value": "1E5"}]})
    assert s.result("M")["Adet"].tolist() == [5]
    assert E.evaluate('EĞER([Kod]="1E5";1;0)', df)[0].tolist() == [0, 0, 0, 0, 1, 0]


@pytest.mark.parametrize("degerler,beklenen", [
    (["1.5E5", "2E3"], [150000, 2000]), (["1E+05", "2E3"], [100000, 2000]), (["1E-3", "5"], [0.001, 5]), (["-3", "2E3"], [-3, 2000]),
    (["1000", "2000"], [1000, 2000])])
def test_olcum_sutunu_sayi_okunur(tmp_path, degerler, beklenen):
    assert io.read_source(_csv(tmp_path / "o.csv", degerler))["Kod"].tolist() == beklenen


def test_eski_akis_sayi_okumaya_devam_eder_ve_soylenir(tmp_path):
    data = _csv(tmp_path / "k.csv", KODLAR)
    s = session.Session()
    s.add_source("M", io.read_source(data))
    s.add_step("M", "calc", {"name": "X", "formula": "[Kod]"})
    path = tmp_path / "akis.json"
    s.save_workflow(str(path))
    flow = json.loads(path.read_text(encoding="utf-8"))
    flow["reading"] = 1
    for c in flow["sources"][0]["expected_columns"]:
        c.pop("zero", None)
        c["type"] = "number"
    path.write_text(json.dumps(flow), encoding="utf-8")
    s = session.Session()
    s.load_workflow(str(path))
    assert s.check_source("M", io.read_source(data))["type_changes"] == []
    s.bind_source("M", io.read_source(data))
    assert s.result("M")["X"].tolist() == [1000000, 1100000, 2000, 100000, 100000, 1001]
    assert s.reading_note() == session.READING_NOTE_EXP
    s.update_reading()
    assert s.result("M")["X"].tolist() == KODLAR and s.reading_note() == ""
