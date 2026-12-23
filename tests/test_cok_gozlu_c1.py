"""Çok gözlü tarama (15 Aralık 2026), ciddiyet 1 toplu düzeltmelerin korumaları: motor ve demo köprüsü.

Her test düzeltme olmadan düşer; adındaki ya da belgesindeki M numarası inceleme bulgusudur.
Tarayıcıdaki davranışlar `test_web_ciddiyet1.py`'de (Playwright).
"""
import json
import os
import re
import sys

import pandas as pd
import pytest

from openpyxl import load_workbook

from shiftflow.engine import ShiftFlowError
from shiftflow.engine import expression
from shiftflow.engine.io import read_csv
from shiftflow.engine.workflow import Workflow, WorkflowError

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
def test_formulde_virgul_ipucu_ve_yuzde_isleci():
    """M23: 'ROUND(x, 1)' hatası ne yapılacağını söyler (';'). M74: '%' Excel'deki gibi çalışır (10% = 0,1)."""
    import pandas as pd
    with pytest.raises(ShiftFlowError) as e:
        expression.tokenize("ROUND([Toplanan Adet]/3, 1)")
    assert "virgülle değil ';' ile ayırın" in e.value.message
    df = pd.DataFrame({"Adet": [200.0, 50.0], "Oran": [10.0, 25.0]})
    def ev(f):
        return expression.evaluate(f, df)[0].tolist()
    assert ev("[Adet]*10%") == [20.0, 5.0]
    assert ev("[Adet]*[Oran]%") == [20.0, 12.5]
    assert ev("-50%+1") == [0.5, 0.5]
    assert ev("2^200%") == [4.0, 4.0]  # % önce: 200% = 2
    assert expression.format_formula("[Adet]*10%-1") == "[Adet] * 10% - 1"


def test_ingilizce_ornek_akis_ingilizce_fonksiyon_adlari(sf):
    """M49: İngilizce demoda örnek akış ROUND ile kurulur (yardım ROUND diyor); sonuç Türkçe akışla aynı."""
    sf("build_demo_flow", {"lang": "en"})
    en = sf("state", {"dataset": "Shift data"})
    assert "ROUND(" in en["steps"][3]["label"] and "YUVARLA" not in en["steps"][3]["label"]
    sf("build_demo_flow")
    tr = sf("state", {"dataset": "Vardiya verisi"})
    assert "YUVARLA(" in tr["steps"][3]["label"]
    # Örnek İngilizcede İngilizce adlarla gelir (23 Aralık 2026); sayılar iki dilde aynı
    sayi = lambda rows: [[v for v in r if isinstance(v, (int, float))] for r in rows]
    assert sayi(en["preview"]["rows"]) == sayi(tr["preview"]["rows"]) and len(tr["preview"]["rows"]) > 10
    from shiftflow.ui import dil
    dil.set_language("en")
    etiket = dil.T
    metin = json.dumps([en["preview"]["columns"], en["preview"]["rows"], [etiket(x["label"]) for x in en["steps"]], [x["name"] for x in en["datasets"]]], ensure_ascii=False)
    assert not re.search("[çğışöüÇĞİŞÖÜ]|Toplama|Paketleme|Sabah|Vardiya", metin), re.search(".{20}[çğışöüÇĞİŞÖÜ].{20}", metin)


def test_ingilizce_excel_ve_akis_sistem_etiketleri(sf, tmp_path):
    """M31: İngilizce dışa aktarmada Toplam/Genel Toplam/Uyarılar ve dosya adları İngilizce."""
    sf("build_demo_flow", {"lang": "en"})
    r = sf("export", {"lang": "en"})
    assert r["ok"] and r["file"].startswith("ShiftFlow_report")
    wb = load_workbook(r["path"])
    assert "Warnings" in wb.sheetnames and "Uyarılar" not in wb.sheetnames
    assert [c.value for c in wb["Warnings"][1]] == ["Dataset", "Step", "Warning"]
    assert any(row[1] == "start" or str(row[1]).startswith("step ") for row in wb["Warnings"].iter_rows(min_row=2, values_only=True))
    pivot = list(wb["Zone summary"].values)
    assert pivot[0][-1] == "Grand Total" and pivot[-1][0] == "Grand Total"
    kaynak = list(wb["Shift data"].values)
    assert kaynak[-1][0] == "Total"
    tr = sf("export", {"lang": "tr"})
    wb = load_workbook(tr["path"])
    assert "Uyarılar" in wb.sheetnames and list(wb["Zone summary"].values)[-1][0] == "Genel Toplam"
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


# ---------------------------------------------------------------- Metinler ve iletiler
def test_bos_ve_yalniz_baslikli_dosya_aciklanir(sf, tmp_path):
    """M5: boş CSV 'Yapıştırılan içerik boş' değil 'Dosya boş'; yalnız başlıklı dosya kaynak adımında uyarır."""
    bos = tmp_path / "empty.csv"
    bos.write_text("", encoding="utf-8")
    r = sf("load_file", {"path": str(bos), "name": "empty"})
    assert not r["ok"] and r["error"].startswith("Dosya boş: 'empty.csv'") and "Yapıştırılan" not in r["error"]
    bas = tmp_path / "headeronly.csv"
    bas.write_text("Tarih;Adet;Bölge\n", encoding="utf-8")
    assert sf("load_file", {"path": str(bas), "name": "headeronly"})["ok"]
    st = sf("state", {"dataset": "headeronly"})
    assert any("0 veri satırı" in w for w in st["steps"][0]["warnings"]), st["steps"][0]


def test_hoyrat_dosyalar(sf, tmp_path):
    """Hoyrat testi (Aralık 2026): program dosyası tablo sanılmaz, Excel'in Unicode metni okunur, aşırı iç içe akış ham hata vermez."""
    p = tmp_path / "program.csv"
    p.write_bytes(b"MZ\x90\x00\xff\xfe" * 500)
    r = sf("load_file", {"path": str(p), "name": "program"})
    assert not r["ok"] and r["error"].startswith("Dosya okunamadı: 'program.csv'"), r
    u = tmp_path / "unicode.csv"
    u.write_bytes("Şehir\tTutar\nIğdır\t5\n".encode("utf-16"))
    assert list(read_csv(str(u)).columns) == ["Şehir", "Tutar"]
    with pytest.raises(WorkflowError, match="geçersiz JSON"):
        Workflow.from_json("[" * 200_000 + "]" * 200_000)


def test_eslestir_tekrar_eden_anahtar_ozgun_yazilisla(sf):
    """M46: 'birden çok kez geçiyor (örn. P004)': karşılaştırma için küçültülmüş 'p004' değil."""
    df = pd.DataFrame({"Personel ID": ["P004", "P001"], "n": [1, 2]})
    ref = pd.DataFrame({"Personel ID": ["P004", "P004 ", "P001"], "Ad": ["a", "b", "c"]})
    r = _run("lookup", [df, ref], {"table": "R", "keys": [["Personel ID", "Personel ID"]], "columns": [{"column": "Ad"}]})
    assert any("(örn. P004)" in w for w in r.warnings), r.warnings


def test_adim_silme_ve_formul_hatasi_baglamina_gore_anlatilir(sf):
    """M65: düzenlemede 'Rapor biçimi değişmiş olabilir… yeni dosyada' denmez, adım açıklaması iki kez yazılmaz."""
    sf("build_demo_flow")
    r = sf("delete_step", {"dataset": "Vardiya verisi", "index": 1})
    assert not r["ok"] and "Rapor biçimi" not in r["error"]
    assert r["error"].count("Grupla:") == 0 and "'Ad Soyad', 'Ekip' sütunlarını kullanıyor" in r["error"]
    r = sf("move_step", {"dataset": "Vardiya verisi", "index": 2, "delta": 2})
    assert not r["ok"] and "Rapor biçimi" not in r["error"] and "sütunu üreten adım bundan sonra" in r["error"]
    r = sf("add_step", {"dataset": "Vardiya verisi", "op": "calc", "params": {"name": "x", "formula": "[toplanan adet]*2"}})
    assert not r["ok"] and r["error"] == "Sütun bulunamadı (7. adım): 'toplanan adet'. Bunu mu demek istediniz: 'Toplanan Adet'?"


def test_yazim_duzeltme_adimin_yerini_soyler(sf):
    """M71: 'Düzelt' adımın hangi veri kümesine kaçıncı adım olarak eklendiğini döner."""
    sf("build_demo_flow")
    r = sf("fix_variants", {"dataset": "Bölge özeti", "index": -1, "columns": ["Bölge"]})
    assert r["ok"] and (r["dataset"], r["step"], r["merged"]) == ("Vardiya verisi", 7, False)
    st = sf("state", {"dataset": "Vardiya verisi"})
    assert st["steps"][7]["op"] == "unify"


def test_ornek_gun_bastan_yazilir_ve_kendi_dosyaya_dokunmaz(sf, tmp_path):
    """M52, M53: örnek verinin vardiya günü baştan bilinir. M34: kişinin dosyası bağlanınca 'ertesi gün' onu
    örnek veriyle ezmez. M51: önceki güne dönülebilir, ilk günden geriye gidilmez."""
    sf("build_demo_flow")
    assert sf("state", {"dataset": "Bölge özeti"})["sample_day"] == "02.11.2026"
    r = sf("next_day")
    assert r["date"] == "03.11.2026" and r["changed"] == ["Vardiya verisi", "Personel listesi"]
    assert sf("next_day", {"delta": -1})["date"] == "02.11.2026"
    assert not sf("next_day", {"delta": -1})["ok"]
    p = tmp_path / "personel.csv"
    p.write_text("Personel ID;Ad Soyad;Ekip\nP001;Deneme Kişi;Toplama 1\n", encoding="utf-8")
    assert sf("bind_file", {"source": "Personel listesi", "path": str(p)})["ok"]
    assert sf("next_day")["changed"] == ["Vardiya verisi"]  # kişinin listesi yerinde
    st = sf("state", {"dataset": "Personel listesi"})
    assert st["preview"]["rows"] == [["P001", "Deneme Kişi", "Toplama 1"]]
    sf("reset")
    sf("load_sample")
    v = tmp_path / "vardiya.csv"
    v.write_text("Tarih;Vardiya;Personel ID;Bölge;Sipariş No;Toplanan Adet;Hatalı Adet;Süre (dk)\n"
                 "09.11.2026 08:00;Sabah;P001;A Blok;SP-1;10;0;5\n", encoding="utf-8")
    assert sf("bind_file", {"source": "Vardiya verisi", "path": str(v)})["ok"]
    assert sf("state", {})["sample_day"] is None
    r = sf("next_day")
    assert not r["ok"] and "örnek veri" in r["error"]


# ---------------------------------------------------------------- Formların motor tarafı
def test_ters_aralik_formul_esittiri_ve_sayi_olmayan_deger_iletisi(sf):
    """M75: en az > en çok reddedilir. M80: baştaki '=' etikette '= =' yazmaz. M45: ileti 'Adet'in satır
    sayısı olduğunu söyler. M67: aynı adlı (harf/boşluk farkıyla) özet reddedilir."""
    from shiftflow.engine import operations as ops
    df = pd.DataFrame({"Süre (dk)": [5, 20], "Tarih": ["a", "b"]})
    with pytest.raises(ShiftFlowError, match="aralığı ters"):
        _run("validate", df, {"checks": [{"check": "range", "column": "Süre (dk)", "min": "10", "max": "5"}]})
    assert ops.get("calc").describe({"name": "C19", "formula": "=YUVARLA([A];0)"}) == "Hesapla: C19 = YUVARLA([A];0)"
    with pytest.raises(ShiftFlowError) as e:
        _run("pivot", df, {"rows": ["Süre (dk)"], "values": [{"column": "Tarih", "func": "sum"}]})
    assert "'Adet' (satır sayısı)" in e.value.message
    sf("build_demo_flow")
    r = sf("add_derived", {"name": "bölge özeti ", "op": "group", "inputs": ["Vardiya verisi"],
                           "params": {"by": ["Bölge"], "values": [{"column": "Toplanan Adet", "func": "sum"}]}})
    assert not r["ok"] and "'Bölge özeti' adlı bir veri kümesi zaten var" in r["error"]
    assert "Bölge özeti 2" not in [d["name"] for d in sf("state", {})["datasets"]]


# ---------------------------------------------------------------- Excel biçimi
def test_excel_kontroller_donem_ve_dosya_adi(sf):
    """M15: aralık dışı hücre Excel'de kırmızı (koşullu biçim), bütün adım uyarıları 'Uyarılar'da, 'Rapor bilgisi'
    sayfasında kaynak, veri dönemi, adımlar ve aralık dışı satırın Excel satır numarası (M70: 175. önizleme satırı =
    Excel 176). M16: dosya adında verinin günü, alt bilgide dönem. M40: personel listesine boş Toplam satırı yazılmaz."""
    sf("build_demo_flow")
    r = sf("export")
    assert r["file"] == "ShiftFlow_rapor_2026-11-02.xlsx"
    sf("next_day")
    assert sf("export")["file"] == "ShiftFlow_rapor_2026-11-03.xlsx"
    sf("next_day", {"delta": -1})
    wb = load_workbook(sf("export")["path"])
    ws = wb["Vardiya verisi"]
    head = [c.value for c in ws[1]]
    harf = ws.cell(row=1, column=head.index("Hata %") + 1).column_letter
    kurallar = [(str(rng.sqref), [x.operator for x in rules]) for rng, rules in ws.conditional_formatting._cf_rules.items()]
    assert any(rng.startswith(f"{harf}2:") and {"lessThan", "greaterThan"} <= set(ops) for rng, ops in kurallar), kurallar
    assert ws.oddFooter.left.text.startswith("Veri dönemi: 02.11.2026")
    uyarilar = [row[2] for row in wb["Uyarılar"].iter_rows(min_row=2, values_only=True)]
    assert any("arama tablosunda yok" in u for u in uyarilar) and any("Hata %" in u for u in uyarilar)
    bilgi = list(wb["Rapor bilgisi"].iter_rows(min_row=2, values_only=True))
    assert ("Veri dönemi", "Vardiya verisi", "02.11.2026 07:06 – 03.11.2026 06:50") in bilgi
    assert any(b[0] == "Adım" and b[2].startswith("Eşleştir:") and "1 uyarı" in b[2] for b in bilgi)
    satir = next(b[2] for b in bilgi if b[0] == "Doğrulama")
    assert satir.endswith("Excel satırı 176")
    assert ws.cell(row=176, column=head.index("Hata %") + 1).value > 10
    assert list(wb["Personel listesi"].values)[-1][0] != "Toplam"


def test_ondalik_sayisi_veriden_ortalama_en_cok_iki(sf, tmp_path):
    """M77: YUVARLA(…;3) Excel'de 3 ondalık (#,##0.000) ve önizlemede 3 ondalık; yuvarlanmamış ortalama 2."""
    from shiftflow.engine import excel_out
    assert excel_out.number_format(pd.Series([0.409, 4.752, 1.0])) == "#,##0.000"
    assert excel_out.number_format(pd.Series([122.7, 98.0])) == "#,##0.0"
    assert excel_out.number_format(pd.Series([120.4625, 128.7428571428572], name="Ort. Adet/Saat")) == "#,##0.00"
    assert excel_out.number_format(pd.Series([1 / 3, 2 / 3])) == "#,##0.00"
    sf("load_sample")
    sf("add_step", {"dataset": "Vardiya verisi", "op": "calc",
                    "params": {"name": "Kg/Adet", "formula": "YUVARLA([Süre (dk)]/[Toplanan Adet];3)"}})
    st = sf("state", {"dataset": "Vardiya verisi"})
    assert next(c for c in st["preview"]["columns"] if c["name"] == "Kg/Adet")["decimals"] == 3
    ws = load_workbook(sf("export")["path"])["Vardiya verisi"]
    j = [c.value for c in ws[1]].index("Kg/Adet") + 1
    assert ws.cell(row=2, column=j).number_format == "#,##0.000"
