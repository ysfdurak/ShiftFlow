"""Yardım → Geri bildirim ver: veri göndermez, kurum ayarı (geri-bildirim.json), iki dil."""
import json

from PySide6.QtWidgets import QLabel, QPushButton

from shiftflow.ui import dil, geri_bildirim as gb


def test_varsayilan_gelistiriciye(tmp_path):
    a = gb.ayar([tmp_path])
    assert a == {"adres": "", "kapali": False}
    assert gb.mailto(a).startswith("mailto:iletisim@ysfdurak.com?subject=")
    assert gb.github_url().startswith("https://github.com/ysfdurak/ShiftFlow/issues/new?title=")


def test_kurum_adresi_ve_kapali(tmp_path):
    (tmp_path / "geri-bildirim.json").write_text(json.dumps({"adres": " rapor@kurum.example "}), encoding="utf-8")
    a = gb.ayar([tmp_path])
    assert gb.mailto(a).startswith("mailto:rapor@kurum.example?")
    (tmp_path / "geri-bildirim.json").write_text('{"kapali": true}', encoding="utf-8")
    assert gb.ayar([tmp_path])["kapali"] is True
    (tmp_path / "geri-bildirim.json").write_text("bozuk", encoding="utf-8")
    assert gb.ayar([tmp_path])["kapali"] is False   # bozuk ayar varsayılana düşer


def test_pencere_kurum_adresinde_github_yok(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(gb, "ayar_klasorleri", lambda: [tmp_path])
    d = gb.goster(None)
    qtbot.addWidget(d)
    dugmeler = [b.text() for b in d.findChildren(QPushButton)]
    assert "GitHub’da konu aç" in dugmeler and "E-postayla gönder" in dugmeler
    assert any("iletisim@ysfdurak.com" in lb.text() for lb in d.findChildren(QLabel))
    (tmp_path / "geri-bildirim.json").write_text(json.dumps({"adres": "rapor@kurum.example"}), encoding="utf-8")
    d2 = gb.goster(None)
    qtbot.addWidget(d2)
    assert "GitHub’da konu aç" not in [b.text() for b in d2.findChildren(QPushButton)]
    assert not any("ysfdurak" in lb.text() for lb in d2.findChildren(QLabel))
    (tmp_path / "geri-bildirim.json").write_text('{"kapali": true}', encoding="utf-8")
    assert gb.goster(None) is None


def test_ingilizce_adres(monkeypatch, tmp_path):
    monkeypatch.setattr(dil, "LANG", "en")
    a = gb.ayar([tmp_path])
    assert gb.mailto(a).startswith("mailto:contact@ysfdurak.com?subject=")
