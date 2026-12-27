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
    assert [w for w in r.warnings if "iki ayrı anahtara" in w] and "(örn. kil)" in r.warnings[0]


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
