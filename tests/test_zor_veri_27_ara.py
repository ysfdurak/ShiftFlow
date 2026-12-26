"""Zor veri turu (27 Aralık 2026): bozuk CSV sessizce okunmaz (ortak kural K4), Eşleştir I/İ/ı/i harf farkını
gözetmez (ortak kural K3 "Harf"). Bulgular: excel-araclari-01 ve excel-araclari-03."""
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
    assert len(w) == 1 and w[0].startswith("1 satırın alan sayısı başlıkla tutmuyor; ilk örnek: satır 3.")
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
    sol = pd.DataFrame({"Depo": ["IST-01", "ist-01", "Ist-01", "ıst-01", "İST-01", "KIT-3", "kit-3", "izm-1", "IZM-1", "ızm-1"]})
    assert _eslestir(sol, tablo) == ["İstanbul"] * 5 + ["Kit"] * 2 + ["İzmir"] * 3


def test_key_fold_dort_i_harfini_tek_harfe_indirir():
    from shiftflow.engine.values import key_fold
    assert len({key_fold(x) for x in ["IST", "ist", "İST", "ıst", "Ist", "İst"]}) == 1
    assert key_fold("ÇĞÖŞÜ") == "çğöşü"


def test_formul_ve_filtre_esitligi_ayni_kural():
    from shiftflow.engine import expression
    df = pd.DataFrame({"Kod": ["IST-01", "ist-01", "ANK-02"], "Adet": [1, 2, 4]})
    assert expression.evaluate('=[Kod]="IST-01"', df)[0].tolist() == [True, True, False]
    r = ops.get("filter").run([df], {"conditions": [{"column": "Kod", "op": "eq", "value": "ist-01"}]}, "f")
    assert len(r.df) == 2
