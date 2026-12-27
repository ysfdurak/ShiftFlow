"""Eksi yazımları (ortak kural K3 eki, 27 Aralık 2026): TABLOTOPLA '250-' ve '−250' değerlerini notsuz atlıyordu.

Beklenenler elle; iade_raporu.json toplamları pandas ile, metne çevrilmeden önceki doğru tutarlardan.
Kayıtlı akış: eski okumalı akışın (values.READING 1) sonucu değişmez, atlanan değerin sayısı notta yazar."""
import json
import pathlib

import pandas as pd
import pytest

from shiftflow.engine import expression, operations
from shiftflow.engine.values import to_number, use_reading
from shiftflow.ui import dil

HERE = pathlib.Path(__file__).parent
SPELL = json.loads((HERE / "eksi_yazimlari.json").read_text(encoding="utf-8"))
REFUND = json.loads((HERE / "iade_raporu.json").read_text(encoding="utf-8"))


def one(text):
    seen = []
    values, bad = to_number(pd.Series([text], dtype=object), "tr", seen)
    return values.iloc[0], bad


def table(formula, frame):
    notes = []
    result, _ = expression.evaluate(formula, pd.DataFrame({"q": [1]}), tables={"T": frame}, notes=notes)
    return float(result.iloc[0]), notes


@pytest.mark.parametrize("text, expected", SPELL["eksi"])
def test_minus_family(text, expected):
    value, bad = one(text)
    assert bad == 0 and value == pytest.approx(expected)


@pytest.mark.parametrize("text", SPELL["degil"])
def test_codes_ranges_dates_are_not_numbers(text):
    assert one(text)[1] == 1


def test_refund_report_matches_pandas():
    frame = pd.DataFrame(REFUND["satirlar"], columns=["Kod", "Ürün", "Tutar"])
    total, notes = table('TABLOTOPLA("T";"Tutar")', frame)
    assert total == pytest.approx(REFUND["toplam"], abs=0.005)
    assert len(notes) == 1 and "değer eksi okundu" in notes[0]
    for product, expected in REFUND["urun"].items():
        assert table(f'ETOPLA("T";"Ürün";"{product}";"Tutar")', frame)[0] == pytest.approx(expected, abs=0.005), product


@pytest.mark.parametrize("name", ["TABLOTOPLA", "TABLOORT", "TABLOMAK", "TABLOMİN"])
def test_table_functions_say_what_they_skip(name):
    frame = pd.DataFrame({"Tutar": ["1000", "\u2212250", "250-", "(100)", "yok", "10-20"]})
    value, notes = table(f'{name}("T";"Tutar")', frame)
    assert value == {"TABLOTOPLA": 400, "TABLOORT": 100, "TABLOMAK": 1000, "TABLOMİN": -250}[name]
    assert notes == [f"{name}: 'Tutar' sütununda 2 değer eksi okundu ('\u2212250' gibi).",
                     f"{name}: 'Tutar' sütununda sayı olmayan 2 değer yok sayıldı."]
    dil.set_language("en")
    try:
        assert not [n for n in notes if any(w in dil.T(n) for w in ("sütununda", "değer"))]
    finally:
        dil.set_language("tr")


def test_convert_step_tells_the_difference():
    frame = pd.DataFrame({"Tutar": ["5", "250-", "yok"]}, dtype=object)
    result = operations._run_convert([frame], {"column": "Tutar", "to": "number"}, "")
    assert result.df["Tutar"].tolist()[:2] == [5, -250] and pd.isna(result.df["Tutar"].iloc[2])
    assert [w[:20] for w in result.warnings] == ["1 değer eksi okundu ", "1 değer sayı tipine "]


def test_saved_flows_without_these_spellings_do_not_change():
    frame = pd.DataFrame({"Tutar": ["1.250,50", "-3", "(4)", "7 TL", "%10"]}, dtype=object)
    plain, bad = to_number(frame["Tutar"])
    extended, bad2 = to_number(frame["Tutar"], minus=[])
    assert bad == bad2 == 0 and plain.equals(extended)
    assert table('TABLOTOPLA("T";"Tutar")', frame)[1] == []
    assert to_number(pd.Series(["1", "250-"], dtype=object))[1] == 1   # tür belirleme eskisi gibi


def test_old_flow_keeps_its_result_and_says_what_it_skips():
    frame = pd.DataFrame({"Tutar": ["1000", "\u2212250", "250-", "(100)"]}, dtype=object)
    with use_reading(1):
        assert table('TABLOTOPLA("T";"Tutar")', frame) == (900, ["TABLOTOPLA: 'Tutar' sütununda sayı olmayan 2 değer yok sayıldı."])
        result = operations._run_convert([frame], {"column": "Tutar", "to": "number"}, "")
        assert result.df["Tutar"].isna().sum() == 2
    assert table('TABLOTOPLA("T";"Tutar")', frame)[0] == 400
