"""HAFTASAY ve HAFTANINGÜNÜ'nün tür numaraları Excel'deki gibi (29 Aralık 2026).

Excel'den yapıştırılan =HAFTASAY(A2) uyarısız ISO haftasına çevriliyordu: 1 Ocak 2027 Excel'de 1, ShiftFlow'da 53."""
import datetime as dt

import pandas as pd
import pytest

from shiftflow.engine import excel_formula as X
from shiftflow.engine import expression as E
from shiftflow.engine.errors import ShiftFlowError

GUN = pd.DataFrame({"T": pd.date_range("2023-12-25", "2032-01-10")})


def hesap(f, df=GUN):
    return list(E.evaluate(f, df, "t")[0])


def excel_haftasi(d, bas):
    """Tanımın kendisi: 1 Ocak 1. haftadadır; hafta, `bas` günü gelince artar (gün gün sayarak)."""
    g, h = dt.date(d.year, 1, 1), 1
    while g < d:
        g += dt.timedelta(1)
        h += g.weekday() == bas
    return h


@pytest.mark.parametrize("tur,bas", [(1, 6), (2, 0), (11, 0), (12, 1), (15, 4), (16, 5), (17, 6)])
def test_haftasay_turleri(tur, bas):
    df = GUN[GUN["T"].dt.year.isin([2026, 2027, 2028]) & (GUN["T"].dt.dayofyear.isin(range(1, 367, 5)) | (GUN["T"].dt.month == 1) | (GUN["T"].dt.month == 12))].reset_index(drop=True)
    assert hesap(f"HAFTASAY([T]; {tur})", df) == [excel_haftasi(t.date(), bas) for t in df["T"]]


def test_microsoft_ornegi_ve_iso():
    g = pd.DataFrame({"T": [pd.Timestamp(2012, 3, 9)]})
    assert [hesap(f, g)[0] for f in ("HAFTASAY([T]; 1)", "HAFTASAY([T]; 2)", "HAFTASAY([T])")] == [10, 11, 10]
    iso = [t.isocalendar()[1] for t in GUN["T"]]
    assert hesap("HAFTASAY([T])") == iso == hesap("HAFTASAY([T]; 21)") == hesap("ISOWEEKNUM([T])")   # eski akışlar değişmez


def test_haftanin_gunu_turleri():
    p = pd.DataFrame({"T": pd.date_range("2026-12-28", periods=7)})   # pazartesi … pazar
    for tur, b in {1: [2, 3, 4, 5, 6, 7, 1], 2: [1, 2, 3, 4, 5, 6, 7], 3: [0, 1, 2, 3, 4, 5, 6], 11: [1, 2, 3, 4, 5, 6, 7],
                   12: [7, 1, 2, 3, 4, 5, 6], 16: [3, 4, 5, 6, 7, 1, 2], 17: [2, 3, 4, 5, 6, 7, 1]}.items():
        assert hesap(f"HAFTANINGÜNÜ([T]; {tur})", p) == b, tur
    for f in ("HAFTANINGÜNÜ([T]; 5)", "HAFTASAY([T]; 3)"):
        with pytest.raises(ShiftFlowError):
            hesap(f, p)


@pytest.mark.parametrize("xl,sf,sablon", [
    ("=HAFTASAY(A2)", "HAFTASAY([Tarih]; 1)", "=WEEKNUM({Tarih})"), ("=HAFTASAY(A2;2)", "HAFTASAY([Tarih]; 2)", "=WEEKNUM({Tarih},2)"),
    ("=WEEKNUM(A2,2)", "HAFTASAY([Tarih]; 2)", "=WEEKNUM({Tarih},2)"), ("=ISOHAFTASAY(A2)", "HAFTASAY([Tarih])", "=ISOWEEKNUM({Tarih})"),
    ("=ISOWEEKNUM(A2)", "HAFTASAY([Tarih])", "=ISOWEEKNUM({Tarih})")])
def test_excelden_yapistirilan_hafta(xl, sf, sablon):
    c = X.letter_map(["Tarih"], "A")
    t = X.translate(xl, c, {}, None, 2)
    assert (t.formula, t.warnings) == (sf, [])
    assert X.to_template(xl, c, 2)[0] == sablon
