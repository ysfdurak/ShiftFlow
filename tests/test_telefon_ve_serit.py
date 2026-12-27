"""Kapanış yarışı (27 Aralık 2026): telefonun yazım farkı süzgeçte sessiz kalmaz, eski akışın şeridi yalnız sonuç değişecekse çıkar."""
import json

import pandas as pd
import pytest

from shiftflow.engine import Session, operations as ops

TEL = ["0532 519 94 87", "+90 533 111 22 33", "0212 7654321", "0532 519 94 88"]


def _sutun(degerler, ad="Tel"):
    return pd.DataFrame({ad: degerler, "Ad": [f"K{i}" for i in range(len(degerler))]})


def _suz(df, op, deger, sutun="Tel"):
    r = ops.REGISTRY["filter"].run([df], {"conditions": [{"column": sutun, "op": op, "value": deger}]}, "Filtre")
    return r.df["Ad"].tolist(), r


@pytest.mark.parametrize("deger", ["0532 519 94 87", "05325199487", "5325199487", "+90 532 519 94 87", "0 (532) 519-94-87"])
def test_telefon_suzgeci_yazim_farkina_bakmaz(deger):
    df = _sutun(TEL)
    assert _suz(df, "eq", deger)[0] == ["K0"]
    adlar, r = _suz(df, "ne", deger)
    assert adlar == ["K1", "K2", "K3"] and not r.warnings
    assert _suz(df, "in_list", [deger])[0] == ["K0"]


@pytest.mark.parametrize("op, deger, beklenen", [
    ("contains", "5199487", ["K0"]), ("contains", "0532 5199", ["K0", "K3"]), ("startswith", "0532519", ["K0", "K3"]),
    ("startswith", "532", ["K0", "K3"]), ("startswith", "+90533", ["K1"]), ("endswith", "9487", ["K0"]),
    ("not_contains", "5199487", ["K1", "K2", "K3"]), ("contains", "94 88", ["K3"]), ("contains", "abc", [])])
def test_telefonda_icinde_gecen(op, deger, beklenen):
    assert _suz(_sutun(TEL), op, deger)[0] == beklenen


def test_kod_sutununda_sifir_ve_bosluk_esitlenmez():
    df = _sutun(["007", "7", "0 07", "A-1"], "Kod")
    assert _suz(df, "eq", "007", "Kod")[0] == ["K0"] and _suz(df, "eq", "7", "Kod")[0] == ["K1"]
    assert _suz(df, "in_list", ["7"], "Kod")[0] == ["K1"] and _suz(df, "contains", "07", "Kod")[0] == ["K0", "K2"]
    # Telefon gibi 11 haneli ama bitişik ve adı söylemeyen sütun koddur
    df = _sutun(["05325199487", "05331112233"], "Parça")
    assert _suz(df, "eq", "5325199487", "Parça")[0] == []
    assert _suz(_sutun(["05325199487", "05331112233"], "Cep"), "eq", "5325199487", "Cep")[0] == ["K0"]


def test_degeri_hic_gecmeyen_esit_degil_soylenir():
    df = _sutun(["05325199487", "05331112233"], "Parça")
    adlar, r = _suz(df, "ne", "5325199487", "Parça")
    assert adlar == ["K0", "K1"] and r.warnings == ["1 satırda aynı numara başka yazılmış: 05325199487"]
    assert _suz(df, "ne", "5325199480", "Parça")[1].warnings == ["'Parça' sütununda '5325199480' hiç geçmiyor; bu koşul satır elemedi."]
    assert not _suz(df, "ne", "05325199487", "Parça")[1].warnings
    r = _suz(df, "in_list", ["05325199487", "5331112233"], "Parça")[1]
    assert r.warnings == ["1 satırda aynı numara başka yazılmış: 05331112233"]
    r = _suz(df, "in_list", ["05325199487", "5331112230"], "Parça")[1]
    assert r.warnings == ["'Parça' sütununda listedeki 1 değer hiç geçmiyor (örn. 5331112230)."]
    r = ops.REGISTRY["conditional"].run([df], {"name": "X", "conditions": [{"column": "Parça", "op": "eq", "value": "5325199480"}],
                                               "then": '"E"', "else": '"H"'}, "Koşullu")
    assert r.warnings == ["'Parça' sütununda '5325199480' hiç geçmiyor; koşul hiçbir satırda tutmadı."]


def test_telefon_kosullu_sutunda_formulde_ve_eslestirmede():
    df = _sutun(TEL)
    r = ops.REGISTRY["conditional"].run([df], {"name": "X", "conditions": [{"column": "Tel", "op": "eq", "value": "5325199487"}],
                                               "then": '"E"', "else": '"H"'}, "Koşullu")
    assert r.df["X"].tolist() == ["E", "H", "H", "H"] and not r.warnings
    calc = lambda f, t: ops.REGISTRY["calc"].run([df, t], {"name": "X", "formula": f}, "Hesapla").df["X"].tolist()  # noqa: E731
    metinli = _sutun([*TEL, "yok"])
    calc2 = ops.REGISTRY["calc"].run([metinli], {"name": "X", "formula": 'EĞER([Tel] = "5325199487"; 1; 0)'}, "Hesapla").df["X"].tolist()
    assert calc2 == [1, 0, 0, 0, 0]
    # Öteki tabloda bitişik, sıfırsız ve +90'lı karışık
    t = pd.DataFrame({"No": ["905325199487", "5331112233", "02127654321", "x"], "S": [1, 2, 3, 4]})
    r = ops.REGISTRY["lookup"].run([df, t], {"table": "T", "keys": [["Tel", "No"]], "columns": [{"column": "S", "as": "S"}], "if_missing": "yok"}, "Eşleştir")
    assert r.df["S"].tolist() == [1, 2, 3, "yok"]
    assert calc('EĞERSAY("T"; "No"; [Tel])', t.head(3)) == [1, 1, 1, 0]
    j = ops.REGISTRY["join"].run([df, t], {"left_keys": ["Tel"], "right_keys": ["No"], "how": "inner", "right_label": "T"}, "Birleştir")
    assert j.df["S"].tolist() == [1, 2, 3]


def test_kod_sutunu_telefon_tablosuna_benzemez():
    a, b = pd.DataFrame({"Kod": ["007", "7"]}), pd.DataFrame({"No": ["7", "07", "B"], "S": [1, 2, 3]})
    r = ops.REGISTRY["lookup"].run([a, b], {"table": "T", "keys": [["Kod", "No"]], "columns": [{"column": "S", "as": "S"}], "if_missing": "yok"}, "Eşleştir")
    assert r.df["S"].tolist() == ["yok", 1]


def _eski(tmp_path, adimlar, tel=TEL[:1] + ["0533 111 22 33", "0212 765 43 21"]):
    p = tmp_path / "m.csv"
    p.write_text("Ad;Tel;Kod;Adet\n" + "\n".join(f"K{i};{t};{k};{i + 1}" for i, (t, k) in enumerate(zip(tel, ["KIT-3", "kit-3", "RAF"]))) + "\n", encoding="utf-8")
    s = Session()
    s.workflow.reading = 1
    from shiftflow.engine import io
    s.add_source("M", io.read_source(str(p)), path=str(p))
    for op, prm in adimlar:
        s.add_step("M", op, prm)
    return s


SUZ = ("filter", {"conditions": [{"column": "Tel", "op": "contains", "value": "5"}]})


@pytest.mark.parametrize("adimlar, serit", [
    ([], True), ([("remove", {"columns": ["Tel"]})], False), ([("select", {"columns": ["Ad", "Adet"]})], False),
    ([("rename", {"mapping": {"Tel": "T"}}), ("remove", {"columns": ["T"]})], False),
    ([("calc", {"name": "X", "formula": "SOLDAN([Tel]; 3)"}), ("remove", {"columns": ["Tel"]})], True),
    ([SUZ, ("remove", {"columns": ["Tel"]})], False),
    ([("calc", {"name": "X", "formula": 'EĞER([Kod] = "kit-3"; 1; 0)'}), ("remove", {"columns": ["Tel"]})], True),
    ([("calc", {"name": "X", "formula": 'EĞER([Kod] = "kit-3"; 1; 0)'}), ("remove", {"columns": ["Tel", "X"]})], False)])
def test_serit_yalniz_sonuc_degisecekse_cikar(tmp_path, adimlar, serit):
    s = _eski(tmp_path, adimlar)
    assert bool(s.reading_note()) == serit, s.reading_note()
    once = json.dumps(s.result("M").astype(str).values.tolist())
    s.update_reading()
    assert (json.dumps(s.result("M").astype(str).values.tolist()) != once) == serit


def test_hizli_birinci_okuma_ayrintili_yolla_aynidir(monkeypatch):
    """Telefon sütununun hızlı çevrimi 400 rastgele sütunda ayrıntılı yolla aynı sonucu ve türü verir."""
    import random
    from shiftflow.engine import values
    r = random.Random(73)
    yaz = [lambda: f"05{r.randint(30, 59)} {r.randint(100, 999)} {r.randint(1000, 9999)}", lambda: f"+90 5{r.randint(10, 99)} {r.randint(10**6, 10**7 - 1)}",
           lambda: str(r.randint(0, 10**6)), lambda: "", lambda: "0", lambda: f"0{r.randint(1, 99)}", lambda: f" 0212\xa0{r.randint(100, 999)} ",
           lambda: "9" * r.randint(14, 18), lambda: f"0 {r.randint(1, 9)},5", lambda: "-5", lambda: "0532 1\t2", lambda: "x"]
    hizli = 0
    for _ in range(400):
        sec = r.sample(yaz, r.randint(1, 2)) + [yaz[0]]
        s = pd.Series([r.choice(sec)() for _ in range(r.randint(1, 12))], dtype=object, name="T")
        a = values.infer_types(pd.DataFrame({"T": s}))
        bir = values.first_reading(a)
        with monkeypatch.context() as m:
            m.setattr(values, "_plain_codes", lambda *_: None)
            iki = values.first_reading(a)
        pd.testing.assert_frame_equal(bir, iki)
        hizli += bir is not a
    assert hizli > 50


@pytest.mark.parametrize("ad, degerler", [
    ("Sipariş No", ["2026/123456", "2026/123457"]), ("Belge", ["450-012-3456", "450-012-3457"]), ("Parti", ["4500123456", "4500123457"]),
    ("Barkod", ["02126543210", "02126543211"]), ("Raf", ["0 07", "0 08"]), ("Hesap", ["TR0532", "0532 519 94 87"]), ("Tutar", ["2.500.000.000", "3.500.000.000"])])
def test_telefona_benzeyen_kod_sutunu_telefon_sayilmaz(ad, degerler):
    from shiftflow.engine.values import phone_keys
    assert phone_keys(pd.Series(degerler, name=ad)) is None


@pytest.mark.parametrize("ad, telefon", [("Telefon", True), ("Tel No", True), ("Müşteri Tel.", True), ("GSM", True), ("CEP NO", True), ("Faks", True),
                                         ("Mobile Phone", True), ("MOBILE", True), ("CellPhone", True), ("cell", True), ("Fax", True), ("TelNo", True), ("telefon_2", True),
                                         ("Tel Kodu", False), ("Phone Code", False), ("Cari Telefon", False), ("Stok Tel", False), ("Sicil Tel", False), ("Ürün Tel", False),
                                         ("İletişim", True), ("İLETİŞİM NO", True), ("İrtibat", True), ("Contact", True), ("İletişim Kodu", False), ("Cari İletişim", False),
                                         ("Contact Code", False), ("Numara", False), ("Teslim", False), ("Telef", False)])
def test_yalniz_basligi_telefon_diyen_sutunda_birlesir(ad, telefon):
    from shiftflow.engine.values import phone_keys
    s = pd.Series(["0532 519 94 87", "0533-111-2233"], name=ad)
    assert (phone_keys(s) is not None) == telefon
    assert phone_keys(pd.Series(["Çelik", "3,5 mm", "12"], name=ad)) is None


@pytest.mark.parametrize("ad, a, b", [("Cari Kodu", "0322-408-1623", "322-408-1623"), ("Stok Kodu", "(0352) 6233596", "(352) 6233596"),
                                      ("Tel Kodu", "03274609287", "3274609287"), ("Belge No", "0453 473 6337", "453 473 6337")])
def test_telefon_demeyen_sutunda_iki_kayit_ayri_kalir_ve_soylenir(ad, a, b):
    df, ne = _sutun([a, b, b, "0240-111-2222" if "-" in a else a[:-1] + "0"], ad), f"2 satırda aynı numara başka yazılmış: {b}"
    adlar, r = _suz(df, "eq", a, ad)
    assert adlar == ["K0"] and r.messages[-1] == ne
    adlar, r = _suz(df, "ne", a, ad)
    assert adlar == ["K1", "K2", "K3"] and r.messages[-1] == ne
    adlar, r = _suz(df, "in_list", [a], ad)
    assert adlar == ["K0"] and r.messages[-1] == ne
    notlar = ops.REGISTRY["calc"].run([df], {"name": "X", "formula": f'EĞER([{ad}] = "{a}"; 1; 0)'}, "Hesapla")
    assert notlar.df["X"].tolist() == [1, 0, 0, 0] and notlar.warnings == [ne]
    t = pd.DataFrame({"No": [a], "S": [1]})
    r = ops.REGISTRY["lookup"].run([df, t], {"table": "T", "keys": [[ad, "No"]], "columns": [{"column": "S", "as": "S"}], "if_missing": "yok"}, "Eşleştir")
    assert r.df["S"].tolist() == [1, "yok", "yok", "yok"] and ne in r.warnings
    r = ops.REGISTRY["join"].run([df, t], {"left_keys": [ad], "right_keys": ["No"], "how": "inner", "right_label": "T"}, "Birleştir")
    assert len(r.df) == 1 and ne in r.warnings


def test_icerir_tirenin_ustunden_yalniz_telefonda_atlar():
    v = ["0240-111-2222", "0432-407-1379"]
    assert _suz(_sutun(v, "Cari Kodu"), "contains", "240", "Cari Kodu")[0] == ["K0"]
    assert _suz(_sutun(v, "Telefon"), "contains", "240", "Telefon")[0] == ["K0", "K1"]


def test_dahili_numara_telefonu_kapatmaz_ve_ayri_kalir():
    v = ["0212 572 90 96 / 189", "0212 572 90 96 dahili 12", "0212 572 90 96", "02125729096 ext. 189", "0212 572 90 97 / 5"]
    df = _sutun(v, "Telefon")
    assert _suz(df, "eq", "2125729096", "Telefon")[0] == ["K2"]
    assert _suz(df, "eq", "0212 5729096 / 189", "Telefon")[0] == ["K0", "K3"]
    assert _suz(df, "ne", "02125729096 dahili 12", "Telefon")[0] == ["K0", "K2", "K3", "K4"]
    assert _suz(df, "contains", "5729096", "Telefon")[0] == ["K0", "K1", "K2", "K3"]
    t = pd.DataFrame({"Tel": ["2125729096", "+90 212 572 90 96 / 12"], "S": [1, 2]})
    r = ops.REGISTRY["lookup"].run([df, t], {"table": "T", "keys": [["Telefon", "Tel"]], "columns": [{"column": "S", "as": "S"}], "if_missing": "yok"}, "Eşleştir")
    assert r.df["S"].tolist() == ["yok", 2, 1, "yok", "yok"]


def test_notun_ingilizcesi():
    from shiftflow.ui import dil
    eski = dil.LANG
    try:
        dil.set_language("en")
        assert dil.T("3 satırda aynı numara başka yazılmış: 0532 519 94 87") == "The same number is written differently in 3 rows: 0532 519 94 87"
    finally:
        dil.set_language(eski)


def test_telefon_demeyen_anahtarda_yalniz_bosluk_farki_eslesir_ve_soylenir():
    a, b = pd.DataFrame({"K": ["0532 676 39 86", "0216 444 01 23"]}), pd.DataFrame({"K2": ["05326763986", "216 444 01 23"], "S": [1, 2]})
    r = ops.REGISTRY["lookup"].run([a, b], {"table": "T", "keys": [["K", "K2"]], "columns": [{"column": "S", "as": "S"}], "if_missing": "yok"}, "Eşleştir")
    assert r.df["S"].tolist() == [1, "yok"]
    assert "1 satırda aynı numara başka yazılmış: 0532 676 39 86" in r.messages and "1 satırda aynı numara başka yazılmış: 02164440123" in r.warnings


def test_iletisim_sutunu_yalniz_degerleri_telefonsa_birlesir():
    from shiftflow.engine.values import phone_keys
    tel = [f"0532 519 94 {i} / {i}" for i in range(10, 19)]
    assert phone_keys(pd.Series([*tel, "a@b.com", None, " "], name="İletişim")) is not None      # 10 dolu değerin 9'u
    assert phone_keys(pd.Series([*tel[:8], "a@b.com"], name="İletişim")) is None                  # 9 dolu değerin 8'i
    assert phone_keys(pd.Series([*tel[:8], "a@b.com"], name="Telefon")) is not None
    assert phone_keys(pd.Series(["0532-519-9487", "2026/00011", "12"], name="Contact")) is None
