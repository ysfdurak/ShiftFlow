"""Sayılar Excel gibi 15 anlamlı haneye göre karşılaştırılır; gerçek küçük fark gizlenmez.

31 Aralık 2026: [Net]+[Kdv]=[Brüt] doğru toplamların dörtte birinde "fark" diyordu (4116,48 + 270,54 = 4387,0199999999995)."""
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from shiftflow.engine import expression as E
from shiftflow.engine import operations as ops
from shiftflow.engine.values import near15


def tutarlar(n=5000):
    r = np.random.default_rng(15)
    a, b = r.integers(1000, 50_000_000, n), r.integers(100, 9_000_000, n)
    return pd.DataFrame({"Net": a / 100, "Kdv": b / 100, "Brüt": (a + b) / 100})


def hesap(f, df):
    return E.evaluate(f, df, "t")[0]


def suz(df, col, op, value):
    return len(ops.get("filter").run([df], {"conditions": [{"column": col, "op": op, "value": value}]}, "t").df)


def test_dogru_toplam_her_isaretle_esit():
    d = tutarlar()
    assert (d.Net + d.Kdv != d["Brüt"]).sum() > 500  # veri hatayı gerçekten doğuruyor
    for op, beklenen in {"=": True, "<>": False, "<": False, ">": False, "<=": True, ">=": True}.items():
        assert (hesap(f"[Net]+[Kdv]{op}[Brüt]", d) == beklenen).all(), op
        assert (hesap(f"[Brüt]{op}[Net]+[Kdv]", d) == beklenen).all(), op


def test_bir_kurus_fark_gizlenmez():
    d = tutarlar()
    d["Brüt"] = [float(Decimal(str(x)) + Decimal("0.01")) for x in d["Brüt"]]
    assert hesap("[Net]+[Kdv]<[Brüt]", d).all() and hesap("[Net]+[Kdv]<>[Brüt]", d).all()
    assert not hesap("[Net]+[Kdv]=[Brüt]", d).any() and not hesap("[Net]+[Kdv]>=[Brüt]", d).any()
    assert suz(d.assign(F=hesap("[Net]+[Kdv]-[Brüt]", d)), "F", "ne", "0") == len(d)


def test_fark_sutunu_ve_suzgec():
    d = tutarlar()
    d["F"], d["T"] = hesap("[Net]+[Kdv]-[Brüt]", d), d.Net + d.Kdv
    assert (d.F == 0).all() and suz(d, "F", "ne", "0") == 0
    assert (hesap("-[Brüt]+([Net]+[Kdv])", d) == 0).all()
    assert suz(d, "T", "eq", "[Brüt]") == len(d) and suz(d, "T", "gt", "[Brüt]") == 0
    x = pd.DataFrame({"T": [4116.48 + 270.54, 4387.02, 4387.03, None]})
    assert [suz(x, "T", o, "4387,02") for o in ("eq", "ne", "gt", "ge", "lt", "le")] == [2, 2, 1, 3, 0, 2]


def test_olcut_ve_aralik():
    d = pd.DataFrame({"T": [4116.48 + 270.54, 4387.02, 4387.03]})
    assert hesap('EĞERSAY("BU"; "T"; 4387,02)', d).iloc[0] == 2 and hesap('EĞERSAY("BU"; "T"; ">=4387,02")', d).iloc[0] == 3
    r = ops.get("validate").run([d], {"checks": [{"check": "range", "column": "T", "min": "4387,02", "max": "5000"}]}, "t")
    assert not r.warnings


@pytest.mark.parametrize("a,b,ayni", [
    (0.1 + 0.2, 0.3, True), (1.1 * 3, 3.3, True), (-0.1 - 0.2, -0.3, True),
    (0.3, 0.30000000000001, False), (1.00000000000001, 1.0, False), (999.999999999999, 1000.0, False), (1e-20, 0.0, False),
    (1234567890123456.0, 1234567890123457.0, False), (100000000000000.0, 100000000000001.0, False),
    (np.nan, 1.0, False), (np.inf, np.inf, False), (np.inf, 1.0, False)])
def test_sinir(a, b, ayni):
    assert near15([a], [b])[0] == ayni and near15([b], [a])[0] == ayni


def test_uzun_kod_ve_bos_hucre():
    d = pd.DataFrame({"A": ["1234567890123456", "1234567890123456"], "B": ["1234567890123457", "1234567890123456"]})
    assert hesap("[A]=[B]", d).tolist() == [False, True]
    d = pd.DataFrame({"A": [1.0, None], "B": [1.0, 2.0]})
    assert hesap("[A]=[B]", d).tolist() == [True, False] and hesap("[A]<>[B]", d).tolist() == [False, True]
    assert hesap("[A]-[B]", d).iloc[0] == 0 and pd.isna(hesap("[A]-[B]", d).iloc[1])
