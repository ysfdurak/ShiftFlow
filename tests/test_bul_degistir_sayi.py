"""Bul ve değiştir yalnız eşleşen hücreyi değiştirir; öteki hücreler ve sütunun türü olduğu gibi kalır.

31 Aralık 2026: Kg 12,345 / 1,125 / 500 iken 500 → 600 değişimi bütün sütunu metne çevirip geri okuyor, 12,345 kg 12.345 oluyordu.
Aranan bulunamayınca da sütun metne dönüyordu."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from shiftflow.engine import expression as E
from shiftflow.engine import operations as ops


def degistir(degerler, bul, yeni, **p):
    s = degerler if isinstance(degerler, pd.Series) else pd.Series(degerler)
    r = ops.get("replace").run([pd.DataFrame({"Kg": s})], {"column": "Kg", "find": bul, "replace": yeni, **p}, "t")
    return r.df["Kg"], r


def test_oteki_sayilar_degismez():
    k, r = degistir([12.345, 1.125, 500.0], "500", "600")
    assert k.tolist() == [12.345, 1.125, 600.0] and k.dtype == float
    assert r.messages == ["1 hücrede değişiklik yapıldı."]


@pytest.mark.parametrize("s", [
    pd.Series([12.345, 1.125, 500.0]), pd.Series([1, 2, 3]), pd.Series([1, None], dtype="Int64"), pd.Series([True, False]),
    pd.Series(["a", None]), pd.Series([12.345, "a"], dtype=object), pd.to_datetime(pd.Series(["2026-12-31 08:15", None]))])
def test_bulunamayinca_sutun_ayni_kalir(s):
    k, r = degistir(s, "777", "1")
    pd.testing.assert_series_equal(k, s, check_names=False)
    assert "bulunamadı" in r.warnings[0]
    if s.dtype == float:
        assert E.evaluate("[Kg]*2", pd.DataFrame({"Kg": k}), "t")[0].tolist() == [24.69, 2.25, 1000.0]


@pytest.mark.parametrize("deger,bul,yeni,beklenen", [
    (12.345, "45", "46", 12.346),      # eşleşen hücrenin kendi noktası da ondalıktır
    (500.0, "500", "1.234", 1234.0),   # yazılan binlik nokta eskisi gibi binlik
    (500.0, "500", "1.234,5", 1234.5), (500.0, "500", "0,125", 0.125), (500.0, "500", "1,5", 1.5),
    (-500.0, "-", "", 500.0), (1e-05, "1e", "2e", 2e-05), (12.5, ".5", "", 12.0)])
def test_eslesen_sayi(deger, bul, yeni, beklenen):
    k, _ = degistir([deger, 7.125], bul, yeni)
    assert k.tolist() == [beklenen, 7.125] and k.dtype == float


def test_tam_sayi_sutunu_tam_kalir_gerekirse_ondalik_olur():
    assert degistir([1, 2, 12], "2", "5")[0].tolist() == [1, 5, 15] and degistir([1, 2], "2", "5")[0].dtype == "int64"
    assert degistir([1, 2], "2", "2,5")[0].tolist() == [1.0, 2.5]
    buyuk = 9007199254740993  # float'a sığmayan 16 haneli kod: dokunulmayan hücre bozulmaz
    assert degistir([buyuk, 8], "8", "5")[0].tolist() == [buyuk, 5]
    k, _ = degistir(pd.Series([1, None, 2], dtype="Int64"), "2", "5")
    assert k.iloc[0] == 1 and pd.isna(k.iloc[1]) and k.iloc[2] == 5


def test_sayi_olmayan_deger_yalniz_o_hucreyi_metin_yapar():
    k, _ = degistir([12.345, 500.0], "500", "yok")
    assert k.tolist() == [12.345, "yok"]
    assert degistir([12.345, 500.0], "500", "")[0].isna().tolist() == [False, True]


def test_karisik_metin_sutununda_sayi_hucresi():
    k, _ = degistir(pd.Series([12.345, "A-1", None, "B-1"], dtype=object), "A-", "C-")
    assert k.tolist() == [12.345, "C-1", None, "B-1"]


def test_tarih_sutunu_tarih_kalir():
    s = pd.to_datetime(pd.Series(["2026-12-31 08:15", "2025-01-02 10:30", None]))
    k, _ = degistir(s, "2026", "2027")
    assert pd.api.types.is_datetime64_any_dtype(k)
    assert k[0] == dt.datetime(2027, 12, 31, 8, 15) and k[1] == s[1] and pd.isna(k[2])
    k, _ = degistir(s, "31.12.2026", "Yılbaşı")
    assert k[0] == "Yılbaşı" and k[1] == s[1]


def test_rastgele_sutunda_dokunulmayan_hucre_ayni():
    r = np.random.default_rng(31)
    for i in range(200):
        v = np.where(r.random(20) < .5, r.integers(1, 999, 20), np.round(r.uniform(1, 999, 20), int(r.integers(0, 5))))
        k, _ = degistir(pd.Series(v), "25", "99")
        ayni = ~ops._text_keep_case(pd.Series(v)).str.contains("25", regex=False)
        assert (k[ayni] == v[ayni]).all() and k.dtype == float


def _sirala(s, artan=True):
    return ops.get("sort").run([pd.DataFrame({"Kg": s})], {"keys": [{"column": "Kg", "ascending": artan}]}, "t").df["Kg"]


def test_karisik_sutun_excel_gibi_siralanir():
    """Tek hücresi metne dönen sütunda Sırala '<' not supported hatasıyla duruyordu: önce sayı, sonra metin, boş en sonda."""
    k, _ = degistir([12, 7, 30, 5], "12", "yok")
    assert _sirala(k).tolist() == [5, 7, 30, "yok"] and _sirala(k, False).tolist() == ["yok", 30, 7, 5]
    k, _ = degistir([1.5, None, 0.25, 8.0], "1.5", "Ağır")
    assert _sirala(k).tolist()[:3] == [0.25, 8.0, "Ağır"] and pd.isna(_sirala(k).iloc[3])
    t = pd.to_datetime(pd.Series(["2026-01-03", "2026-01-02", "2026-01-01"]))
    k, _ = degistir(t, "02.01.2026", "iptal")
    assert _sirala(k).tolist() == [t[2], t[0], "iptal"]
    assert _sirala(pd.Series(["b", 2, True, dt.datetime(1900, 1, 1), "A"], dtype=object)).tolist() == [2, dt.datetime(1900, 1, 1), "A", "b", True]


def test_karisik_sutun_ikinci_anahtar_olarak_da_siralanir():
    df = pd.DataFrame({"Raf": ["A", "B", "A", "B"], "Kg": pd.Series([3, "yok", 1, 2], dtype=object)})
    r = ops.get("sort").run([df], {"keys": [{"column": "Raf"}, {"column": "Kg", "ascending": False}]}, "t").df
    assert r["Kg"].tolist() == [3, 1, "yok", 2]


def test_silinen_tarih_bos_kalir():
    k, _ = degistir(pd.to_datetime(pd.Series(["2026-01-02", "2026-01-01"])), "02.01.2026", "")
    assert pd.api.types.is_datetime64_any_dtype(k) and pd.isna(k[0]) and _sirala(k).iloc[0] == pd.Timestamp("2026-01-01")


def test_dar_ture_sigmayan_sayi_basa_sarmaz():
    k, _ = degistir(pd.Series([2026, 2025], dtype="int32"), "2026", "20260101001")   # YIL() int32 verir
    assert k.tolist() == [20260101001, 2025]


def test_uzun_kodun_haneleri_kaybolmaz():
    k, _ = degistir([5, 7], "5", "86900000000000012345")
    assert k.tolist() == ["86900000000000012345", 7]
