"""Çıktıya yalnız özet seçildiğinde, özeti besleyen veri kümesinin uyarısı ve adımları da kitapta görünür.

Windows denemesi (15 Aralık 2026): ekranda "14 satırda sıfıra bölme oluştu" yazan adım 'Toplama' veri
kümesindeydi; çıktıda yalnız ondan türeyen sayfalar olduğu için 'Uyarılar' sayfasında yoktu."""
from pathlib import Path

import pytest
from openpyxl import load_workbook

from shiftflow.engine.session import Session

ORNEK = Path(__file__).resolve().parents[1] / "ornekler"


@pytest.fixture
def oturum():
    s = Session()
    s.load_workflow(str(ORNEK / "ornek_is_akisi.json"))
    for kaynak in ("Toplama", "Personel"):
        s.bind_source(kaynak, s.load_source_file(kaynak))
    return s


def test_girdi_uyarisi_ve_adimlari_kitapta(oturum, tmp_path):
    yol = tmp_path / "c.xlsx"
    oturum.export(str(yol), [("Vardiya x Bölge", "Vardiya")])
    kitap = load_workbook(yol)
    uyari = [r for r in kitap["Uyarılar"].iter_rows(values_only=True)]
    assert any(r[0] == "Toplama" and "sıfıra bölme" in r[2] for r in uyari)
    adim = [r[1] for r in kitap["Rapor bilgisi"].iter_rows(values_only=True) if r[0] == "Adım"]
    assert adim.index("Toplama › 2. adım") < adim.index("Detay › başlangıç") < adim.index("Vardiya x Bölge › başlangıç")
    assert kitap.sheetnames == ["Vardiya", "Uyarılar", "Rapor bilgisi"]  # yalnız seçilen sayfa dışa aktarılır


def test_her_veri_kumesi_bir_kez(oturum):
    sira = oturum.with_inputs(["Detay", "Toplama", "Ekip Özeti", "Detay"])
    assert sira == ["Toplama", "Personel", "Detay", "Ekip Özeti"]
