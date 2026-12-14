"""Yardım → Geri bildirim ver (portföy ortak deseni: ysfdurak.com/sablonlar/geri-bildirim).

Hiçbir veri göndermez: yalnız kullanıcının e-posta programını ya da GitHub'ı açar; tablo, dosya ya da iş akışı eklenmez.
Kurum ayarı: ShiftFlow.exe'nin yanına ya da %LOCALAPPDATA%\\ShiftFlow klasörüne ``geri-bildirim.json``:
``{"adres": "rapor@kurum.example"}`` kurumun adresine yönlendirir ve GitHub düğmesini gizler; ``{"kapali": true}`` menü
öğesini kaldırır. Dosya yoksa geri bildirim geliştiriciye (iletisim@ / contact@ysfdurak.com) gider.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import APP_NAME, __version__
from . import dil

DEPO = "ysfdurak/ShiftFlow"
VARSAYILAN = {"tr": "iletisim@ysfdurak.com", "en": "contact@ysfdurak.com"}
SORULAR = (
    "1. Bir hesapta, kuralda ya da raporda hata gördünüz mü? Hangi adımda, hangi değerlerle?\n"
    "2. Eksik bulduğunuz ya da kendi rapor akışınızla uyuşmayan bir adım var mı?\n"
    "3. İşinizde kullanır mıydınız, kullanmazsanız neden?"
)


def ayar_klasorleri() -> list[Path]:
    exe = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    yerel = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ShiftFlow"
    return [exe, yerel]


def ayar(klasorler: list[Path] | None = None) -> dict:
    """geri-bildirim.json'u sırayla arar; bozuk ya da yoksa varsayılan (geliştiriciye, açık)."""
    for k in klasorler or ayar_klasorleri():
        try:
            d = json.loads((Path(k) / "geri-bildirim.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            return {"adres": str(d.get("adres") or "").strip(), "kapali": d.get("kapali") is True}
    return {"adres": "", "kapali": False}


def adres(a: dict) -> str:
    return a["adres"] or VARSAYILAN["en" if dil.LANG == "en" else "tr"]


def govde() -> str:
    return dil.T(SORULAR) + f"\n\n\n— {APP_NAME} {__version__} · Windows"


def mailto(a: dict) -> str:
    konu = dil.T("ShiftFlow geri bildirimi")
    return f"mailto:{adres(a)}?subject={quote(konu)}&body={quote(govde())}"


def github_url() -> str:
    return f"https://github.com/{DEPO}/issues/new?title={quote(dil.T('ShiftFlow geri bildirimi'))}&body={quote(govde())}"


def goster(parent) -> QDialog | None:
    a = ayar()
    if a["kapali"]:
        return None
    kurum = bool(a["adres"])
    d = QDialog(parent)
    d.setWindowTitle("Geri bildirim ver")
    lay = QVBoxLayout(d)

    def yazi(t: str, kalin: bool = False) -> QLabel:
        lb = QLabel(t)
        lb.setWordWrap(True)
        lb.setMaximumWidth(480)
        if kalin:
            f = lb.font()
            f.setBold(True)
            lb.setFont(f)
        lay.addWidget(lb)
        return lb

    if kurum:
        yazi("Görüşünüzü ve karşılaştığınız sorunu kurumunuzdaki sorumluya iletin.")
    else:
        yazi("ShiftFlow açık beta aşamasında. Bir hesapta, kuralda ya da raporda hata, eksik bir adım ya da kendi rapor "
             "akışınızla uyuşmayan bir tercih görürseniz bilmek isterim.")
        yazi("Tablolarınız gönderilmez: uygulama hiçbir veri yollamaz; yalnız sizin yazdığınız mesaj kendi e-posta "
             "programınızdan ya da GitHub hesabınızdan gider.", kalin=True)
        yazi(SORULAR)
    durum = QLabel("")
    satir = QHBoxLayout()
    b_eposta = QPushButton("E-postayla gönder")
    b_eposta.setDefault(True)
    b_eposta.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(mailto(a))) or durum.setText(
        dil.T("Bağlantı açılamadı. Adresi kopyalayıp e-postanıza yapıştırın.")))
    satir.addWidget(b_eposta)
    if not kurum:
        b_gh = QPushButton("GitHub’da konu aç")
        b_gh.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(github_url())))
        satir.addWidget(b_gh)
    b_kop = QPushButton("Adresi kopyala")

    def kopyala():
        QGuiApplication.clipboard().setText(adres(a))
        durum.setText(dil.T("Adres kopyalandı"))
    b_kop.clicked.connect(kopyala)
    satir.addWidget(b_kop)
    lay.addLayout(satir)
    yazi(dil.T("E-posta programınız açılmazsa adres:") + " " + adres(a))
    lay.addWidget(durum)
    kapat = QPushButton("Kapat")
    kapat.clicked.connect(d.accept)
    alt = QHBoxLayout()
    alt.addStretch(1)
    alt.addWidget(kapat)
    lay.addLayout(alt)
    return d
