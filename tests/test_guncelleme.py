"""Yeni sürüm şeridi: izinsiz ağa çıkmaz, haftada bir bakar, atlanan sürümü sormaz, kurum kapatabilir."""
import json
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QSettings

from shiftflow.ui import dil, guncelleme as g


@pytest.fixture
def kur(qtbot, tmp_path):
    def yap(etiket="v3.16.0", surumum="3.15.0"):
        s = g.Serit()
        qtbot.addWidget(s)
        ist = []
        u = g.Guncelleme(s, QSettings(str(tmp_path / "a.ini"), QSettings.IniFormat), surumum=surumum,
                         oku=lambda sahip, bitti: (ist.append(1), bitti(etiket)), ac=lambda: ist.append("ac"))
        u.ist = ist
        return u
    return yap


def bas(u, ad):
    next(b for b in u.serit._dugmeler if b.text() == ad).click()


def test_izinsiz_aga_cikmaz(kur):
    u = kur()
    u.acilis()
    assert u.ist == [] and "Haftada bir" in u.serit.yazi.text() and not u.serit.isHidden()
    bas(u, "Hayır")
    assert u.serit.isHidden()
    u.acilis()
    assert u.ist == [] and u.serit.isHidden()   # bir kez sorulur


def test_evet_deyince_bakar_ve_haber_verir(kur):
    u = kur()
    u.acilis()
    bas(u, "Evet, bak")
    assert u.ist == [1]
    assert "3.16.0" in u.serit.yazi.text() and "3.15.0" in u.serit.yazi.text()
    bas(u, "İndirme sayfasını aç")
    assert u.ist == [1, "ac"]


def test_haftada_bir(kur):
    u = kur(etiket="v3.15.0")
    an = datetime(2026, 12, 24, 9)
    u.simdi = lambda: an
    u.izin_ver(True)
    assert u.serit.isHidden()                    # güncelse şerit çıkmaz
    for gun, beklenen in ((1, 1), (6, 1), (7, 2)):
        u.simdi = lambda gun=gun: an + timedelta(days=gun)
        u.acilis()
        assert len(u.ist) == beklenen, gun


def test_zaman_kaydi_bozuk_ya_da_ileri():
    an = datetime(2026, 12, 24)
    assert g.zamani_mi(None, an) and g.zamani_mi("bozuk", an) and g.zamani_mi("2027-05-01T00:00:00", an)
    assert not g.zamani_mi("2026-12-20T00:00:00", an)


def test_atlanan_surum_yeniden_sorulmaz_yenisi_sorulur(kur):
    u = kur()
    u.izin_ver(True)
    bas(u, "Bu sürümü atla")
    u.denetle()
    assert u.serit.isHidden()
    u.denetle(elle=True)                         # elle bakınca atlanan da söylenir
    assert "3.16.0" in u.serit.yazi.text()
    u.serit.hide()
    u.oku = lambda sahip, bitti: bitti("v3.17.0")
    u.denetle()
    assert "3.17.0" in u.serit.yazi.text()


@pytest.mark.parametrize("etiket", [None, "", "<b>9.9.9</b>", "v9", {"a": 1}])
def test_ag_yok_ya_da_garip_yanit(kur, etiket):
    u = kur(etiket=etiket)
    u.izin_ver(True)
    assert u.serit.isHidden() and u.settings.value("guncelleme/son") is None   # sessiz; sonraki açılışta yine dener
    u.denetle(elle=True)
    assert "denetlenemedi" in u.serit.yazi.text()


def test_surum_sayiyla_karsilastirilir(kur):
    u = kur(etiket="v3.9.0", surumum="3.15.0")   # metin olarak "3.9" > "3.15" çıkardı
    u.denetle(elle=True)
    assert "En güncel" in u.serit.yazi.text()


def test_kurum_kapatir(tmp_path):
    assert g.kapali([tmp_path]) is False
    (tmp_path / "guncelleme.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"kapali": True}).encode())  # Not Defteri BOM'u
    assert g.kapali([tmp_path]) is True


def test_pencerede_serit_ve_menu(qtbot, tmp_path, monkeypatch):
    from shiftflow.ui.main_window import MainWindow
    w = MainWindow()
    qtbot.addWidget(w)
    adlar = [a.text() for m in w.menuBar().actions() for a in m.menu().actions()]
    assert "Güncellemeleri denetle" in adlar and w.update_bar.isHidden()
    monkeypatch.setattr(g, "kapali", lambda *a: True)
    k = MainWindow()
    qtbot.addWidget(k)
    adlar = [a.text() for m in k.menuBar().actions() for a in m.menu().actions()]
    assert "Güncellemeleri denetle" not in adlar


def test_ingilizce(kur, monkeypatch):
    sozluk = dil.load()
    monkeypatch.setattr(dil, "LANG", "en")
    monkeypatch.setattr(dil, "_D", sozluk)
    u = kur()
    u.denetle(elle=True)
    assert u.serit.yazi.text().startswith("New version available: 3.16.0 (you have 3.15.0)")
    for ad in ("Evet, bak", "Hayır", "Daha sonra", "Bu sürümü atla", "İndirme sayfasını aç", "Haftada bir yeni sürüme bak"):
        assert ad in sozluk

