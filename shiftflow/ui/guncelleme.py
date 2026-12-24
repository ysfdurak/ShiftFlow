"""Yeni sürüm haberi: ekranın üstünde ince bir şerit (pencere açmaz, çalışmayı bölmez).

Program kendiliğinden ağa çıkmaz. Önce sorar: "Haftada bir yeni sürüm var mı diye bakılsın mı?" Kullanıcı "Evet, bak"
demeden (ya da Yardım → "Güncellemeleri denetle"ye basmadan) hiçbir bağlantı kurulmaz. İzin varsa ``ARALIK_GUN`` günde bir
GitHub'dan yalnız son sürümün numarası OKUNUR; tablo, dosya, iş akışı ya da kullanım bilgisi gönderilmez. Program kendini
değiştirmez, indirme sayfasını önerir.

Kurum ayarı: ShiftFlow.exe'nin yanına ya da %LOCALAPPDATA%\\ShiftFlow klasörüne ``guncelleme.json`` → ``{"kapali": true}``
soruyu, denetimi ve menü öğelerini tümüyle kaldırır.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from .. import __version__
from . import dil
from .geri_bildirim import DEPO, ayar_klasorleri

ARALIK_GUN = 7  # projeler oturup kör testler bitince 1 yapılacak (karar 24 Aralık 2026)
GECIKME_MS = 8000
API = f"https://api.github.com/repos/{DEPO}/releases/latest"
SAYFA = f"https://github.com/{DEPO}/releases/latest"


def kapali(klasorler: list[Path] | None = None) -> bool:
    for k in klasorler or ayar_klasorleri():
        try:
            d = json.loads((Path(k) / "guncelleme.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            return d.get("kapali") is True
    return False


def surum(metin) -> tuple[int, int, int] | None:
    """'v3.16.0' → (3, 16, 0). Tanınmayan metin None: sayfadan ne gelirse gelsin şeride yalnız sayı yazılır."""
    m = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})", str(metin or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def yaz(s: tuple[int, int, int]) -> str:
    return ".".join(map(str, s))


def zamani_mi(son, simdi: datetime) -> bool:
    """Son denetimden ARALIK_GUN gün geçti mi? Kayıt yok, bozuk ya da ileri tarihliyse (saat değişmiş) evet."""
    try:
        gecen = simdi - datetime.fromisoformat(str(son))
    except (TypeError, ValueError):
        return True
    return gecen >= timedelta(days=ARALIK_GUN) or gecen < timedelta(0)


def agdan_oku(sahip: QObject, bitti) -> None:
    """Son sürüm etiketini okur; ``bitti(etiket | None)``. Ağ modülü ancak burada, izin verilince yüklenir."""
    from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxyFactory, QNetworkReply, QNetworkRequest
    QNetworkProxyFactory.setUseSystemConfiguration(True)  # kurum vekil sunucusu
    ag = QNetworkAccessManager(sahip)
    istek = QNetworkRequest(QUrl(API))
    istek.setRawHeader(b"User-Agent", b"ShiftFlow")
    istek.setRawHeader(b"Accept", b"application/vnd.github+json")
    istek.setTransferTimeout(10000)
    yanit = ag.get(istek)

    def tamam():
        etiket = None
        if yanit.error() == QNetworkReply.NetworkError.NoError:
            try:
                etiket = json.loads(bytes(yanit.readAll())).get("tag_name")
            except (ValueError, AttributeError):
                etiket = None
        yanit.deleteLater()
        ag.deleteLater()
        bitti(etiket)
    yanit.finished.connect(tamam)


class Serit(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("updateBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        self.yazi = QLabel()
        self.yazi.setWordWrap(True)
        lay.addWidget(self.yazi, 1)
        self._lay = lay
        self._dugmeler: list[QPushButton] = []
        self.hide()

    def goster(self, metin: str, *dugmeler) -> None:
        for b in self._dugmeler:
            self._lay.removeWidget(b)
            b.hide()
            b.deleteLater()
        self._dugmeler = []
        self.yazi.setText(metin)
        for ad, is_ in dugmeler:
            b = QPushButton(ad)
            b.clicked.connect(lambda _=False, f=is_: (self.hide(), f and f()))
            self._lay.addWidget(b)
            self._dugmeler.append(b)
        self.show()


class Guncelleme(QObject):
    """Şeridin davranışı. ``settings``: QSettings (guncelleme/izin, son, atla). ``oku``: ağ işlevi (testte sahtesi)."""

    def __init__(self, serit: Serit, settings, oku=agdan_oku, simdi=datetime.now, ac=None, surumum: str = __version__):
        super().__init__(serit)
        self.serit, self.settings, self.oku, self.simdi = serit, settings, oku, simdi
        self.ac = ac or (lambda: QDesktopServices.openUrl(QUrl(SAYFA)))
        self.surumum = surumum
        self.mesgul = False

    @property
    def izin(self) -> bool | None:
        return {"evet": True, "hayir": False}.get(str(self.settings.value("guncelleme/izin", "") or ""))

    def izin_ver(self, evet: bool) -> None:
        self.settings.setValue("guncelleme/izin", "evet" if evet else "hayir")
        if evet:
            self.denetle()

    def baslat(self, gecikme: int = GECIKME_MS) -> None:
        """Açılışta bir kez çağrılır (app.py). Kurum kapattıysa hiçbir şey yapmaz."""
        if not kapali():
            QTimer.singleShot(gecikme, self, self.acilis)

    def acilis(self) -> None:
        if self.izin is None:
            self.serit.goster("Haftada bir yeni sürüm var mı diye bakılsın mı? Yalnız sürüm numarası okunur; "
                              "tablolarınız ve kullanım bilginiz gönderilmez.",
                              ("Evet, bak", lambda: self.izin_ver(True)), ("Hayır", lambda: self.izin_ver(False)))
        elif self.izin and zamani_mi(self.settings.value("guncelleme/son"), self.simdi()):
            self.denetle()

    def denetle(self, elle: bool = False) -> None:
        if self.mesgul:
            return
        self.mesgul = True
        self.oku(self, lambda etiket: self._sonuc(etiket, elle))

    def _sonuc(self, etiket, elle: bool) -> None:
        self.mesgul = False
        son, ben = surum(etiket), surum(self.surumum)
        if son is None:
            # Otomatik denetim sessiz geçer ve tarih yazılmaz: internet gelince sonraki açılışta yeniden bakılır.
            if elle:
                self.serit.goster("Yeni sürüm denetlenemedi. İnternet bağlantınızı denetleyin; program internetsiz de çalışır.",
                                  ("Kapat", None))
            return
        self.settings.setValue("guncelleme/son", self.simdi().isoformat(timespec="seconds"))
        if ben is not None and son > ben:
            if elle or str(self.settings.value("guncelleme/atla", "") or "") != yaz(son):
                self.serit.goster(
                    dil.T("Yeni sürüm var: {yeni} (sizdeki {eski}). Yeni paketi indirip açın; iş akışlarınız ve ayarlarınız korunur.")
                    .replace("{yeni}", yaz(son)).replace("{eski}", self.surumum),
                    ("İndirme sayfasını aç", self.ac), ("Daha sonra", None),
                    ("Bu sürümü atla", lambda: self.settings.setValue("guncelleme/atla", yaz(son))))
        elif elle:
            self.serit.goster(dil.T("En güncel sürümü kullanıyorsunuz ({eski}).").replace("{eski}", self.surumum), ("Kapat", None))
