"""15 Aralık 2026 ürün kararları (çok gözlü tarama soruları): her kural bir testle korunur."""
import importlib.util
import json
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from shiftflow.engine import Session, excel_out, operations
from shiftflow.engine import io as sio
from shiftflow.engine.session import formula_sums
from shiftflow.engine.values import en_number, relative_date, total_rows

WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.fixture
def sf(tmp_path, monkeypatch):
    monkeypatch.setenv("SFWEB_DIR", str(tmp_path))
    spec = importlib.util.spec_from_file_location("sfweb_kararlar", WEB / "sfweb.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def call(name, args=None):
        r = json.loads(mod.dispatch(name, json.dumps(args)))
        assert r["ok"], r
        return r
    call.mod = mod
    return call


def wms(tmp_path, total=("TOPLAM", None, 60)):
    p = tmp_path / "wms.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in [("Tarih", "Sipariş No", "Adet"), ("02.11.2026", 5001, 10), ("02.11.2026", 5002, 20),
                ("03.11.2026", 5003, 30)] + ([total] if total else []):
        ws.append(row)
    wb.save(p)
    return str(p)


def test_m9_agirlikli_adet_saat(sf):
    """Ort. Adet/Saat satır oranlarının düz ortalaması değil, toplam adet ÷ toplam saat."""
    sf("build_demo_flow")
    s = sf.mod._session
    det, kisi = s.result("Vardiya verisi"), s.result("Personel performansı")
    assert "Ort. Adet/Saat" not in kisi.columns
    for _, r in kisi.iterrows():
        d = det[det["Personel ID"] == r["Personel ID"]]
        assert r["Adet/Saat"] == pytest.approx(d["Toplanan Adet"].sum() / d["Süre (dk)"].sum() * 60, abs=0.006)
    assert (kisi["Adet/Saat"] - det.groupby("Personel ID")["Adet/Saat"].mean().to_numpy()).abs().max() > 1


@pytest.mark.parametrize("cell", ["TOPLAM", "Genel Toplam:", "Grand total", "toplam "])
def test_toplam_satiri_tek_tikla_cikar(tmp_path, cell):
    df = sio.read_source(wms(tmp_path, (cell, None, 60)))
    s = Session()
    name = s.add_source("WMS", df, kind="file", path="")
    assert s.has_total_rows(name)
    assert any("toplam satırı" in w for w in s.step_statuses(name)[0].warnings)
    assert s.result(name)["Adet"].sum() == 120  # kullanıcı karar verene kadar veri sessizce değişmez
    s.add_step(name, "sort", {"keys": [{"column": "Adet", "ascending": False}]})
    s.drop_totals(name)
    out = s.result(name)
    assert s.workflow.datasets[name].steps[0].op == "drop_totals"
    assert out["Adet"].tolist() == [30, 20, 10] and out["Sipariş No"].tolist() == [5003, 5002, 5001]
    assert not s.has_total_rows(name) and not s.step_statuses(name)[0].warnings
    # Ertesi günün dosyasında toplam satırı yoksa adım hiçbir şey silmez
    s.bind_source("WMS", sio.read_source(wms(tmp_path, None)))
    assert len(s.result(name)) == 3


def test_toplam_satiri_yalniz_tabloda_dipte_aranir():
    df = pd.DataFrame({"Bölge": ["Toplam", "A", "B", "C", "D"], "Adet": [1, 2, 3, 4, 5]})
    assert total_rows(df) == []
    assert total_rows(pd.DataFrame({"Bölge": ["A", "B", "Toplama 1"], "Adet": [1, 2, 3]})) == []
    # Sıralanmış tabloda kaynağın satır işareti kullanılmaz (yanlış satır silinmesin)
    src = pd.DataFrame({"K": ["b", "a", "TOPLAM"], "Adet": [1, 2, 3]})
    src.attrs["total_rows"] = [2]
    sirali = operations.get("sort").run([src], {"keys": [{"column": "K"}]}, "x").df
    assert "total_rows" not in sirali.attrs
    assert operations.get("drop_totals").run([sirali], {}, "x").df["K"].tolist() == ["a", "b"]


def test_vardiya_gunu_filtresi_gece_vardiyasini_bolmez():
    t = pd.to_datetime(["2026-11-03 06:59", "2026-11-03 07:00", "2026-11-03 23:30", "2026-11-04 03:00", "2026-11-04 07:00"])
    df = pd.DataFrame({"Tarih": t, "N": range(5)})

    def run(**c):
        return operations.get("filter").run([df], {"conditions": [{"column": "Tarih", "op": "eq", "value": "03.11.2026", **c}]}, "x")
    assert run().df["N"].tolist() == [0, 1, 2]
    r = run(day_start="07:00")
    assert r.df["N"].tolist() == [1, 2, 3]
    assert any("Vardiya günü 07:00" in m for m in r.messages)
    assert run(op="ge", day_start="07:00").df["N"].tolist() == [1, 2, 3, 4]
    assert run(op="lt", day_start="07:00").df["N"].tolist() == [0]
    ctx = {"date": "2026-11-03", "start": "2026-11-03T00:00:00", "end": "2026-11-04T00:00:00"}
    p = {"column": "Tarih", "scope": "day", "day_start": "07:00", "__context__": ctx}
    assert operations.get("period_filter").run([df], p, "x").df["N"].tolist() == [1, 2, 3]


def test_bugun_ve_dun():
    now = pd.Timestamp("2026-12-15 10:30")
    assert relative_date("Bugün", now) == relative_date("TODAY", now) == pd.Timestamp("2026-12-15")
    assert relative_date("dün", now) == relative_date("yesterday", now) == pd.Timestamp("2026-12-14")
    assert relative_date("03.11.2026", now) is None
    d = pd.Timestamp.now().normalize()
    df = pd.DataFrame({"T": [d - pd.Timedelta(hours=2), d + pd.Timedelta(hours=1)], "N": [0, 1]})
    for word, want in (("bugün", [1]), ("dün", [0])):
        r = operations.get("filter").run([df], {"conditions": [{"column": "T", "op": "eq", "value": word}]}, "x")
        assert r.df["N"].tolist() == want
    # Metin sütununda 'bugün' yalnız bir sözcüktür
    m = operations.get("filter").run([pd.DataFrame({"M": ["bugün", "x"]})],
                                     {"conditions": [{"column": "M", "op": "eq", "value": "bugün"}]}, "x")
    assert len(m.df) == 1


def test_oran_formulden_anlasilir():
    assert formula_sums("YUVARLA([Toplanan Adet] / [Süre (dk)] * 60; 1)") is False
    assert formula_sums("[Giriş] + [Çıkış]") is True
    assert formula_sums("[Süre (dk)] / 60") is True
    assert formula_sums("EĞER([A]>1;1;0)") is None
    assert excel_out._summable("Giriş/Çıkış Adet")
    for oran in ("Adet/Saat", "Kg/Adet", "Hata %", "Adet / Saat (net)"):
        assert not excel_out._summable(oran)
    assert excel_out._summable("Adet/Saat", {"Adet/Saat": True}) and not excel_out._summable("Hız", {"Hız": False})
    s = Session()
    d = s.add_source("V", pd.DataFrame({"K": ["a", "b"], "G": [1, 2], "Ç": [3, 4], "S": [1, 2]}), kind="file", path="")
    s.add_step(d, "calc", {"name": "Hız", "formula": "[G] / [S]"})
    s.add_step(d, "calc", {"name": "Giriş/Çıkış", "formula": "[G] + [Ç]"})
    s.add_step(d, "rename", {"mapping": {"Hız": "Tempo"}})
    g = s.add_derived("Özet", "group", [d], {"by": ["K"], "values": [{"column": "Tempo", "func": "mean", "name": "T"},
                                                                       {"column": "G", "func": "sum", "name": "Top"}]})
    assert s.column_sums(d) == {"Tempo": False, "Giriş/Çıkış": True}
    assert s.column_sums(g) == {"T": False, "Top": True}


def test_toplam_satiri_excelde_formule_gore(tmp_path):
    s = Session()
    d = s.add_source("V", pd.DataFrame({"K": ["a", "b"], "G": [1, 2], "Ç": [3, 4], "S": [1, 2]}), kind="file", path="")
    s.add_step(d, "calc", {"name": "Tempo", "formula": "[G] / [S]"})
    s.add_step(d, "calc", {"name": "Giriş/Çıkış Adet", "formula": "[G] + [Ç]"})
    p = tmp_path / "o.xlsx"
    s.export(str(p), [(d, "V", {"totals": True})])
    ws = openpyxl.load_workbook(p)["V"]
    son = {ws.cell(1, j).value: ws.cell(ws.max_row, j).value for j in range(1, ws.max_column + 1)}
    assert son["Tempo"] is None and str(son["Giriş/Çıkış Adet"]).startswith("=SUBTOTAL")


def test_uyarilar_sayfasi_ayarla_kapanir(tmp_path):
    s = Session()
    d = s.add_source("V", pd.DataFrame({"B": ["A Blok", "a blok", "A Blok"], "N": [1, 2, 3]}), kind="file", path="")
    g = s.add_derived("Ö", "group", [d], {"by": ["B"], "values": [{"column": "N", "func": "sum"}]})
    for on, want in ((True, True), (False, False)):
        s.set_run_settings({"notes_sheet": on})
        p = tmp_path / f"{on}.xlsx"
        s.export(str(p), [(g, "Ö")])
        assert ("Uyarılar" in openpyxl.load_workbook(p).sheetnames) is want


def test_m22_masaustu_ingilizce_binlik():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from shiftflow.ui import common, dil
    QApplication.instance() or QApplication([])
    assert en_number("1,000") == "1000" and en_number("1,5") == "1,5" and en_number("abc") == "abc"
    df = pd.DataFrame({"Adet": [500, 1500]})
    old = dil.LANG
    try:
        for lang, want in (("tr", "1,000"), ("en", "1000")):
            dil.LANG = lang
            c = common.ConditionRow(df, {"column": "Adet", "op": "gt", "value": "1,000"}).condition()
            assert c["value"] == want
    finally:
        dil.LANG = old


def test_vardiya_gunu_masaustu_duzenlemede_korunur():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from shiftflow.ui import common
    from shiftflow.ui.dialogs import PeriodFilterDialog
    QApplication.instance() or QApplication([])
    df = pd.DataFrame({"T": pd.to_datetime(["2026-11-03"])})
    c = {"column": "T", "op": "eq", "value": "dün", "day_start": "07:00"}
    assert common.ConditionRow(df, c).condition() == c
    d = PeriodFilterDialog(df, {"column": "T", "scope": "day", "day_start": "06:30"})
    assert d.params() == {"column": "T", "scope": "day", "day_start": "06:30"}
    d.shift_day.setChecked(False)
    assert "day_start" not in d.params()


def test_web_komutlari_toplam_ve_akis(sf, tmp_path):
    sf("load_file", {"path": wms(tmp_path), "name": "WMS"})
    assert sf("state", {"dataset": "WMS"})["total_rows"] is True
    sf("drop_totals", {"dataset": "WMS"})
    st = sf("state", {"dataset": "WMS"})
    assert st["total_rows"] is False and st["steps"][1]["op"] == "drop_totals"
    # Saklanan akış JSON'unda veri yoktur
    text = sf("workflow_json")["json"]
    assert "5001" not in text
