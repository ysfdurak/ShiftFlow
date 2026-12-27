"""Eksi yazımları (ortak kural K3 eki, 27 Aralık 2026): TABLOTOPLA '250-' ve '−250' değerlerini notsuz atlıyordu.

Beklenenler elle; iade_raporu.json toplamları pandas ile, metne çevrilmeden önceki doğru tutarlardan.
Kayıtlı akış: eski okumalı akışın (values.READING 1) sonucu değişmez, atlanan değerin sayısı notta yazar."""
import json
import pathlib

import pandas as pd
import pytest

from shiftflow.engine import expression, io as sio, operations, session
from shiftflow.engine.values import minus_cells, to_number, use_reading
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


IADE = pd.DataFrame({"Kod": list("ABCDEF"), "Tutar": ["1000", "\u2212250", "250-", "(100)", "(-50)", "-"]}, dtype=object)


def filtered(frame):
    result = operations._run_filter([frame], {"conditions": [{"column": "Tutar", "op": "lt", "value": "0"}]}, "")
    return result.df["Kod"].tolist(), result.messages


def test_criteria_and_filter_read_the_same_values_as_the_total():
    assert table('TABLOTOPLA("T";"Tutar")', IADE) == (350, ["TABLOTOPLA: 'Tutar' sütununda 3 değer eksi okundu ('\u2212250' gibi)."])
    assert table('ETOPLA("T";"Tutar";"<0";"Tutar")', IADE)[0] == -650
    count, notes = table('EĞERSAY("T";"Tutar";"<0")', IADE)
    assert (count, notes) == (4, ["EĞERSAY: 'Tutar' sütununda 3 değer eksi okundu ('\u2212250' gibi)."])
    kept, messages = filtered(IADE)
    assert kept == ["B", "C", "D", "E"] and "'Tutar' sütununda 3 değer eksi okundu ('\u2212250' gibi)." in messages


def test_old_flow_criteria_and_filter_do_not_change():
    with use_reading(1):
        assert table('ETOPLA("T";"Tutar";"<0";"Tutar")', IADE)[0] == -100
        assert table('EĞERSAY("T";"Tutar";"<0")', IADE) == (1, [])
        assert filtered(IADE)[0] == ["D"]


@pytest.mark.parametrize("dash", SPELL["bos"])
def test_lone_dash_is_an_empty_cell(dash):
    frame = pd.DataFrame({"Tutar": ["5", dash, "7"]}, dtype=object)
    assert table('TABLOTOPLA("T";"Tutar")', frame) == (12, [])
    assert operations._run_convert([frame], {"column": "Tutar", "to": "number"}, "").warnings == []


def test_code_columns_are_not_reported_as_minus():
    assert minus_cells(pd.Series(["A-", "B-", "250-", "X9", "K1"], dtype=object)) == []
    assert minus_cells(pd.Series(["10-20", "0212-250", "5", "6"], dtype=object)) == []
    assert minus_cells(IADE["Tutar"]) == ["\u2212250", "250-", "(-50)"]


def _old_flow(tmp_path):
    data = tmp_path / "m.csv"
    data.write_text("Kod;Tutar\nA;1000\nB;\u2212250\nC;250-\nD;(100)\n", encoding="utf-8-sig")
    s = session.Session()
    s.add_source("M", sio.read_source(str(data)))
    s.add_step("M", "filter", {"conditions": [{"column": "Tutar", "op": "lt", "value": "0"}]})
    path = tmp_path / "eski.json"
    s.save_workflow(str(path))
    flow = json.loads(path.read_text(encoding="utf-8"))
    flow.pop("reading")
    path.write_text(json.dumps(flow), encoding="utf-8")
    s = session.Session()
    s.load_workflow(str(path))
    s.bind_source("M", sio.read_source(str(data)))
    return s


def test_old_flow_strip_preview_switch_and_undo(tmp_path):
    s = _old_flow(tmp_path)
    assert s.workflow.reading == 1 and s.result("M")["Kod"].tolist() == ["D"]
    assert s.reading_notice() == {"note": session.READING_NOTE_MINUS, "about": session.READING_ABOUT_MINUS}
    lines = session.reading_lines(s.preview_reading())
    assert lines == ["M › Tutar: \u2212250 → -250", "'M': 1 satır yerine 3 satır"]
    dil.set_language("en")
    try:
        assert "minus" in dil.T(s.reading_notice()["note"]) and "minus" in dil.T(s.reading_notice()["about"])
    finally:
        dil.set_language("tr")
    s.update_reading()
    assert s.result("M")["Kod"].tolist() == ["B", "C", "D"] and s.reading_notice() == {}
    s.undo()
    assert s.result("M")["Kod"].tolist() == ["D"] and s.reading_notice()
