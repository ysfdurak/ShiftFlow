"""Tarayıcı demosu: kendi dosyasıyla ilk rapor tek düğme (portföy denetimi SHI-05, 24 Aralık 2026).

Dosya yükle → adım ekle → adım seç → form doldur → Excel'e aktar en az beş işlemdi. Toplamlar dosyadan ayrıca hesaplanır."""
import json
import os
import random
import sys

import openpyxl
import pytest

from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres  # noqa: F401 - pytest fikstürü

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web"))


@pytest.fixture()
def web(tmp_path, monkeypatch):
    import sfweb
    monkeypatch.setattr(sfweb, "WORK_DIR", str(tmp_path / "cikti"))

    def cagir(ad, **a):
        r = json.loads(sfweb.dispatch(ad, json.dumps(a)))
        assert r["ok"], r
        return r
    cagir("meta", lang="tr")
    cagir("reset")
    yield cagir
    cagir("meta", lang="tr")
    cagir("reset")


def _satis(yol, n=1200, tekrar=7, no=True, toplam=False):
    """Depo, müşteri, birim fiyat, oran ve tutar; istenirse birebir tekrar eden satırlar ve dipte toplam."""
    rnd, satir = random.Random(5), []
    for i in range(n):
        adet, fiyat = rnd.randint(1, 40), rnd.randint(50, 900)
        satir.append([*([f"F{i:05d}"] if no else []), rnd.choice(["Tuzla", "Gebze", "Sincan"]), rnd.choice(["Ali", "Can", "Ece", "Su"]), adet, fiyat,
                      rnd.randint(1, 20), adet * fiyat])
    tek = list(satir)
    satir += [list(s) for s in rnd.sample(satir, tekrar)]
    wb = openpyxl.Workbook()
    wb.active.append([*(["Fatura No"] if no else []), "Depo", "Satış Temsilcisi", "Adet", "Birim Fiyat", "İskonto %", "Tutar"])
    for s in satir + ([["TOPLAM", *[None] * (len(satir[0]) - 2), sum(s[-1] for s in satir)]] if toplam else []):
        wb.active.append(s)
    wb.save(yol)
    k = 1 if no else 0
    hesap = lambda ss: {d: sum(s[-1] for s in ss if s[k] == d) for d in ("Tuzla", "Gebze", "Sincan")}  # noqa: E731
    return hesap(tek), hesap(satir)


def test_oneri_sutunlari_ve_toplami(web, tmp_path):
    tekil, _ = _satis(tmp_path / "satis.xlsx")
    ad = web("load_file", path=str(tmp_path / "satis.xlsx"))["focus"]
    s = web("suggest", dataset=ad)["suggestion"]
    assert (s["by"], s["value"], s["dup"], s["ids"]) == ("Depo", "Tutar", 7, True)
    r = web("apply_suggestion", dataset=ad)
    st = web("state", dataset=r["focus"])
    assert not r["ask"] and [c["name"] for c in st["preview"]["columns"]] == ["Depo", "Toplam Tutar"]
    assert {x[0]: x[1] for x in st["preview"]["rows"]} == tekil
    assert [x[1] for x in st["preview"]["rows"]] == sorted(tekil.values(), reverse=True)
    assert web("suggest", dataset=ad)["suggestion"] is None, "kurulduktan sonra yeniden önerilmez"
    web("undo")   # tek geri al hepsini alır
    st = web("state", dataset=ad)
    assert [d["name"] for d in st["datasets"]] == [ad] and len(st["steps"]) == 1


def test_kayit_numarasi_yoksa_ayni_satir_atilmaz(web, tmp_path):
    _, hepsi = _satis(tmp_path / "s.xlsx", no=False)
    ad = web("load_file", path=str(tmp_path / "s.xlsx"))["focus"]
    s = web("suggest", dataset=ad)["suggestion"]
    assert s["dup"] >= 7 and s["ids"] is False
    r = web("apply_suggestion", dataset=ad)
    assert {x[0]: x[1] for x in web("state", dataset=r["focus"])["preview"]["rows"]} == hepsi


def test_toplam_satiri_iki_kez_sayilmaz(web, tmp_path):
    tekil, _ = _satis(tmp_path / "t.xlsx", no=False, tekrar=0, toplam=True)
    ad = web("load_file", path=str(tmp_path / "t.xlsx"))["focus"]
    assert web("suggest", dataset=ad)["suggestion"]["totals"]
    r = web("apply_suggestion", dataset=ad)
    assert {x[0]: x[1] for x in web("state", dataset=r["focus"])["preview"]["rows"]} == tekil


@pytest.mark.parametrize("satirlar", [
    ["Not", *[f"serbest metin {i}" for i in range(40)]],                       # kategori yok
    ["Depo;Tutar", "A;1", "B;2"],                                             # çok az satır
    ["Tarih;Tutar", *[f"{i % 28 + 1:02d}.01.2026;{i}" for i in range(60)]],     # yalnız tarih ve sayı
])
def test_emin_olunamayan_dosyada_oneri_yok(web, tmp_path, satirlar):
    (tmp_path / "x.csv").write_text("\n".join(satirlar), encoding="utf-8")
    ad = web("load_file", path=str(tmp_path / "x.csv"))["focus"]
    assert web("suggest", dataset=ad)["suggestion"] is None


def test_olcu_yoksa_satir_sayilir_sira_no_ve_oran_toplanmaz(web, tmp_path):
    (tmp_path / "k.csv").write_text("Sıra;Kategori;Oran %\n" + "\n".join(f"{i};{'ABC'[i % 3]};{i % 9}" for i in range(1, 61)), encoding="utf-8")
    ad = web("load_file", path=str(tmp_path / "k.csv"))["focus"]
    s = web("suggest", dataset=ad)["suggestion"]
    assert s["by"] == "Kategori" and s["value"] is None
    r = web("apply_suggestion", dataset=ad, lang="en")
    st = web("state", dataset=r["focus"])
    assert [c["name"] for c in st["preview"]["columns"]] == ["Kategori", "Rows"] and [x[1] for x in st["preview"]["rows"]] == [20, 20, 20]


def test_yazim_farki_varsa_excel_kendiliginden_inmez(web, tmp_path):
    (tmp_path / "y.csv").write_text("Şehir;Tutar\n" + "\n".join(f"{['İzmir', 'izmir ', 'Ankara'][i % 3]};{i}" for i in range(30)), encoding="utf-8")
    ad = web("load_file", path=str(tmp_path / "y.csv"))["focus"]
    assert web("apply_suggestion", dataset=ad)["ask"] is True


@pytest.mark.parametrize("dil,dugme,sutun", [("tr", "Kur ve Excel'e aktar", "Toplam Tutar"), ("en", "Build and export to Excel", "Total Tutar")])
def test_ekranda_iki_islemde_excel(tarayici, adres, tmp_path, dil, dugme, sutun):  # noqa: F811
    tekil, _ = _satis(tmp_path / "satis.xlsx")
    pg = tarayici.new_page(viewport={"width": 1350, "height": 900}, accept_downloads=True)
    pg.goto(f"{adres}?dev=1&lang={dil}")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    assert all(".xls," in f"{e.get_attribute('accept')}," for e in (pg.locator("#file"), pg.locator("#file2"), pg.locator("#bindfile")))
    pg.set_input_files("#file", str(tmp_path / "satis.xlsx"))          # 1. işlem
    with pg.expect_download() as d:
        pg.click(f"button:has-text(\"{dugme}\")")                      # 2. işlem
    d.value.save_as(tmp_path / "rapor.xlsx")
    wb = openpyxl.load_workbook(tmp_path / "rapor.xlsx", data_only=False)
    ws = next(w for w in wb if any(c.value == sutun for r in w.iter_rows(max_row=5) for c in r))
    assert {r[0]: r[1] for r in ws.iter_rows(values_only=True) if r[0] in tekil} == tekil
    if dil == "en":
        assert "Hazır rapor" not in pg.inner_text("body")
    pg.close()
