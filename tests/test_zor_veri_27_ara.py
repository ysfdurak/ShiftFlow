"""Zor veri turu (27 Aralık 2026): bozuk CSV sessizce okunmaz (ortak kural K4), harf farkı gözetmeyen eşitlik
Türkçe ya da düz küçültmeyle kurulur (ortak kural K3 "Harf", ikinci turda düzeltildi). Bulgular: excel-araclari-01 ve excel-araclari-03."""
import pandas as pd
import pytest

from shiftflow.engine import io
from shiftflow.engine import operations as ops
from shiftflow.engine.errors import DataImportError


def _warn(df):
    return list(df.attrs.get("read_warnings", []))


# ---------------------------------------------------------------- excel-araclari-01 (K4)

def test_fazla_alanli_satir_kaydirilmaz_uyarilir():
    # 3. satırda adresin içinde tırnaksız virgül: 4 alan yerine 5
    df = io.parse_text_table("no,ad,adres,ulke\n1,Ali,Rua 12,Brazil\n2,Eda,Av. 5, Kat 2,Brazil\n3,Can,Hof 1,Germany\n")
    assert list(df.columns) == ["no", "ad", "adres", "ulke"]          # "Sütun 5" eklenmez
    assert sorted(df["ulke"]) == ["Brazil", "Germany"]                 # ülke sütununa "Kat 2" düşmez
    w = _warn(df)
    assert len(w) == 2 and w[0].startswith("1 satırın alan sayısı başlıkla tutmuyor; ilk örnek: satır 3.")   # ikincisi alınmayan satırların kendisi
    assert "okunan 2, atlanan 1" in w[0]                               # okunan + atlanan = dosyadaki 3 veri satırı


def test_eksik_alanli_satir_uyarilir():
    df = io.parse_text_table("a,b,c\n1,2,3\n4,5\n6,7,8\n")
    assert len(df) == 3 and pd.isna(df["c"].iloc[1])
    w = _warn(df)
    assert len(w) == 1 and w[0].startswith("1 satırın alan sayısı başlıkla tutmuyor; ilk örnek: satır 3.")
    assert "eksik alanlar satır sonunda boş bırakıldı" in w[0]


def test_kapanmamis_tirnak_satir_numarasiyla_durur():
    with pytest.raises(DataImportError, match=r"Satır 3: açılan tırnak kapanmamış"):
        io.parse_text_table('kod;ad\nA;bir\nB;"iki\nC;üç\nD;dört\n')


def test_gecerli_csv_uyarisiz_okunur():
    # tırnak içinde ayraç, satır sonu ve çift tırnak; sonda boş alan; inç işareti: hiçbiri bozuk değil
    df = io.parse_text_table('kod,not,adet\nA,"x, y",1\nB,"iki\nsatır",2\nC,"de ""ki""",3\nD,12" boru,4\nE,,\n')
    assert len(df) == 5 and _warn(df) == []
    df = io.parse_text_table("a;b;c;\n1;2;3;\n4;5;6\n")
    assert len(df) == 2 and _warn(df) == []


def test_satir_numarasi_hucre_ici_satir_sonunu_sayar():
    df = io.parse_text_table('a,b\n1,"iki\nsatır"\n2,x,y\n')
    assert "ilk örnek: satır 4." in _warn(df)[0]


def test_ust_baslik_satirli_dosyada_veri_atlanmaz():
    # ilk satır rapor adı: satırların çoğu ondan geniş, ölçü en sık alan sayısı olur; hiçbir veri satırı atılmaz
    df = io.parse_text_table("Rapor\nkod,ad,adet\nA,x,1\nB,y,2\nC,z,3\n", header=False)
    assert len(df) == 5 and not any("alınmadı" in w for w in _warn(df))


def test_dosyadan_okurken_uyari_kaybolmaz(tmp_path):
    p = tmp_path / "siparis.csv"
    p.write_text("no,adres,ulke\n1,Rua 12,Brazil\n2,Av. 5, Kat 2,Brazil\n", encoding="utf-8")
    df = io.read_source(str(p))
    assert len(df) == 1 and any("atlanan 1" in w for w in _warn(df))


# ---------------------------------------------------------------- excel-araclari-03 (K3 harf)

def _eslestir(sol, tablo):
    r = ops.get("lookup").run([sol, tablo], {"table": "t", "keys": [["Depo", "Depo"]], "columns": [{"column": "Sehir"}]}, "t")
    return r.df["Sehir"].tolist()


def test_eslestir_i_harfinde_buyuk_kucuk_fark_etmez():
    tablo = pd.DataFrame({"Depo": ["IST-01", "KIT-3", "İZM-1"], "Sehir": ["İstanbul", "Kit", "İzmir"]})
    sol = pd.DataFrame({"Depo": ["IST-01", "ist-01", "Ist-01", "ıst-01", "KIT-3", "kit-3", "izm-1", "İzm-1"]})
    assert _eslestir(sol, tablo) == ["İstanbul"] * 4 + ["Kit"] * 2 + ["İzmir"] * 2
    # Türkçede de düz okumada da eşit olmayan yazım başka koddur (K3'ün 27 Aralık'ta düzeltilen hâli)
    assert _eslestir(pd.DataFrame({"Depo": ["İST-01", "IZM-1"]}), tablo) == [None, None]


# Beklenen değerler elle: Türkçede KIL = kıl, KİL = kil; KIL ile KİL ayrı. Adet ikinin kuvvetleri, toplam hangi satırların geldiğini söyler.
HARF = pd.DataFrame({"Kod": ["KIL", "KİL", "kıl", "kil", "SINIR", "SİNİR", "VIDA"], "Adet": [1, 2, 4, 8, 16, 32, 64]})


@pytest.mark.parametrize("op,deger,beklenen", [("eq", "KIL", 5), ("eq", "kil", 10), ("eq", "KİL", 10), ("ne", "KIL", 122), ("contains", "sinir", 32),
                                               ("contains", "SINIR", 16), ("startswith", "kı", 5), ("endswith", "İL", 10), ("eq", "vida", 64), ("contains", "vid", 64)])
def test_filtre_kil_ile_kil_ayri(op, deger, beklenen):
    r = ops.get("filter").run([HARF], {"conditions": [{"column": "Kod", "op": op, "value": deger}]}, "f")
    assert int(r.df["Adet"].sum()) == beklenen


def test_bul_degistir_yalniz_kendi_kodunu_degistirir():
    r = ops.get("replace").run([HARF], {"column": "Kod", "find": "KİL", "replace": "KAOLEN", "whole_cell": True}, "r")
    assert r.df["Kod"].tolist() == ["KIL", "KAOLEN", "kıl", "KAOLEN", "SINIR", "SİNİR", "VIDA"]


def test_formulde_kil_ile_kil_ayri():
    from shiftflow.engine import expression
    f = lambda e, t=None: expression.evaluate(e, HARF, tables={"T": HARF} if t else None)[0].tolist()   # noqa: E731
    assert f('=[Kod]="kil"') == [False, True, False, True, False, False, False]
    assert f('=[Kod]="vida"') == [False] * 6 + [True]
    assert f('=EĞERSAY("T"; "Kod"; "kıl")', 1)[0] == 2 and f('=ETOPLA("T"; "Kod"; "KİL"; "Adet")', 1)[0] == 10
    assert f('=ETOPLA("T"; "Kod"; [Kod]; "Adet")', 1) == [5, 10, 5, 10, 16, 32, 64]
    assert f('=DÜŞEYARA([Kod]; "T"; 2)', 1) == [1, 2, 1, 2, 16, 32, 64]


def test_eslestir_iki_anahtara_da_uyan_deger_soylenir():
    tablo = pd.DataFrame({"Depo": ["KIL", "KİL", "RAF"], "Sehir": ["a", "b", "c"]})
    r = ops.get("lookup").run([pd.DataFrame({"Depo": ["kil", "KIL", "KİL", "raf"]}), tablo],
                              {"table": "t", "keys": [["Depo", "Depo"]], "columns": [{"column": "Sehir"}]}, "t")
    assert r.df["Sehir"].tolist() == ["b", "a", "b", "c"]
    # Veride KIL'in kendi yazımı da var: "kil" ancak KİL'dir, uyarı gereksiz (yarışta sağlam dosyada 8 kez çıkmıştı)
    assert r.warnings == [] and not [m for m in r.messages if "iki ayrı anahtara" in m]
    # KIL veride yok: sonuç kuralla belli (kil = KİL) ama söylenir, not olarak
    r = ops.get("lookup").run([pd.DataFrame({"Depo": ["kil", "raf"]}), tablo], {"table": "t", "keys": [["Depo", "Depo"]], "columns": [{"column": "Sehir"}]}, "t")
    assert r.df["Sehir"].tolist() == ["b", "c"] and r.warnings == [] and [m for m in r.messages if "iki ayrı anahtara" in m and "(örn. kil)" in m]
    # Aynı veride I'yı i yazan başka kod (ist-01) varsa "kil" KIL'in küçüğü de olabilir: uyarı
    tablo.loc[3] = ["IST-01", "d"]
    r = ops.get("lookup").run([pd.DataFrame({"Depo": ["kil", "ist-01"]}), tablo], {"table": "t", "keys": [["Depo", "Depo"]], "columns": [{"column": "Sehir"}]}, "t")
    assert r.df["Sehir"].tolist() == ["b", "d"] and "(örn. kil)" in r.warnings[0]


# ---------------------------------------------------------------- ikinci tur (K4): yarıdan çoğu bozuk, saklanan satırlar

def test_alinmayan_satirlar_saklanir_ve_toplam_uyarisi_yazar(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("no,adres,ulke,navlun\n" + "".join(f"{i},Rua {i},Brazil,{i}\n" for i in range(1, 9)) + "9,Av. 5, Kat 2,Brazil,9\n", encoding="utf-8")
    df = io.read_source(str(p))
    assert df["navlun"].sum() == 36 and "Bütün sütunların toplamı bu satırlar kadar eksiktir." in _warn(df)[0]
    assert df.attrs["skipped_rows"] == [{"satir": 10, "neden": "alan-fazla", "hucreler": ["9", "Av. 5", " Kat 2", "Brazil", "9"]}]
    assert _warn(df)[1] == "Alınmayan satırlar: 10: 9,Av. 5, Kat 2,Brazil,9"
    assert df.copy().attrs["skipped_rows"] == df.attrs["skipped_rows"]


def test_yaridan_cogu_fazla_alanliysa_kaymaz_nedeni_yazar():
    with pytest.raises(DataImportError, match=r"10 satırın 7 tanesinde başlıktakinden fazla alan var \(başlıkta 4, satırlarda 5\)"):
        io.parse_text_table("no,ad,adres,ulke\n" + "".join(f"{i},Ali,Rua {i}{', Kat 2' if i <= 7 else ''},Brazil\n" for i in range(1, 11)))


def test_ust_baslik_toplam_ve_dip_not_yanlis_alarm_vermez():
    govde = "Tarih;Bölge;Tutar\n" + "".join(f"0{i}.01.2026;Bölge {i};{i}\n" for i in range(1, 7))
    for metin in (govde, govde + "Toplam;21\n", govde + "\nHazırlayan: planlama\n", "Satış Raporu\n\n" + govde):
        df = io.parse_text_table(metin)
        assert not any("alan sayısı" in w or "fazla alan" in w for w in _warn(df)) and "skipped_rows" not in df.attrs


def test_formul_ve_filtre_esitligi_ayni_kural():
    from shiftflow.engine import expression
    df = pd.DataFrame({"Kod": ["IST-01", "ist-01", "ANK-02"], "Adet": [1, 2, 4]})
    assert expression.evaluate('=[Kod]="IST-01"', df)[0].tolist() == [True, True, False]
    r = ops.get("filter").run([df], {"conditions": [{"column": "Kod", "op": "eq", "value": "ist-01"}]}, "f")
    assert len(r.df) == 2


# ---------------------------------------------------------------- yarış sonrası: baştaki sıfır, başlık yeri, yutulan satır, uyarı azaltma

@pytest.mark.parametrize("ham,metin", [
    (["0532 6763986", "0212 555 12 34"], True), (["05326763986", "0"], True), (["00123", "45"], True), (["0 532 676 39 86"], True),
    (["0532\u00a06763986"], True), (["+90 532 676 39 86"], True), (["+905326763986"], True), (["00"], True),
    (["0", "5"], False), (["0,5", "12"], False), (["0.75", "0.5"], False), (["0,00", "1.250,00"], False), (["1 250", "980"], False), (["+15", "-3"], False), (["-0,5"], False)])
def test_bastaki_sifir_korunur(ham, metin):
    df = io.parse_text_table("Kod;Ad\n" + "".join(f"{v};x\n" for v in ham))
    if metin:
        assert df["Kod"].tolist() == ham
    else:
        assert pd.api.types.is_numeric_dtype(df["Kod"])


def test_telefon_excelde_csvde_ve_ciktida_aynidir(tmp_path):
    tel = ["0532 676 39 86", "0216 555 10 20"]
    pd.DataFrame({"Tel": tel, "Tutar": [1, 2]}).to_excel(tmp_path / "a.xlsx", index=False)
    df = io.read_source(str(tmp_path / "a.xlsx"))
    assert df["Tel"].tolist() == tel and df["Tutar"].tolist() == [1, 2]
    io.write_excel(str(tmp_path / "b.xlsx"), [("S", df)])
    assert pd.read_excel(tmp_path / "b.xlsx", dtype=object)["Tel"].tolist() == tel


def test_telefon_bosluk_farkiyla_ve_sayi_sutunuyla_eslesir():
    sol = pd.DataFrame({"Tel": ["0532 676 39 86", "0216 5551020", "0312 111 22 33"]})
    metin = pd.DataFrame({"Tel": ["05326763986", "0216 555 10 20"], "Ad": ["a", "b"]})
    sayi = pd.DataFrame({"Tel": [5326763986, 2165551020], "Ad": ["a", "b"]})
    p = {"table": "t", "keys": [["Tel", "Tel"]], "columns": [{"column": "Ad"}]}
    for tablo, not_var in ((metin, False), (sayi, True)):
        r = ops.get("lookup").run([sol, tablo], p, "t")
        assert r.df["Ad"].tolist() [:2] == ["a", "b"] and pd.isna(r.df["Ad"].iloc[2]) and (ops.ZERO_NOTE in r.messages) == not_var
        j = ops.get("join").run([sol, tablo], {"left_keys": ["Tel"], "right_keys": ["Tel"], "how": "inner"}, "j")
        assert sorted(j.df["Ad"]) == ["a", "b"]
    # K3: boşluksuz kodda baştaki sıfır ayırt eder, sayı sütunuyla da eşleşmez
    r = ops.get("lookup").run([pd.DataFrame({"Tel": ["00123"]}), pd.DataFrame({"Tel": [123], "Ad": ["x"]})], p, "t")
    assert r.df["Ad"].tolist() == [None]


TEL = ["0532 854 37 52", "0212 555 10 20", "0532 111 22 33"]


def _eski_akis(tmp_path, adimlar):
    """3.16.0'ın yazacağı dosya: telefon sayı okunmuş, okuma sürümü yok, biçim 3. (akış yolu, veri dosyası)"""
    import json
    from shiftflow.engine import Session
    p = tmp_path / "m.csv"
    p.write_text("Tel;Ad\n" + "".join(f"{t};a{i}\n" for i, t in enumerate(TEL)), encoding="utf-8")
    s = Session()
    s.add_source("M", pd.DataFrame({"Tel": [int(t.replace(" ", "")) for t in TEL], "Ad": ["a0", "a1", "a2"]}), path=str(p))
    for op, prm in adimlar:
        s.add_step("M", op, prm)
    s.save_workflow(str(tmp_path / "a.json"))
    d = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    d.pop("reading")
    d["schema_version"] = 3
    (tmp_path / "a.json").write_text(json.dumps(d), encoding="utf-8")
    return str(tmp_path / "a.json"), str(p)


def _ac(akis, veri):
    from shiftflow.engine import Session
    s = Session()
    s.load_workflow(akis)
    df = io.read_source(veri, expected=s.workflow.sources["M"].incoming_columns())
    assert s.check_source("M", df)["type_changes"] == []
    s.bind_source("M", df)
    return s


# Beklenen değerler elle: birinci okumada telefon 5328543752, 2125551020, 5321112233 sayılarıdır
@pytest.mark.parametrize("op,prm,sutun,beklenen", [
    ("calc", {"name": "X", "formula": "SOLDAN([Tel]; 3)"}, "X", ["532", "212", "532"]),
    ("calc", {"name": "X", "formula": "UZUNLUK([Tel])"}, "X", [10, 10, 10]),
    ("calc", {"name": "X", "formula": '"0" & [Tel]'}, "X", ["05328543752", "02125551020", "05321112233"]),
    ("filter", {"conditions": [{"column": "Tel", "op": "startswith", "value": "532"}]}, "Ad", ["a0", "a2"]),
    ("replace", {"column": "Tel", "find": "2125551020", "replace": "7", "whole_cell": True}, "Tel", [5328543752, 7, 5321112233]),
    ("filter", {"conditions": [{"column": "Tel", "op": "eq", "value": "2125551020"}]}, "Ad", ["a1"])])
def test_eski_akis_eski_okumayla_ayni_sonucu_verir(tmp_path, op, prm, sutun, beklenen):
    s = _ac(*_eski_akis(tmp_path, [(op, prm)]))
    assert s.workflow.reading == 1 and [int(v) if sutun == "Tel" else v for v in s.result("M")[sutun]] == beklenen
    assert s.dropped_zeros() == {"M": ["Tel"]}


def test_yeni_okumaya_gecis_onizlenir_ve_geri_alinir(tmp_path):
    import json
    akis, veri = _eski_akis(tmp_path, [("filter", {"conditions": [{"column": "Tel", "op": "startswith", "value": "532"}]})])
    s = _ac(akis, veri)
    onizleme = s.preview_reading()
    assert onizleme["columns"] == [{"source": "M", "column": "Tel", "old": ["5328543752", "2125551020", "5321112233"], "new": TEL}]
    # "532 ile başlar" telefon sütununda sıfırlı yazımı da bulur: satırlar aynı, yalnız Tel hücrelerinin yazımı değişir
    assert onizleme["datasets"] == [{"name": "M", "before": 2, "after": 2, "changed": 2, "error": ""}]
    assert s.workflow.reading == 1 and len(s.result("M")) == 2                      # önizleme hiçbir şeyi değiştirmez
    s.update_reading()
    assert s.workflow.reading == 2 and s.result("M")["Tel"].tolist() == [TEL[0], TEL[2]] and s.dropped_zeros() == {}
    s.undo()
    assert s.workflow.reading == 1 and s.result("M")["Tel"].tolist() == [5328543752, 5321112233]
    s.redo()
    s.save_workflow(akis)
    d = json.loads(open(akis, encoding="utf-8").read())
    assert (d["reading"], d["schema_version"]) == (2, 4)                            # eski program açmaz: sıfırları atıp başka sonuç verirdi
    assert _ac(akis, veri).workflow.reading == 2


KOD_ADIMLARI = [
    ("filter", {"conditions": [{"column": "Ad", "op": "eq", "value": "kit-3"}]}, ["kit-3"], 2),
    ("filter", {"conditions": [{"column": "Ad", "op": "startswith", "value": "KI"}]}, ["KIT-3", "KIT-3"], 1),
    ("replace", {"column": "Ad", "find": "KIT-3", "replace": "X", "whole_cell": True}, ["kit-3", "X", "X", "RAF-1"], 1),
    ("calc", {"name": "Ad", "formula": 'EĞER([Ad] = "kit-3"; 1; 0)', "replace": True}, [1, 0, 0, 0], 2),
    ("calc", {"name": "Ad", "formula": 'EĞERSAY("BU"; "Ad"; [Ad])', "replace": True}, [1, 2, 2, 1], 3),
    ("calc", {"name": "Ad", "formula": 'EĞERHATA(MBUL("kit"; [Ad]); 0)', "replace": True}, [1, 0, 0, 0], 2)]


def _kodlu(tmp_path, adimlar, kodlar):
    akis, veri = _eski_akis(tmp_path, adimlar)
    with open(veri, "w", encoding="utf-8") as fh:
        fh.write("Tel;Ad\n" + "".join(f"{i};{k}\n" for i, k in enumerate(kodlar)))
    s = __import__("shiftflow.engine", fromlist=["Session"]).Session()
    s.load_workflow(akis)
    s.bind_source("M", io.read_source(veri))
    return s


# Beklenen değerler 3.16.0'ın kuralıyla elle: Türkçe küçültmede KIT-3 → kıt-3, "kit-3" ile eşleşmez
@pytest.mark.parametrize("op,prm,beklenen,fark", KOD_ADIMLARI)
def test_eski_akista_harf_eslesmesi_eski_kuralla_kalir_ve_soylenir(tmp_path, op, prm, beklenen, fark):
    s = _kodlu(tmp_path, [(op, prm)], ["kit-3", "KIT-3", "KIT-3", "RAF-1"])
    assert s.result("M")["Ad"].tolist() == beklenen
    assert s.old_matches()[0] == fark and s.reading_note().endswith(f"eşleşmiyor: {fark} satır.") and "sıfır" not in s.reading_note()
    s.update_reading()
    assert s.result("M")["Ad"].tolist() != beklenen and s.reading_note() == ""
    s.undo()
    assert s.result("M")["Ad"].tolist() == beklenen
    # fark yaratmayan veride söz edilmez
    assert _kodlu(tmp_path, [(op, prm)], ["RAF-1", "RAF-2"]).reading_note() == ""


def test_ayraci_yanlis_okunurken_kaydedilmis_akista_fark_soylenir(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("Stok;Tutar\nA;1,5\nB;2,5\n", encoding="utf-8")            # 3.16.0 bunu virgülle bölüyordu
    df = io.read_source(str(p), expected=["Stok;Tutar", "Sütun 2"])
    assert list(df.columns) == ["Stok", "Tutar"]
    assert _warn(df) == ["Akışın beklediği sütunlar bu dosyada yok: Stok;Tutar, Sütun 2."]
    assert _warn(io.read_source(str(p), expected=["Stok", "Tutar"])) == []


def test_yeni_akis_yeni_okumayi_kullanir_ve_gerekmedikce_eski_bicimi_yazar():
    import json
    from shiftflow.engine import Session
    for metin, bicim in (("Tel;Ad\n0532 111 22 33;x\n", 4), ("Kod;Adet\n00123;5\n", 3)):
        s = Session()
        s.add_source("M", io.parse_text_table(metin))
        d = json.loads(s.workflow.to_json())
        assert (d["reading"], d["schema_version"]) == (2, bicim) and s.dropped_zeros() == {}


def test_klasorde_dosyalar_birinci_okumada_ayri_ayri_cevrilir(tmp_path):
    from shiftflow.engine import values
    (tmp_path / "r_1.csv").write_text("Ad;Tel\nx;0532 111 22 33\n", encoding="utf-8")
    (tmp_path / "r_2.csv").write_text("Tel;Ad\n05321112244;y\n", encoding="utf-8")
    df = io.read_source(str(tmp_path / "r_*.csv"))
    assert sorted(df["Tel"]) == ["0532 111 22 33", "05321112244"]
    with values.use_reading(1):
        eski = io.read_source(str(tmp_path / "r_*.csv"))
    assert values.first_reading(df)["Tel"].tolist() == eski["Tel"].tolist() and 5321112233 in eski["Tel"].tolist()


def test_turetilmis_tablo_kaynak_yapilabilir():
    # attrs süzülen ya da sütunu atılan tabloya da taşınır; bilgi orada geçersizdir
    from shiftflow.engine import Session, values
    df = io.parse_text_table("Ad;Tel\nx;0532 111 22 33\ny;0532 111 22 44\n")
    for t in (df[["Tel"]], df.head(1), df[["Tel", "Ad"]]):
        assert values.first_reading(t) is t and Session().add_source("M", t) == "M"
    assert values.first_reading(df)["Tel"].tolist() == [5321112233, 5321112244]


def test_csvde_rapor_adi_ve_bilgi_satirlari_atlanir(tmp_path):
    ust = "MB52 Depo Stokları\nŞirket;1000\nTarih;27.12.2026\n\n"
    govde = "Kod;Ad;Adet\n" + "".join(f"K{i};Ürün {i};{i}\n" for i in range(1, 7))
    df = io.parse_text_table(ust + govde)
    assert list(df.columns) == ["Kod", "Ad", "Adet"] and df["Adet"].tolist() == [1, 2, 3, 4, 5, 6] and _warn(df) == []
    assert df.attrs["read_messages"] == ["Başlık 5. satırda bulundu; üstteki 4 satır atlandı ('MB52 Depo Stokları', 'Şirket', '1000')."]
    # ilk satır başlık sayılırken kaydedilmiş akış beklediği sütunları görür
    p = tmp_path / "r.csv"
    p.write_text("MB52 Depo Stokları\n" + govde, encoding="utf-8")
    assert list(io.read_source(str(p)).columns) == ["Kod", "Ad", "Adet"]
    eski = ["MB52 Depo Stokları", "Sütun 2", "Sütun 3"]
    assert list(io.read_source(str(p), expected=eski).columns) == eski
    # üstte tablo kadar dolu sayı satırı veridir: atlanmaz
    assert len(io.parse_text_table("1;2;3\n4;5;6\na;b;c\nd;e;f\n")) >= 3


def test_yutulan_satir_sayisi_dogru_soylenir():
    satir = [f'0{i}.12.2026;A{i};{ad};{i}' for i, ad in ((1, "Ali"), (2, "Can"), (3, "Eda"), (4, '"Deniz ""Mavi"" Ltd"'), (5, "Ece"), (6, "Nil"), (7, "Su"))]
    satir[0] = satir[0].replace(";", ';"', 1)
    df = io.parse_text_table("Tarih;No;Ad;Adet\n" + "\n".join(satir) + "\n")
    assert df["No"].tolist() == ["A5", "A6", "A7"]                      # 7 satırın 4'ü yok
    assert "okunan 3, atlanan 4" in _warn(df)[0] and _warn(df)[1].startswith("Yanlış yerdeki bir tırnak 3 satırı")


def test_yazilmamis_son_hucreler_uyari_degil_nottur():
    satir = [f"K{i};Ürün {i};{i}" + ("" if i % 4 else ";acil") for i in range(1, 21)]
    df = io.parse_text_table("Kod;Ad;Adet;Not\n" + "\n".join(s if i % 4 else s for i, s in enumerate(satir)) + "\n")
    assert len(df) == 20 and _warn(df)                                   # çoğu kısa: uyarı kalır
    satir = [f"K{i};Ürün {i};{i}" + (";acil" if i % 4 else "") for i in range(1, 21)]
    df = io.parse_text_table("Kod;Ad;Adet;Not\n" + "\n".join(satir) + "\n")
    assert _warn(df) == [] and df.attrs["read_messages"] == ["5 satırın sonundaki boş hücreler dosyada yazılmamış; boş okundu."]
    # boş son hücresinin ayracını yazan dosyada kısa satır olağan değildir: uyarı
    df = io.parse_text_table("Kod;Ad;Adet;Not\n" + "\n".join(satir + ["K21;Ürün 21;21;"]) + "\n")
    assert _warn(df)


def test_yalniz_duz_okumayla_eslesen_kod_not_dusulur():
    r = ops.get("lookup").run([pd.DataFrame({"Depo": ["kil", "KIL"]}), pd.DataFrame({"Depo": ["KIL"], "Sehir": ["a"]})],
                              {"table": "t", "keys": [["Depo", "Depo"]], "columns": [{"column": "Sehir"}]}, "t")
    assert r.df["Sehir"].tolist() == ["a", "a"] and r.warnings == []
    assert "1 anahtar yalnız I/i harf farkıyla eşleşti (örn. kil = KIL)." in r.messages


def test_hizli_harf_yolu_tek_tek_yolla_aynidir():
    import random
    from shiftflow.engine import values as v
    r = random.Random(3)
    metin = list(dict.fromkeys("".join(r.choice("IİıiKLklŞş0-Σσ ") for _ in range(r.randint(0, 5))) for _ in range(4000)))
    assert v.fold_pairs(metin) == [v.fold_pair(t) for t in metin]
    s = pd.Series(metin, dtype=object)
    for deger in metin[:150]:
        hit = set(v.FoldKeys(metin).matches(deger)[0])
        assert v.fold_equal(s, deger).tolist() == [v.fold_pair(t) in hit for t in metin]
