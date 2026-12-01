"""Büyük WMS raporlarında süre ve bellek ölçümü (denetim GH-004).

Sentetik toplama raporu (her satır bir sipariş satırı) ve personel listesiyle, örnek iş akışının adımlarını
(filtre, hesap, koşullu sütun, birleştirme, pivot, gruplama, sıralama, Excel çıktısı) artan hacimlerde çalıştırır;
süreyi ve tepe belleği yazar. Sonuç tablosu docs/PERFORMANS.md'ye konur.

    python tools/performans.py                 # 50k, 200k, 500k satır
    python tools/performans.py --satir 100000  # tek hacim
    python tools/performans.py --excel         # Excel'e yazmayı da ölç (yavaş: openpyxl)
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import tracemalloc

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shiftflow.engine import Session  # noqa: E402


def sentetik(satir: int, personel: int = 400, tohum: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    r = np.random.default_rng(tohum)
    pno = r.integers(1, personel + 1, satir)
    hedef = r.integers(20, 120, satir)
    toplama = pd.DataFrame({
        "Sipariş No": [f"S{i:08d}" for i in range(satir)],
        "Personel No": [f"P{x:05d}" for x in pno],
        "Bölge": r.choice(["A", "B", "C", "D", "Soğuk", ""], satir, p=[.25, .25, .2, .15, .1, .05]),
        "Toplanan Adet": (hedef * r.uniform(.6, 1.3, satir)).round().astype(int),
        "Hedef Adet": hedef,
        "Hatalı Toplama": r.poisson(.3, satir),
        "Tarih": pd.Timestamp("2026-11-01") + pd.to_timedelta(r.integers(0, 30, satir), unit="D"),
    })
    pers = pd.DataFrame({
        "Personel No": [f"P{x:05d}" for x in range(1, personel + 1)],
        "Ad Soyad": [f"Çalışan {x}" for x in range(1, personel + 1)],
        "Vardiya": r.choice(["1", "2", "3"], personel),
        "Ekip Lideri": r.choice(["Ayşe", "Mehmet", "Şule", "İlker"], personel),
    })
    return toplama, pers


def akis(toplama: pd.DataFrame, pers: pd.DataFrame) -> Session:
    s = Session()
    s.add_source("Toplama", toplama)
    s.add_source("Personel", pers)
    s.add_step("Toplama", "filter", {"conditions": [{"column": "Bölge", "op": "not_empty"}], "mode": "and"})
    s.add_step("Toplama", "calc", {"name": "Gerçekleşme %", "formula": "[Toplanan Adet] / [Hedef Adet] * 100"})
    s.add_step("Toplama", "conditional", {"name": "Performans", "conditions": [{"column": "Gerçekleşme %", "op": "ge", "value": "100"}],
                                          "mode": "and", "then": "Hedefte", "else": "Hedef altı"})
    s.add_derived("Detay", "join", ["Toplama", "Personel"], {"how": "left", "left_keys": ["Personel No"], "right_keys": ["Personel No"],
                                                              "right_label": "Personel", "add_match_column": True})
    s.add_derived("Vardiya x Bölge", "pivot", ["Detay"], {"rows": ["Vardiya"], "columns": ["Bölge"],
                                                          "values": [{"column": "Toplanan Adet", "func": "sum"}], "totals": True})
    s.add_derived("Ekip Özeti", "group", ["Detay"], {"by": ["Ekip Lideri", "Vardiya"], "values": [
        {"column": "Toplanan Adet", "func": "sum"}, {"column": "Hedef Adet", "func": "sum"}, {"column": "Sipariş No", "func": "count", "name": "Sipariş Sayısı"}]})
    s.add_step("Ekip Özeti", "sort", {"keys": [{"column": "Toplanan Adet (Toplam)", "ascending": False}]})
    return s


def olc(satir: int, excel: bool = False) -> dict:
    toplama, pers = sentetik(satir)
    tracemalloc.start()
    t0 = time.perf_counter()
    s = akis(toplama, pers)
    hatalar = s.run_all()
    detay = s.result("Detay")
    t_hesap = time.perf_counter() - t0
    t_excel = None
    if excel:
        t1 = time.perf_counter()
        with tempfile.TemporaryDirectory() as d:
            with pd.ExcelWriter(os.path.join(d, "cikti.xlsx"), engine="openpyxl") as w:
                for ad in ("Detay", "Vardiya x Bölge", "Ekip Özeti"):
                    s.result(ad).to_excel(w, sheet_name=ad[:31], index=False)
        t_excel = time.perf_counter() - t1
    _, tepe = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"satir": satir, "hata": len(hatalar), "detay": len(detay), "hesap_sn": t_hesap, "excel_sn": t_excel, "tepe_mb": tepe / 2**20}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--satir", type=int, nargs="*", default=[50_000, 200_000, 500_000])
    a.add_argument("--excel", action="store_true")
    o = a.parse_args()
    print("| Satır | Hesap (sn) | Excel'e yazma (sn) | Tepe bellek (MB, Python) |")
    print("| ---: | ---: | ---: | ---: |")
    for n in o.satir:
        r = olc(n, o.excel)
        ex = f"{r['excel_sn']:.1f}" if r["excel_sn"] is not None else "—"
        print(f"| {n:,} | {r['hesap_sn']:.1f} | {ex} | {r['tepe_mb']:.0f} |".replace(",", "."))


if __name__ == "__main__":
    main()
