"""Çok gözlü tarama (15 Aralık 2026) bulgularının korumaları.

Her test düzeltme olmadan düşer; başlıktaki M numarası inceleme bulgusudur.
"""
import pandas as pd

from shiftflow.engine import io as sio
from shiftflow.engine import operations as ops


def run(key, dfs, params):
    if not isinstance(dfs, list):
        dfs = [dfs]
    return ops.get(key).run(dfs, params, "test")


# ---------------------------------------------------------------- M3 + M18
def test_iso_tarih_metni_yil_ay_gun_okunur(tmp_path):
    """M3: '2026-11-02 09:15' 11 Şubat değil 2 Kasım; gg.aa.yyyy de doğru kalır."""
    p = tmp_path / "wms.csv"
    p.write_text("Tarih;Adet\n02.11.2026 08:00;5\n2026-11-02 09:15;7\n03.11.2026 10:00;3\n", encoding="utf-8")
    df = sio.read_csv(str(p))
    assert pd.api.types.is_datetime64_any_dtype(df["Tarih"])
    assert df["Tarih"].tolist() == [pd.Timestamp("2026-11-02 08:00"), pd.Timestamp("2026-11-02 09:15"),
                                    pd.Timestamp("2026-11-03 10:00")]
    yalniz_iso = sio.parse_text_table("Tarih\n2026-11-02\n2026-11-12\n")
    assert yalniz_iso["Tarih"].tolist() == [pd.Timestamp("2026-11-02"), pd.Timestamp("2026-11-12")]


def test_filtre_iso_tarih_degeri_yil_ay_gun(picking):
    """M18: filtre değeri '2026-11-02' 11 Şubat değil 2 Kasım; '02.11.2026' ile aynı sonuç."""
    tr = run("filter", picking, {"conditions": [{"column": "Tarih", "op": "ge", "value": "02.11.2026"}]})
    iso = run("filter", picking, {"conditions": [{"column": "Tarih", "op": "ge", "value": "2026-11-02"}]})
    assert len(iso.df) == len(tr.df) == 4


def test_tip_degistir_iso_tarih():
    df = pd.DataFrame({"T": ["2026-11-02", "03.11.2026"]})
    r = run("convert", df, {"column": "T", "to": "date"})
    assert r.df["T"].tolist() == [pd.Timestamp("2026-11-02"), pd.Timestamp("2026-11-03")]


# ---------------------------------------------------------------- M11
def test_toplam_satiri_birim_basina_oranlari_toplamaz(tmp_path):
    """M11: 'Adet/Saat', 'Kg/Adet' gibi birim başına oranlar 'Hata %' gibi toplanmaz."""
    from openpyxl import load_workbook

    from shiftflow.engine.session import Session

    df = pd.DataFrame({"Ad": ["a", "b"], "Toplanan Adet": [40, 60], "Adet/Saat": [90.5, 110.0],
                       "Kg/Adet": [1.2, 0.8], "Saat başına adet": [3.0, 4.0], "Hata %": [1.5, 2.0]})
    s = Session()
    s.add_source("T", df)
    p = tmp_path / "o.xlsx"
    s.export(str(p), [("T", "S", {"totals": True})])
    ws = load_workbook(p)["S"]
    assert [c.value for c in ws[4]] == ["Toplam", "=SUBTOTAL(109,B2:B3)", None, None, None, None]


# ---------------------------------------------------------------- M38
def test_adim_kapatilinca_bagli_ozet_eski_sonucu_gostermez():
    """M38: üst adım kapatılınca ona bağlı özet yeniden hesaplanır; eski (önbellekteki) sonuç kalmaz.

    Kapatma özeti bozuyorsa (gruplanan sütun kalkıyor) değişiklik, adım silmedeki gibi
    açık iletiyle reddedilir; adım açık ve özet tutarlı kalır.
    """
    import pytest

    from shiftflow.engine.errors import ShiftFlowError
    from shiftflow.engine.session import Session

    s = Session()
    s.add_source("Veri", pd.DataFrame({"ID": ["P1", "P2", "P1"], "Adet": [5, 7, 3]}))
    s.add_source("Liste", pd.DataFrame({"ID": ["P1", "P2"], "Ad": ["Ayşe", "Mehmet"]}))
    s.add_step("Veri", "filter", {"conditions": [{"column": "Adet", "op": "gt", "value": "4"}]})
    s.add_step("Veri", "lookup", {"table": "Liste", "keys": [["ID", "ID"]],
                                  "columns": [{"column": "Ad", "as": "Ad"}], "on_duplicate": "first"})
    s.add_derived("Özet", "group", ["Veri"], {"by": ["Ad"], "values": [{"column": "Adet", "func": "sum"}]})
    assert s.result("Özet").set_index("Ad").iloc[:, 0].to_dict() == {"Ayşe": 5, "Mehmet": 7}

    s.set_step_enabled("Veri", 0, False)  # filtre kapalı: Ayşe'nin 3'lük satırı da girer
    assert s.result("Özet").set_index("Ad").iloc[:, 0].to_dict() == {"Ayşe": 8, "Mehmet": 7}

    with pytest.raises(ShiftFlowError, match="Özet"):
        s.set_step_enabled("Veri", 1, False)  # Eşleştir kapanırsa 'Ad' kalkar
    assert s.workflow.dataset("Veri").steps[1].enabled
    assert s.result("Özet").set_index("Ad").iloc[:, 0].to_dict() == {"Ayşe": 8, "Mehmet": 7}


# ================================================================ ikinci tur (ciddiyet 2)
def _sample():
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web"))
    import sfweb
    return sfweb.sample_frames(0)[0]


# ---------------------------------------------------------------- M7
def test_wms_baslik_satirlari_atlanir_gercek_baslik_bulunur(tmp_path):
    """M7: üstte rapor başlığı ve boş satır olan WMS dosyasında gerçek başlık satırı bulunur."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["WMS Toplama Raporu - Depo İstanbul"])
    ws.append(["Oluşturma: 04.11.2026 06:10"])
    ws.append([])
    ws.append(["Tarih", "Vardiya", "Personel ID", "Adet"])
    ws.append(["02.11.2026 08:00", "Sabah", "P001", 5])
    ws.append(["02.11.2026 09:00", "Sabah", "P002", 7])
    p = tmp_path / "wms.xlsx"
    wb.save(p)
    df = sio.read_excel_find_header(str(p))
    assert list(df.columns) == ["Tarih", "Vardiya", "Personel ID", "Adet"]
    assert len(df) == 2 and pd.api.types.is_datetime64_any_dtype(df["Tarih"])
    assert "Başlık 4. satırda bulundu" in df.attrs["read_messages"][0]
    # Başlığı ilk satırda olan dosya olduğu gibi okunur
    normal = tmp_path / "n.xlsx"
    pd.DataFrame({"A": [1, 2], "B": ["x", "y"]}).to_excel(normal, index=False)
    assert list(sio.read_excel_find_header(str(normal)).columns) == ["A", "B"]


# ---------------------------------------------------------------- M8
def test_tarih_sutununda_tek_metin_hucre_sutunu_metne_cevirmez(tmp_path):
    """M8: tek okunamayan hücre bütün 'Tarih'i metne çevirmez; hücre satır numarasıyla bildirilir."""
    from shiftflow.engine.session import Session
    p = tmp_path / "k.csv"
    p.write_text("Tarih;Adet\n03.11.2026 07:05;1\n03.11.2026 08:00;2\n2026-11-03 23:30;3\n04.11.2026 02:00;4\n"
                 "04.11.2026 03:00;5\nbozuk değer;6\n", encoding="utf-8")
    df = sio.read_csv(str(p))
    assert pd.api.types.is_datetime64_any_dtype(df["Tarih"])
    assert df["Tarih"].isna().tolist() == [False] * 5 + [True]
    s = Session()
    s.add_source("K", df)
    w = s.step_statuses("K")[0].warnings
    assert w and "satır 6" in w[0] and "tarih olarak okunamadı" in w[0]
    # Çoğu metin olan sütun metin kalır
    notlar = sio.parse_text_table("Not\nx\ny\n03.11.2026\n")
    assert not pd.api.types.is_datetime64_any_dtype(notlar["Not"])


# ---------------------------------------------------------------- M12
def test_pivot_genel_toplam_satiri_otomatik_filtre_disinda(tmp_path):
    """M12: pivot sayfasında otomatik filtre 'Genel Toplam' satırını kapsamaz."""
    from openpyxl import load_workbook

    from shiftflow.engine import excel_out
    df = pd.DataFrame({"Bölge": ["A", "B", "Genel Toplam"], "Adet": [1, 2, 3]})
    p = tmp_path / "p.xlsx"
    excel_out.write_excel(str(p), [("Özet", df)])
    ws = load_workbook(p)["Özet"]
    assert ws.auto_filter.ref == "A1:B3"
    assert ws["A4"].value == "Genel Toplam" and ws["A4"].font.bold


# ---------------------------------------------------------------- M13 + M14
def _demo_pivot():
    from shiftflow.engine.session import Session
    s = Session()
    s.add_source("V", _sample())
    s.add_derived("Özet", "pivot", ["V"], {"rows": ["Bölge"], "columns": ["Vardiya"],
                                          "values": [{"column": "Toplanan Adet", "func": "sum"}], "totals": True})
    return s


def test_yazim_uyarisi_excel_uyarilar_sayfasina_yazilir(tmp_path):
    """M13: ekrandaki 'farklı yazılış' uyarısı Excel çıktısında da 'Uyarılar' sayfasında yer alır."""
    from openpyxl import load_workbook
    s = _demo_pivot()
    p = tmp_path / "o.xlsx"
    warnings = []
    s.export(str(p), [("Özet", "Özet")], warnings=warnings)
    wb = load_workbook(p)
    assert "Uyarılar" in wb.sheetnames
    rows = list(wb["Uyarılar"].values)
    assert rows[0] == ("Veri kümesi", "Adım", "Uyarı")
    assert rows[1][0] == "Özet" and "'A Blok', 'A Blok ', 'a blok'" in rows[1][2]
    assert any("Uyarılar" in w for w in warnings)


def test_bu_adim_icin_sorma_uyariyi_yok_sayildi_diye_tasir(tmp_path):
    """M14: 'Bu adım için sorma' uyarıyı gizler ama adım temiz görünmez; çıktıya 'yok sayıldı' yazılır."""
    from openpyxl import load_workbook
    s = _demo_pivot()
    s.ignore_variants("Özet", -1)
    st = s.step_statuses("Özet")[0]
    assert st.warnings == [] and st.variants == {}
    assert st.ignored and "yok sayıldı" in st.ignored[0] and "a blok" in st.ignored[0]
    p = tmp_path / "o.xlsx"
    s.export(str(p), [("Özet", "Özet")])
    rows = list(load_workbook(p)["Uyarılar"].values)
    assert "yok sayıldı" in rows[1][2]


# ---------------------------------------------------------------- M17
def test_tarih_saat_sutununda_esittir_gunun_tamamini_eslestirir():
    """M17: 'Tarih eşittir 03.11.2026' saatli sütunda o günün bütün kayıtlarını tutar ve bunu söyler."""
    df = _sample()
    gun = int((df["Tarih"].dt.normalize() == pd.Timestamp("2026-11-03")).sum())
    assert gun > 0
    for v in ("03.11.2026", "2026-11-03"):
        r = run("filter", df, {"conditions": [{"column": "Tarih", "op": "eq", "value": v}]})
        assert len(r.df) == gun
        assert any("günün tamamıyla" in m for m in r.messages)
    ne = run("filter", df, {"conditions": [{"column": "Tarih", "op": "ne", "value": "03.11.2026"}]})
    assert len(ne.df) == len(df) - gun
    # Saat yazılırsa tam an aranır
    an = df["Tarih"].iloc[0].strftime("%d.%m.%Y %H:%M")
    r = run("filter", df, {"conditions": [{"column": "Tarih", "op": "eq", "value": an}]})
    assert len(r.df) == int((df["Tarih"] == df["Tarih"].iloc[0]).sum())


# ---------------------------------------------------------------- M21
def test_filtre_esittir_ve_eslestir_ayni_metin_kurali():
    """M21: Filtre 'eşittir' Eşleştir ile aynı kural: harf ve baştaki/sondaki boşluk fark etmez."""
    df = pd.DataFrame({"Bölge": ["A Blok", "A Blok ", "a blok", " A BLOK", "B Blok"], "n": range(5)})
    r = run("filter", df, {"conditions": [{"column": "Bölge", "op": "eq", "value": "A Blok"}]})
    assert r.df["n"].tolist() == [0, 1, 2, 3]
    r = run("filter", df, {"conditions": [{"column": "Bölge", "op": "ne", "value": "a blok "}]})
    assert r.df["n"].tolist() == [4]
    ref = pd.DataFrame({"Bölge": ["a blok"], "Kat": [1]})
    lk = run("lookup", [df, ref], {"table": "R", "keys": [["Bölge", "Bölge"]], "columns": [{"column": "Kat"}]})
    assert lk.df["Kat"].notna().tolist() == [True, True, True, True, False]
