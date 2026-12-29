"""Excel adı taşıyan yuvarlama işlevleri Excel'in verdiği sonucu verir.

29 Aralık 2026: AŞAĞIYUVARLA(2,30; 2) 2,29, YUKARIYUVARLA(1,10; 2) 1,11, YUVARLA(1,005; 2) 1,00 çıkıyordu (kayan nokta)."""
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal

import numpy as np
import pandas as pd
import pytest

from shiftflow.engine import expression as E

AD = {"YUVARLA": ROUND_HALF_UP, "YUKARIYUVARLA": ROUND_UP, "AŞAĞIYUVARLA": ROUND_DOWN}


def hesap(f, degerler):
    return list(E.evaluate(f, pd.DataFrame({"S": degerler}), "t")[0])


@pytest.mark.parametrize("f,sayi,beklenen", [
    # support.microsoft.com işlev sayfalarındaki örnekler
    ("YUVARLA([S]; 1)", 2.15, 2.2), ("YUVARLA([S]; 1)", 2.149, 2.1), ("YUVARLA([S]; 2)", -1.475, -1.48),
    ("YUVARLA([S]; -1)", 21.5, 20), ("YUVARLA([S]; -3)", 626.3, 1000), ("YUVARLA([S]; -2)", -50.55, -100),
    ("YUKARIYUVARLA([S]; 0)", 3.2, 4), ("YUKARIYUVARLA([S]; 3)", 3.14159, 3.142), ("YUKARIYUVARLA([S]; 1)", -3.14159, -3.2),
    ("YUKARIYUVARLA([S]; -2)", 31415.92654, 31500), ("AŞAĞIYUVARLA([S]; 0)", 76.9, 76),
    ("AŞAĞIYUVARLA([S]; 1)", -3.14159, -3.1), ("AŞAĞIYUVARLA([S]; -2)", 31415.92654, 31400),
    # kayan noktanın yanılttığı kuruşlu tutarlar
    ("AŞAĞIYUVARLA([S]; 2)", 2.3, 2.3), ("YUKARIYUVARLA([S]; 2)", 1.1, 1.1), ("YUVARLA([S]; 2)", 1.005, 1.01),
])
def test_excel_ornekleri(f, sayi, beklenen):
    assert hesap(f, [sayi]) == [pytest.approx(beklenen, abs=1e-12)]


@pytest.mark.parametrize("ad", AD)
@pytest.mark.parametrize("n", [-2, 0, 1, 2, 3])
def test_ondalik_hesapla_ayni(ad, n):
    """0,00 – 200,00 arasındaki bütün kuruşlar ve 10.000 rastgele tutar: tam ondalık hesapla (Decimal) aynı."""
    r = np.random.default_rng(29)
    x = [round(i / 100, 2) for i in range(-2000, 20001)] + [round(float(v), int(k)) for v, k in zip(r.uniform(-1e6, 1e6, 10_000), r.integers(0, 5, 10_000))]
    adim = Decimal(1).scaleb(-n)
    beklenen = [float((Decimal(repr(v)) / adim).quantize(Decimal(1), AD[ad]) * adim) for v in x]
    assert np.abs(np.array(hesap(f"{ad}([S]; {n})", x)) - beklenen).max() < 1e-9


def test_bos_ve_cok_buyuk_sayi():
    a = hesap("YUVARLA([S]; 2)", [None, 0.0, 1e300, 123456789012345.67])
    assert np.isnan(a[0]) and a[1] == 0 and a[2] == pytest.approx(1e300) and a[3] == pytest.approx(123456789012345.67, rel=1e-14)
