"""Çok gözlü tarama (15 Aralık 2026), ciddiyet 1 toplu düzeltmelerin korumaları: motor ve demo köprüsü.

Her test düzeltme olmadan düşer; adındaki ya da belgesindeki M numarası inceleme bulgusudur.
Tarayıcıdaki davranışlar `test_web_ciddiyet1.py`'de (Playwright).
"""
import json
import os
import sys

import pandas as pd
import pytest
from openpyxl import load_workbook

from shiftflow.engine import ShiftFlowError
from shiftflow.engine import expression

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
sys.path.insert(0, WEB)


@pytest.fixture()
def sf(tmp_path, monkeypatch):
    import sfweb
    monkeypatch.setattr(sfweb, "WORK_DIR", str(tmp_path))
    sfweb.reset()

    def call(name, args=None):
        return json.loads(sfweb.dispatch(name, json.dumps(args)))
    return call


def _kolonlar(st):
    return [c["name"] for c in st["preview"]["columns"]]


# ---------------------------------------------------------------- İngilizce ve sayı biçimi
def test_formulde_virgul_ve_yuzde_icin_ipucu():
    """M23, M74: 'ROUND(x, 1)' ve '%' hatası ne yapılacağını söyler (';' ve /100)."""
    with pytest.raises(ShiftFlowError) as e:
        expression.tokenize("ROUND([Toplanan Adet]/3, 1)")
    assert "virgülle değil ';' ile ayırın" in e.value.message
    with pytest.raises(ShiftFlowError) as e:
        expression.tokenize("[Toplanan Adet]*10%")
    assert "/100 yazın" in e.value.message


def test_ingilizce_ornek_akis_ingilizce_fonksiyon_adlari(sf):
    """M49: İngilizce demoda örnek akış ROUND ile kurulur (yardım ROUND diyor); sonuç Türkçe akışla aynı."""
    sf("build_demo_flow", {"lang": "en"})
    en = sf("state", {"dataset": "Vardiya verisi"})
    assert "ROUND(" in en["steps"][3]["label"] and "YUVARLA" not in en["steps"][3]["label"]
    sf("build_demo_flow")
    tr = sf("state", {"dataset": "Vardiya verisi"})
    assert "YUVARLA(" in tr["steps"][3]["label"]
    assert en["preview"]["rows"] == tr["preview"]["rows"]


def test_ingilizce_excel_ve_akis_sistem_etiketleri(sf, tmp_path):
    """M31: İngilizce dışa aktarmada Toplam/Genel Toplam/Uyarılar ve dosya adları İngilizce."""
    sf("build_demo_flow", {"lang": "en"})
    r = sf("export", {"lang": "en"})
    assert r["ok"] and r["file"].startswith("ShiftFlow_report")
    wb = load_workbook(r["path"])
    assert "Warnings" in wb.sheetnames and "Uyarılar" not in wb.sheetnames
    assert [c.value for c in wb["Warnings"][1]] == ["Dataset", "Step", "Warning"]
    assert any(row[1] == "start" or str(row[1]).startswith("step ") for row in wb["Warnings"].iter_rows(min_row=2, values_only=True))
    pivot = list(wb["Bölge özeti"].values)
    assert pivot[0][-1] == "Grand Total" and pivot[-1][0] == "Grand Total"
    kaynak = list(wb["Vardiya verisi"].values)
    assert kaynak[-1][0] == "Total"
    tr = sf("export", {"lang": "tr"})
    wb = load_workbook(tr["path"])
    assert "Uyarılar" in wb.sheetnames and list(wb["Bölge özeti"].values)[-1][0] == "Genel Toplam"
    j = sf("workflow_json", {"lang": "en"})
    assert j["file"] == "ShiftFlow_flow.json" and json.loads(j["json"])["name"] == "New workflow"
    j = sf("workflow_json")
    assert j["file"] == "ShiftFlow_akis.json" and json.loads(j["json"])["name"] == "Yeni iş akışı"


def test_yil_sutunu_binlik_ayiricisiz(sf):
    """M44: YIL([Tarih]) önizlemede ve Excel'de 2026 (binlik ayırıcısız; '2.026' değil), toplanmaz."""
    sf("load_sample")
    assert sf("add_step", {"dataset": "Vardiya verisi", "op": "calc", "params": {"name": "X9", "formula": "YIL([Tarih])"}})["ok"]
    st = sf("state", {"dataset": "Vardiya verisi"})
    col = next(c for c in st["preview"]["columns"] if c["name"] == "X9")
    assert col.get("plain") is True
    tam = next(c for c in st["preview"]["columns"] if c["name"] == "Toplanan Adet")
    assert not tam.get("plain")
    r = sf("export")
    ws = load_workbook(r["path"])["Vardiya verisi"]
    j = [c.value for c in ws[1]].index("X9") + 1
    assert ws.cell(row=2, column=j).value == 2026 and ws.cell(row=2, column=j).number_format == "0"
    assert ws.cell(row=ws.max_row, column=j).value is None  # toplam satırında yıl toplanmaz


def test_tarih_saat_sutununda_gece_yarisi_saatiyle_gosterilir(sf, tmp_path):
    """M76: aynı sütunda 00:00 değeri de 'gg.aa.yyyy ss:dd' (yalnız tarih değil)."""
    p = tmp_path / "keys.csv"
    p.write_text("Tarih;Adet\n02.11.2026 23:00;1\n03.11.2026 00:00;2\n03.11.2026 01:00;3\n", encoding="utf-8")
    sf("load_file", {"path": str(p), "name": "keys"})
    st = sf("state", {"dataset": "keys"})
    assert [r[0] for r in st["preview"]["rows"]] == ["02.11.2026 23:00", "03.11.2026 00:00", "03.11.2026 01:00"]
    p2 = tmp_path / "gun.csv"
    p2.write_text("Tarih;Adet\n02.11.2026;1\n03.11.2026;2\n", encoding="utf-8")
    sf("load_file", {"path": str(p2), "name": "gun"})
    assert [r[0] for r in sf("state", {"dataset": "gun"})["preview"]["rows"]] == ["02.11.2026", "03.11.2026"]


# ---------------------------------------------------------------- Sıralama ve gösterim
def _run(key, dfs, params):
    from shiftflow.engine import operations as ops
    return ops.get(key).run(dfs if isinstance(dfs, list) else [dfs], params, "test")


def test_pivot_vardiya_sirasi_ve_turkce_alfabe():
    """M41: vardiya sütunları Sabah, Akşam, Gece (alfabetik değil). M42: satırlar Türkçe alfabe, harf
    ayrımsız ('a blok' 'Yüksek Raf'tan önce, 'Çeki' 'Depo'dan önce). Grupla da aynı sırada."""
    df = pd.DataFrame({"Bölge": ["Yüksek Raf", "a blok", "B Blok", "Çeki", "Depo", "A Blok"],
                       "Vardiya": ["Gece", "Akşam", "Sabah", "Gece", "Sabah", "Akşam"], "Adet": [1, 2, 3, 4, 5, 6]})
    r = _run("pivot", df, {"rows": ["Bölge"], "columns": ["Vardiya"], "values": [{"column": "Adet", "func": "sum"}],
                           "totals": True})
    assert list(r.df.columns) == ["Bölge", "Sabah", "Akşam", "Gece", "Genel Toplam"]
    assert r.df["Bölge"].tolist() == ["A Blok", "a blok", "B Blok", "Çeki", "Depo", "Yüksek Raf", "Genel Toplam"]
    g = _run("group", df, {"by": ["Vardiya"], "values": [{"column": "Adet", "func": "sum"}]})
    assert g.df["Vardiya"].tolist() == ["Sabah", "Akşam", "Gece"]
    # Metin olmayan alan (tarih) kronolojik kalır
    t = pd.DataFrame({"Gün": pd.to_datetime(["2026-11-03", "2026-11-01"]), "Adet": [1, 2]})
    assert _run("group", t, {"by": ["Gün"], "values": [{"column": "Adet", "func": "sum"}]}).df.iloc[:, -1].tolist() == [2, 1]


def test_pivot_sutun_alani_yoksa_etikette_bos_sutun_yok():
    """M79: sütun alanı seçilmeyen pivotun etiketi 'sütun []' yazmaz."""
    from shiftflow.engine import operations as ops
    lab = ops.get("pivot").describe({"rows": ["Personel ID"], "columns": [], "values": [{"column": "Adet", "func": "sum"}]})
    assert "sütun" not in lab and lab.startswith("Pivot: satır [Personel ID], değer [")
    lab = ops.get("pivot").describe({"rows": ["A"], "columns": ["B"], "values": [{"column": "Adet", "func": "sum"}]})
    assert "], sütun [B], değer [" in lab
