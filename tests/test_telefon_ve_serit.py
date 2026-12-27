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
    assert adlar == ["K0", "K1"] and r.warnings == ["'Parça' sütununda '5325199487' hiç geçmiyor; bu koşul satır elemedi."]
    assert not _suz(df, "ne", "05325199487", "Parça")[1].warnings
    r = _suz(df, "in_list", ["05325199487", "5331112233"], "Parça")[1]
    assert r.warnings == ["'Parça' sütununda listedeki 1 değer hiç geçmiyor (örn. 5331112233)."]
    r = ops.REGISTRY["conditional"].run([df], {"name": "X", "conditions": [{"column": "Parça", "op": "eq", "value": "5325199487"}],
                                               "then": '"E"', "else": '"H"'}, "Koşullu")
    assert r.warnings == ["'Parça' sütununda '5325199487' hiç geçmiyor; koşul hiçbir satırda tutmadı."]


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
