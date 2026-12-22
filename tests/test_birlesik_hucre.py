"""Birleştirilmiş hücreli dosya uyarısız eksik toplanmaz (22 Aralık 2026: İzmir 60 yerine 10 çıkıyordu)."""
import openpyxl
import pandas as pd
import pytest

from shiftflow.engine import io as sio
from shiftflow.engine.session import Session
from tests.test_web_bridge import sf  # noqa: F401


def rapor(tmp_path, ust=(), birlesik=("A{0}:A{2}", "A{3}:A{4}"), ad="r.xlsx", toplam=False, sayfa=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    if sayfa:
        ws["A1"] = "başka sayfa"
        ws = wb.create_sheet(sayfa)
    rows = [["Bölge", "Vardiya", "Adet"], ["İzmir", "A", 10], [None, "B", 20], [None, "C", 30], ["Bursa", "A", 5], [None, "B", 7]]
    for i, r in enumerate([*ust, *rows, *([["TOPLAM", None, 72]] if toplam else [])], 1):
        for j, v in enumerate(r, 1):
            ws.cell(i, j, v)
    ilk = [len(ust) + k for k in range(2, 7)]
    for b in birlesik:
        ws.merge_cells(b.format(*ilk))
    p = tmp_path / ad
    wb.save(p)
    return str(p)


def topla(s, name):
    return s.result(name).groupby("Bölge")["Adet"].sum().to_dict()


def test_uyarir_ve_tek_tikla_duzelir(tmp_path):
    s = Session()
    name = s.add_source("R", sio.read_source(rapor(tmp_path)), kind="file", path="")
    uyari = s.step_statuses(name)[0].warnings
    assert len(uyari) == 1 and "'Bölge'" in uyari[0] and "3 hücre boş" in uyari[0]
    assert topla(s, name) == {"İzmir": 10, "Bursa": 5}   # kullanıcı karar verene kadar veri sessizce değişmez
    s.fill_merged(name)
    assert topla(s, name) == {"İzmir": 60, "Bursa": 12}
    assert not s.merged_columns(name) and not s.step_statuses(name)[0].warnings


def test_kapali_adim_uyariyi_kaldirmaz(tmp_path):
    s = Session()
    name = s.add_source("R", sio.read_source(rapor(tmp_path)), kind="file", path="")
    s.fill_merged(name)
    s.workflow.datasets[name].steps[0].enabled = False
    assert s.merged_columns(name) == {"Bölge": 3}


def test_toplam_satiri_da_varsa_ikisi_birlikte(tmp_path):
    s = Session()
    name = s.add_source("R", sio.read_source(rapor(tmp_path, toplam=True)), kind="file", path="")
    s.fill_merged(name)
    s.drop_totals(name)
    assert topla(s, name) == {"İzmir": 60, "Bursa": 12}
    s2 = Session()
    name = s2.add_source("R", sio.read_source(rapor(tmp_path, toplam=True)), kind="file", path="")
    s2.drop_totals(name)
    s2.fill_merged(name)
    assert topla(s2, name) == {"İzmir": 60, "Bursa": 12}
    assert [x.op for x in s2.workflow.datasets[name].steps] == ["drop_totals", "fill_down"]


@pytest.mark.parametrize("ust", [[["Günlük rapor"], ["22.12.2026"]], [["Günlük rapor"], [None], [None]]])
def test_ustte_rapor_basligi_varken_satirlar_kaymaz(tmp_path, ust):
    df = sio.read_excel_find_header(rapor(tmp_path, ust=ust))
    assert list(df.columns) == ["Bölge", "Vardiya", "Adet"] and df.attrs["merged_cols"] == {"Bölge": 3}


def test_secilen_sayfa_ve_klasor(tmp_path):
    p = rapor(tmp_path, sayfa="Şubat & Mart")
    assert sio.read_source(p, "Şubat & Mart").attrs["merged_cols"] == {"Bölge": 3}
    assert sio.merged_rows(p) == sio.merged_rows(p, "Sheet") == [] and len(sio.merged_rows(p, "Şubat & Mart")) == 2
    rapor(tmp_path, ad="k_1.xlsx")
    rapor(tmp_path, ad="k_2.xlsx")
    assert sio.read_source(str(tmp_path / "k_*.xlsx")).attrs["merged_cols"] == {"Bölge": 6}


@pytest.mark.parametrize("birlesik", [(), ("C{0}:C{2}",), ("A{3}:B{3}",)])
def test_gereksiz_uyari_yok(tmp_path, birlesik):
    """Birleştirme yok; tutar birleştirilmiş (doldurulursa toplam şişer); yan yana birleştirme."""
    assert "merged_cols" not in sio.read_source(rapor(tmp_path, birlesik=birlesik)).attrs


def test_sutun_adi_eslenince(tmp_path):
    s = Session()
    name = s.add_source("R", sio.read_source(rapor(tmp_path)), kind="file", path="")
    s.workflow.sources[s.workflow.datasets[name].origin.source].column_map = {"Bölge": "Region"}
    assert s.merged_columns(name) == {"Region": 3}
    s.fill_merged(name)
    assert s.result(name)["Region"].notna().all()


def test_bozuk_ya_da_baska_dosyada_yukleme_durmaz(tmp_path):
    p = tmp_path / "x.xlsx"
    p.write_bytes(b"zip degil")
    assert sio.merged_rows(str(p)) == [] and sio.merged_rows("yok.xlsx") == [] and sio.merged_rows("a.csv") == []


def test_buyuk_dosyada_parca_siniri(tmp_path):
    """Birleştirme bilgisi sayfa XML'inin sonundadır; 1 MB'lık parçaların sınırına denk gelen kayıt kaçmaz."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Bölge", "Not", "Adet"])
    n = 24000
    for i in range(n):
        ws.append([f"B{i // 3}" if i % 3 == 0 else None, "açıklama metni", i])
    for r in range(2, n + 2, 3):
        ws.merge_cells(start_row=r, end_row=r + 2, start_column=1, end_column=1)
    p = str(tmp_path / "b.xlsx")
    wb.save(p)
    assert len(sio.merged_rows(p)) == n // 3
    assert pd.Series(sio.read_source(p).attrs["merged_cols"]).to_dict() == {"Bölge": n // 3 * 2}


def test_web_komutu(sf, tmp_path):  # noqa: F811
    sf("load_file", {"path": rapor(tmp_path), "name": "R"})
    assert sf("state", {"dataset": "R"})["merged"] == {"Bölge": 3}
    sf("fill_merged", {"dataset": "R"})
    st = sf("state", {"dataset": "R"})
    assert st["merged"] == {} and st["steps"][1]["op"] == "fill_down"
