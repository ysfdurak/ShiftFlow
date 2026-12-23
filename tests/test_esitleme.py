"""Masaüstü ile tarayıcı demosunun eşitliği (kullanıcı kararı, 15 Aralık 2026: "tarayıcı ve masaüstü her zaman eşit").

İki koruma:
1. Motorun her adım türü demonun "+ Adım ekle" menüsünde var (yeni adım yalnız masaüstüne eklenirse düşer).
2. Aynı akışın Excel çıktısı iki yoldan aynı sayfaları ve etiketleri taşır (Uyarılar, Rapor bilgisi; İngilizce de).
"""
import json
import os
import re
import sys

import openpyxl
import pytest

from shiftflow.engine import Session, operations

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
sys.path.insert(0, WEB)


@pytest.fixture()
def sf(tmp_path, monkeypatch):
    import sfweb
    monkeypatch.setattr(sfweb, "WORK_DIR", str(tmp_path))
    sfweb.reset()

    def call(name, args=None):
        r = json.loads(sfweb.dispatch(name, json.dumps(args)))
        assert r["ok"], r
        return r
    return call


def _demo_ops():
    src = open(os.path.join(WEB, "app.js"), encoding="utf-8").read()
    body = src[src.index("const OPS = ["):src.index("];", src.index("const OPS = ["))]
    return set(re.findall(r'\{ op: "(\w+)"', body))


def test_motorun_her_adimi_demoda_var():
    eksik = set(operations.REGISTRY) - _demo_ops()
    assert not eksik, f"Demoda formu olmayan adım: {sorted(eksik)} (web/app.js OPS)"


def _sayfalar(path):
    wb = openpyxl.load_workbook(path)
    return wb.sheetnames, wb


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_masaustu_ve_demo_ayni_ek_sayfalar(sf, tmp_path, lang):
    import sfweb
    sf("build_demo_flow", {"lang": lang})
    demo = sf("export", {"lang": lang})
    d_names, d_wb = _sayfalar(demo["path"])
    # Aynı oturum masaüstü yolundan (Session.export) yazılır.
    s: Session = sfweb._session
    path = str(tmp_path / f"masaustu_{lang}.xlsx")
    names = list(s.workflow.datasets)
    s.export(path, [(n, n) for n in names], lang=lang, translate=sfweb.dil.T if lang == "en" else None)
    m_names, m_wb = _sayfalar(path)
    notes, info = ("Warnings", "Report info") if lang == "en" else ("Uyarılar", "Rapor bilgisi")
    assert d_names == m_names, (d_names, m_names)
    assert d_names[-2:] == [notes, info]
    for ad in (notes, info):
        d_basliklar = [c.value for c in d_wb[ad][1]]
        assert d_basliklar == [c.value for c in m_wb[ad][1]]
    # Uyarılar sayfası ikisinde de bütün adım uyarılarını taşır (eşleşmeyen kimlikler dahil).
    d_uyari = {r[2] for r in d_wb[notes].iter_rows(min_row=2, values_only=True)}
    m_uyari = {r[2] for r in m_wb[notes].iter_rows(min_row=2, values_only=True)}
    assert d_uyari == m_uyari and len(d_uyari) >= 2


def test_sablonlu_raporda_ek_sayfalar_varsayilan_kapali(tmp_path):
    import pandas as pd
    tpl = tmp_path / "sablon.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Kapak"
    wb.save(tpl)
    s = Session()
    s.add_source("Veri", pd.DataFrame({"A": [1, 2]}), kind="paste")
    s.set_run_settings({"template": {"path": str(tpl)}})
    out = tmp_path / "o.xlsx"
    s.export(str(out), [("Veri", "Veri")])
    assert openpyxl.load_workbook(out).sheetnames == ["Kapak", "Veri"]
    s.set_run_settings({"template": {"path": str(tpl)}, "notes_sheet": True})
    s.export(str(out), [("Veri", "Veri")])
    assert openpyxl.load_workbook(out).sheetnames == ["Kapak", "Veri", "Rapor bilgisi"]


def test_demoda_excel_formulu_ve_donem_filtresi(sf):
    """Masaüstündeki iki 'bağlam isteyen' adım demoda da çalışır: Excel formülü şablonu ve dönem."""
    sf("load_sample")
    t = sf("excel_template", {"dataset": "Vardiya verisi", "formula": "=D2*2"})
    assert "{" in t["template"]
    sf("add_step", {"dataset": "Vardiya verisi", "op": "excel_formula",
                    "params": {"name": "Çift", "template": t["template"], "excel": "=D2*2"}})
    st = sf("state", {"dataset": "Vardiya verisi"})
    assert st["steps"][-1]["op"] == "excel_formula" and not st["steps"][-1].get("error")
    p = sf("set_period", {"date": "2026-11-02", "shift": None})
    assert "02.11.2026" in p["period"]
    sf("add_step", {"dataset": "Vardiya verisi", "op": "period_filter", "params": {"column": "Tarih", "scope": "day"}})
    st = sf("state", {"dataset": "Vardiya verisi"})
    assert st["period"].startswith("02.11.2026") and not st["steps"][-1].get("error"), st["steps"][-1]
    ex = sf("export", {"datasets": ["Vardiya verisi"]})
    ws = openpyxl.load_workbook(ex["path"])["Vardiya verisi"]
    hdr = [c.value for c in ws[1]]
    col = hdr.index("Çift") + 1
    assert str(ws.cell(row=2, column=col).value).startswith("=")  # Excel'de formül olarak
