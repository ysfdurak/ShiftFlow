"""Büyük WMS raporu bütçesi (denetim GH-004). Ölçüm aracı: tools/performans.py, sonuçlar: docs/PERFORMANS.md.

Bütçeler CI makinesine göre gevşek tutuldu: amaç ince ayar değil, 10 kat yavaşlamayı (ör. lxml'in paketten düşmesi,
satır satır Python döngüsüne dönen bir işlem) yakalamak.
"""
import os
import sys
import tempfile
import time
import tracemalloc

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import performans  # noqa: E402

from shiftflow.engine.excel_out import write_excel  # noqa: E402


def test_lxml_kurulu_openpyxl_hizli_yazar():
    import openpyxl
    assert openpyxl.LXML, "lxml yok: Excel çıktısı ~4 kat yavaşlar (requirements.in ve shiftflow.spec'i kontrol et)"


@pytest.mark.timeout(120)
def test_200_bin_satir_hesap_butcesi():
    r = performans.olc(200_000)
    assert r["hata"] == 0
    assert r["hesap_sn"] < 30, f"hesap {r['hesap_sn']:.1f} sn (yerelde ~3 sn)"
    assert r["tepe_mb"] < 1500, f"tepe bellek {r['tepe_mb']:.0f} MB"


@pytest.mark.timeout(180)
def test_30_bin_satir_excel_yazma_butcesi():
    toplama, pers = performans.sentetik(30_000)
    s = performans.akis(toplama, pers)
    s.run_all()
    df = s.result("Detay")
    with tempfile.TemporaryDirectory() as d:
        tracemalloc.start()
        t0 = time.perf_counter()
        write_excel(os.path.join(d, "cikti.xlsx"), [("Detay", df), ("Ekip Özeti", s.result("Ekip Özeti"))])
        sure = time.perf_counter() - t0
        _, tepe = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    assert sure < 60, f"Excel'e yazma {sure:.1f} sn (yerelde lxml ile ~3 sn)"
    assert tepe / 2**20 < 1500
