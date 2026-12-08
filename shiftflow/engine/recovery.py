"""Otomatik kayıt ve çökme sonrası kurtarma.

Kaydedilmemiş iş akışı birkaç saniyede bir bu bilgisayardaki gizli bir klasöre yazılır:
%LOCALAPPDATA%\\ShiftFlow\\kurtarma (Windows). Kaynak verisi de (yapıştırılan veya açık
Excel'den alınan tablolar dosyadan yeniden okunamayacağı için) yerel olarak saklanır.
Hiçbir şey ağa veya buluta gönderilmez.

Kullanıcı iş akışını kaydedince, yenisini açınca veya kaydetmeden çıkmayı seçince
kurtarma dosyaları silinir. Uygulama çökerse dosyalar kalır; bir sonraki açılışta
"kurtarılmış iş akışı" önerilir.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime

import pandas as pd

from .workflow import Workflow

VERSION = 1


def default_dir() -> str:
    base = os.environ.get("LOCALAPPDATA")
    root = os.path.join(base, "ShiftFlow") if base else os.path.join(os.path.expanduser("~"), ".shiftflow")
    return os.path.join(root, "kurtarma")


def _atomic_write(path: str, text: str):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


MAX_INSTANCES = 9
LOCK_NAME = ".kilit"


def _lock(path: str):
    """Dosyaya özel kilit koyar; açık dosya nesnesini döndürür (kapanınca ya da süreç ölünce kilit kalkar).
    Başka bir süreç tutuyorsa None."""
    fh = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fh
    except OSError:
        fh.close()
        return None


class Recovery:
    """Kurtarma klasörü bir ShiftFlow örneğine aittir (kilitle). Aynı anda ikinci bir ShiftFlow açılırsa
    kendi klasörünü (kurtarma_2, …) kullanır. Önceden ikisi aynı klasöre yazıyor, birinin temizliği
    ötekinin yedeğini siliyordu (8 Aralık 2026 Windows denemesi: günlükte 5–20 sn'de bir
    "Otomatik yedek alınamadı: FileExistsError/PermissionError/FileNotFoundError")."""

    def __init__(self, folder: str | None = None):
        self.base = folder or default_dir()
        self._own: str | None = None
        self._lock_fh = None
        self._pending_dir: str | None = None
        self._written_tokens: dict[str, int] = {}
        self._last_json: str | None = None

    # ------------------------------------------------------------------ sahiplik
    def _candidates(self) -> list[str]:
        return [self.base] + [f"{self.base}_{i}" for i in range(2, MAX_INSTANCES + 1)]

    def _claim(self) -> str | None:
        if self._own is None:
            for folder in self._candidates():
                try:
                    os.makedirs(folder, exist_ok=True)
                    fh = _lock(os.path.join(folder, LOCK_NAME))
                except OSError:
                    continue
                if fh is not None:
                    self._own, self._lock_fh = folder, fh
                    break
        return self._own

    def release(self):
        """Kilidi bırakır (uygulama kapanırken; testte çökmeyi taklit etmek için)."""
        if self._lock_fh is not None:
            try:
                self._lock_fh.close()
            except OSError:
                pass
        self._lock_fh, self._own = None, None

    @property
    def folder(self) -> str:
        return self._claim() or self.base

    @property
    def meta_path(self):
        return os.path.join(self.folder, "kurtarma.json")

    # ------------------------------------------------------------------ yazma
    def save(self, session, workflow_path: str | None = None) -> bool:
        """Değişiklik varsa yazar. Yazdıysa True. Kendi klasörü alınamazsa (9 örnek açık) yazmaz."""
        folder = self._claim()
        if folder is None:
            return False
        wf_json = session.workflow.to_json()
        # Karşılaştırma kayıt zamanı olmadan: to_dict() saniyeli "saved_at" taşır; iki çağrı saniye sınırını
        # geçince değişiklik yokken de "değişti" sanılıyordu (Windows CI'da ara sıra düşen test).
        d = session.workflow.to_dict()
        d.pop("saved_at", None)
        cmp = json.dumps(d, ensure_ascii=False, sort_keys=True, default=str)
        tokens = {n: session._tokens.get(n) for n in session.data}
        if cmp == self._last_json and tokens == self._written_tokens:
            return False
        os.makedirs(folder, exist_ok=True)
        files = {}
        for name, df in session.data.items():
            spec = session.workflow.sources.get(name)
            if spec is None or spec.archive or spec.reference_id:
                continue  # arşiv ve referans tablolar yeniden okunur
            fname = "veri_" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:12] + ".pkl"
            files[name] = fname
            if self._written_tokens.get(name) != tokens.get(name) or not os.path.exists(
                    os.path.join(folder, fname)):
                tmp = os.path.join(folder, fname + ".tmp")
                df.to_pickle(tmp)
                os.replace(tmp, os.path.join(folder, fname))
        _atomic_write(os.path.join(folder, "is_akisi.json"), wf_json)
        meta = {"version": VERSION, "saved_at": datetime.now().isoformat(timespec="seconds"),
                "workflow_path": workflow_path, "workflow_name": session.workflow.name,
                "datasets": len(session.workflow.datasets), "data": files}
        _atomic_write(os.path.join(folder, "kurtarma.json"), json.dumps(meta, ensure_ascii=False, indent=1))
        self._last_json, self._written_tokens = cmp, tokens
        return True

    @staticmethod
    def _empty(folder: str):
        """Klasördeki yedek dosyalarını siler; kilit dosyasına dokunmaz."""
        if not os.path.isdir(folder):
            return
        for name in os.listdir(folder):
            if name == LOCK_NAME:
                continue
            path = os.path.join(folder, name)
            try:
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            except OSError:
                pass

    def clear(self):
        self._last_json, self._written_tokens = None, {}
        own = self._claim()
        if own:
            self._empty(own)
        if self._pending_dir and self._pending_dir != own:
            fh = _lock(os.path.join(self._pending_dir, LOCK_NAME)) if os.path.isdir(self._pending_dir) else None
            if fh is not None:  # sahibi hâlâ kapalıysa silinir
                self._empty(self._pending_dir)
                fh.close()
        self._pending_dir = None

    # ------------------------------------------------------------------ okuma
    @staticmethod
    def _read_meta(folder: str) -> dict | None:
        try:
            with open(os.path.join(folder, "kurtarma.json"), encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            return None
        if meta.get("version") != VERSION or not meta.get("datasets"):
            return None
        if not os.path.exists(os.path.join(folder, "is_akisi.json")):
            return None
        return meta

    def pending(self) -> dict | None:
        """Kurtarılabilir bir oturum varsa bilgisini döndürür. Yalnız sahibi kapanmış (ya da çökmüş) klasörler
        sayılır; başka bir açık ShiftFlow'un o an yazdığı yedek önerilmez. Birden çoksa en yenisi."""
        own = self._claim()
        best, best_dir = None, None
        for folder in self._candidates():
            if not os.path.isdir(folder):
                continue
            fh = None
            if folder != own:
                fh = _lock(os.path.join(folder, LOCK_NAME))
                if fh is None:
                    continue  # başka bir açık ShiftFlow'un klasörü
            try:
                meta = self._read_meta(folder)
            finally:
                if fh is not None:
                    fh.close()
            if meta and (best is None or meta.get("saved_at", "") > best.get("saved_at", "")):
                best, best_dir = meta, folder
        self._pending_dir = best_dir
        return best

    def restore(self, session) -> list[str]:
        """İş akışını ve saklanan verileri oturuma yükler. Verisi gelmeyen kaynakları döndürür."""
        meta = self.pending()
        if meta is None:
            return []
        src = self._pending_dir or self.folder
        with open(os.path.join(src, "is_akisi.json"), encoding="utf-8") as fh:
            wf = Workflow.from_json(fh.read())
        session.workflow = wf
        session.data.clear()
        session._cache.clear()
        session._undo.clear()
        session._redo.clear()
        for name, fname in (meta.get("data") or {}).items():
            path = os.path.join(src, fname)
            if name in wf.sources and os.path.exists(path):
                try:
                    session._set_data(name, pd.read_pickle(path))  # yalnız bu uygulamanın yazdığı dosya
                except Exception:  # noqa: BLE001 - bozuk dosya: kaynak bağlanmamış kalır
                    pass
        session.dirty = True
        return [n for n in session.unbound_sources()
                if not (wf.sources[n].archive or wf.sources[n].reference_id)]
