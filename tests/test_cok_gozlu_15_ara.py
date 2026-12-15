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
