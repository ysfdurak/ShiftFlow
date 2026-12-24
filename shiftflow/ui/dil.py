"""Arayüz dili: Türkçe (varsayılan) ya da İngilizce.

Kaynak kod Türkçe kalır. İngilizce seçilince ``install()`` Qt'nin metin yazan yöntemlerini (QLabel.setText,
QPushButton(...), QMessageBox.warning, QMenu.addAction, setToolTip, setWindowTitle…) sarar; ekrana giden her metin
``T()`` ile sözlükten (``dil_en.tsv``) çevrilir. Türkçede hiçbir şey sarılmaz, uygulama eskisi gibi çalışır.

Çevrilmeyenler: kullanıcının verisi (tablo hücreleri, sütun adları, açılır liste değerleri: QComboBox ve QTableWidgetItem
bilerek sarılmaz; değerleri metniyle okunur), dosya adları ve sözlükte karşılığı olmayan her metin.

T() sırası (tarayıcı demosundaki web/i18n.js ile aynı mantık):
birebir → "&" kısayolu olmadan → HTML ise etiketler arası parçalar → şablon ({n} sayı, {q} tırnaklı ad) → satırlar →
" · " / " — " parçaları → cümleler → "a: b" → "@" kalıpları (adım özetlerindeki işleç sözcükleri).
Dil seçimi: Ayarlar (QSettings "ShiftFlow/DataStudio", "dil") ya da SHIFTFLOW_LANG ortam değişkeni.
"""

from __future__ import annotations

import os
import re
from functools import wraps
from pathlib import Path

from ..engine import io  # noqa: E402 - başlıksız sütun adı da dile göre

LANG = "tr"
_D: dict[str, str] = {}
_PHRASES: list[tuple[str, str]] = []
_INSTALLED = False

_NUM = r"(?<!\d)[-+−]?\d(?:[\d.,]*\d)?"
_Q = r"'[^'\n]{1,80}'"
_TOKEN = re.compile(rf"({_Q}(?:, {_Q})*)|{_NUM}(?:, {_NUM})*")


def load(path: Path | None = None) -> dict[str, str]:
    path = path or Path(__file__).with_name("dil_en.tsv")
    d = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        tr, en = line.split("\t", 1)
        d[tr.replace("\\n", "\n")] = en.replace("\\n", "\n")
    return d


def chosen_language(settings=None) -> str:
    env = os.environ.get("SHIFTFLOW_LANG", "").lower()
    if env in ("tr", "en"):
        return env
    if settings is not None:
        value = str(settings.value("dil", "tr") or "tr").lower()
        if value in ("tr", "en"):
            return value
    return "tr"


def set_language(lang: str, dictionary: dict[str, str] | None = None) -> None:
    global LANG, _D, _PHRASES
    LANG = "en" if lang == "en" else "tr"
    _D = (dictionary if dictionary is not None else load()) if LANG == "en" else {}
    io.set_header_language(LANG)
    _PHRASES = sorted(((k[1:], v) for k, v in _D.items() if k.startswith("@")), key=lambda kv: -len(kv[0]))


def _template(t: str):
    tokens = []

    def take(m):
        if m.group(1):
            tokens.append(("q", re.sub(r"'([^']*)'", lambda q: "'" + _D.get(q.group(1), q.group(1)) + "'", m.group(1))))
            return "{q}"
        tokens.append(("n", m.group(0)))
        return "{n}"

    key = _TOKEN.sub(take, t)
    if not tokens or key not in _D:
        return None
    every = {"n": [v for k, v in tokens if k == "n"], "q": [v for k, v in tokens if k == "q"]}
    left = {k: list(v) for k, v in every.items()}

    def put(m):  # {n2}: ikinci sayı. İngilizce söz dizimi sırayı değiştirince numara yazılır; numarasız olan soldan sağa dolar.
        k, no = m.group(1), m.group(2)
        if no:
            return every[k][int(no) - 1] if int(no) <= len(every[k]) else ""
        return left[k].pop(0) if left[k] else ""

    return re.sub(r"\{([nq])(\d?)\}", put, _D[key])


def _core(t: str, depth: int) -> str:
    if t in _D:
        return _D[t]
    if depth > 4:
        return t
    if "&" in t and "&&" not in t:
        plain = t.replace("&", "", 1)
        if plain in _D:
            return "&" + _D[plain]
    found = _template(t)
    if found is not None:
        return found
    if t[:2] in ("✖ ", "⚠ ", "✓ ", "• ", "— ", "· ", "▸ ") and len(t) > 2:  # durum işaretleri anahtarın parçası değil
        return t[:2] + _core(t[2:], depth + 1)
    if t.startswith("(kapalı) "):  # motorun kapalı adım etiketi
        return "(off) " + _core(t[9:], depth + 1)
    for tail in ("…", "...", " *", "  ⚠", " ⚠", "   →", " →"):  # menüde üç nokta, başlıkta kaydedilmedi işareti; Qt düğmede üç noktayı siler
        if t.endswith(tail) and len(t) > len(tail):
            inner = _core(t[: -len(tail)], depth + 1)
            if inner != t[: -len(tail)]:
                return inner + tail
    m = re.match(r"(\d+\. )(.+)", t, re.S)  # numaralı adım: "3. Filtre: …"
    if m:
        return m.group(1) + _core(m.group(2), depth + 1)
    m = re.fullmatch(r"(.+) \(adım (\d+)\)", t)  # pencere başındaki "Toplama (adım 4)": ad kullanıcının, çevrilmez
    if m:
        return f"{m.group(1)} (step {m.group(2)})"
    if "\n" in t:
        return "\n".join(_core(p, depth + 1) if p.strip() else p for p in t.split("\n"))
    if t.endswith((".", ":")) and len(t) > 1:
        inner = _core(t[:-1], depth + 1)
        if inner != t[:-1]:
            return inner + t[-1]
    for sep in (" · ", " — ", "; "):
        if sep in t:
            return sep.join(_core(p.strip(), depth + 1) if p.strip() else p for p in t.split(sep))
    parts = re.split(r"(?<=\.)(?<![Öö]rn\.)(?<!Ort\.)(?<!vb\.)\s+(?=[A-ZÇĞİÖŞÜ0-9])", t)
    if len(parts) > 1:
        def sentence(p):
            out = _core(p, depth + 1)
            if out == p and not p.endswith("."):  # sondaki nokta üst adımda ayrılmış olabilir
                with_dot = _core(p + ".", depth + 1)
                if with_dot != p + ".":
                    return with_dot[:-1] if with_dot.endswith(".") else with_dot
            return out
        return " ".join(sentence(p) for p in parts)
    i = t.find(": ")
    if i > 0:
        return _core(t[:i], depth + 1) + ": " + _core(t[i + 2:], depth + 1)
    out = t
    for k, v in _PHRASES:
        if k in out:
            out = out.replace(k, v)
    return out


def T(text):
    """Metni seçili dile çevirir; Türkçede ya da karşılığı yoksa olduğu gibi döner."""
    if LANG != "en" or not isinstance(text, str) or not text.strip():
        return text
    if "<" in text and ">" in text and re.search(r"<[a-zA-Z/][^>]*>", text):
        return "".join(p if p.startswith("<") else _wrap_ws(p) for p in re.split(r"(<[^>]+>)", text))
    return _wrap_ws(text)


def _wrap_ws(text):
    core = text.strip()
    if not core:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    return lead + _core(core, 0) + trail


def fields(text: str) -> str:
    """Dosya adı ve posta konusundaki yer tutucular arayüz dilinde: İngilizcede {flow} {date} {shift} (iki yazım da çalışır)."""
    from ..engine.excel_out import fields_en
    return fields_en(text) if LANG == "en" else text


# ---------------------------------------------------------------- Qt sarmalayıcıları
def _wrap_method(cls, name, positions=(0,), keywords=()):
    original = getattr(cls, name)
    if getattr(original, "_sf_dil", False):
        return

    @wraps(original)
    def wrapper(self, *args, **kwargs):
        args = list(args)
        for p in positions:
            if p < len(args) and isinstance(args[p], str):
                args[p] = T(args[p])
        for k in keywords:
            if isinstance(kwargs.get(k), str):
                kwargs[k] = T(kwargs[k])
        return original(self, *args, **kwargs)

    wrapper._sf_dil = True
    setattr(cls, name, wrapper)


def _wrap_static(cls, name, positions):
    original = getattr(cls, name)
    if getattr(original, "_sf_dil", False):
        return

    @wraps(original)
    def wrapper(*args, **kwargs):
        args = list(args)
        for p in positions:
            if p < len(args) and isinstance(args[p], str):
                args[p] = T(args[p])
        for k in ("caption", "title", "text", "label", "filter"):
            if isinstance(kwargs.get(k), str):
                kwargs[k] = T(kwargs[k])
        return original(*args, **kwargs)

    wrapper._sf_dil = True
    setattr(cls, name, staticmethod(wrapper))


def _wrap_init(cls, positions=(0,)):
    """Kurucudaki metin argümanı (QLabel("…"), QPushButton("…"))."""
    original = cls.__init__
    if getattr(original, "_sf_dil", False):
        return

    def __init__(self, *args, **kwargs):
        args = list(args)
        for p in positions:
            if p < len(args) and isinstance(args[p], str):
                args[p] = T(args[p])
        for k in ("text", "title"):
            if isinstance(kwargs.get(k), str):
                kwargs[k] = T(kwargs[k])
        original(self, *args, **kwargs)

    __init__._sf_dil = True
    cls.__init__ = __init__


def install() -> None:
    """İngilizce seçiliyse Qt metin yöntemlerini sarar. Türkçede bir şey yapmaz."""
    global _INSTALLED
    if LANG != "en" or _INSTALLED:
        return
    from PySide6 import QtGui, QtWidgets as W

    for cls in (W.QLabel, W.QPushButton, W.QCheckBox, W.QRadioButton, W.QToolButton, W.QGroupBox, W.QMenu,
                QtGui.QAction, W.QCommandLinkButton, W.QDockWidget, W.QToolBar):
        _wrap_init(cls)
    _wrap_method(W.QLabel, "setText")
    _wrap_method(W.QAbstractButton, "setText")
    _wrap_method(W.QAbstractButton, "setToolTip")
    _wrap_method(W.QGroupBox, "setTitle")
    for name in ("setWindowTitle", "setToolTip", "setStatusTip", "setWhatsThis"):
        _wrap_method(W.QWidget, name)
    for cls in (W.QLineEdit, W.QTextEdit, W.QPlainTextEdit):
        _wrap_method(cls, "setPlaceholderText")
    for name in ("setText", "setToolTip", "setStatusTip", "setIconText"):
        _wrap_method(QtGui.QAction, name)
    # Seçim kutusu: değer ayrıca saklanıyorsa (addItem(metin, değer)) görünen metin bir etikettir, çevrilir.
    # Değersiz öğeler (sütun ve veri kümesi adları) kullanıcı verisidir, dokunulmaz.
    original_add = W.QComboBox.addItem

    def combo_add(self, *args, **kwargs):
        args = list(args)
        if len(args) >= 2 and isinstance(args[0], str):
            args[0] = T(args[0])
        elif len(args) >= 3 and isinstance(args[1], str):  # (ikon, metin, değer)
            args[1] = T(args[1])
        return original_add(self, *args, **kwargs)

    combo_add._sf_dil = True
    W.QComboBox.addItem = combo_add
    _wrap_method(W.QAbstractSpinBox, "setSpecialValueText")
    _wrap_init(W.QProgressDialog, positions=(0, 1))  # (metin, iptal düğmesi)
    _wrap_method(W.QMenu, "addMenu")
    _wrap_method(W.QMenu, "addSection")
    _wrap_method(W.QMenu, "setTitle")
    _wrap_method(W.QMenu, "addAction")
    _wrap_method(W.QMenuBar, "addMenu")
    _wrap_method(W.QToolBar, "addAction")
    _wrap_method(W.QTabWidget, "addTab", positions=(1,))
    _wrap_method(W.QTabWidget, "insertTab", positions=(2,))
    _wrap_method(W.QTabWidget, "setTabText", positions=(1,))
    _wrap_method(W.QTabWidget, "setTabToolTip", positions=(1,))
    _wrap_method(W.QStatusBar, "showMessage")
    _wrap_method(W.QProgressDialog, "setLabelText")
    _wrap_method(W.QProgressDialog, "setCancelButtonText")
    _wrap_method(W.QMessageBox, "setWindowTitle")  # QMessageBox kendi yöntemini tanımlar; QWidget sarması yetmez
    _wrap_method(W.QMessageBox, "setText")
    _wrap_method(W.QMessageBox, "setInformativeText")
    _wrap_method(W.QMessageBox, "setDetailedText")
    _wrap_method(W.QMessageBox, "addButton")
    _wrap_method(W.QDialogButtonBox, "addButton")
    _wrap_method(W.QFormLayout, "addRow")
    _wrap_method(W.QFormLayout, "insertRow", positions=(1,))
    _wrap_method(W.QWizardPage, "setTitle")
    _wrap_method(W.QWizardPage, "setSubTitle")
    for name in ("information", "warning", "critical", "question", "about"):
        _wrap_static(W.QMessageBox, name, positions=(1, 2))
    for name in ("getText", "getItem", "getInt", "getDouble", "getMultiLineText"):
        _wrap_static(W.QInputDialog, name, positions=(1, 2))
    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
        _wrap_static(W.QFileDialog, name, positions=(1, 3))
    # Sabit başlıklı tablolar (adım listesi, geçmiş): yalnız sözlükte karşılığı olan başlık değişir.
    original_headers = W.QTableWidget.setHorizontalHeaderLabels

    def set_headers(self, labels):
        return original_headers(self, [T(x) if isinstance(x, str) else x for x in labels])

    set_headers._sf_dil = True
    W.QTableWidget.setHorizontalHeaderLabels = set_headers
    original_tree = W.QTreeWidget.setHeaderLabels

    def tree_headers(self, labels):
        return original_tree(self, [T(x) if isinstance(x, str) else x for x in labels])

    tree_headers._sf_dil = True
    W.QTreeWidget.setHeaderLabels = tree_headers
    _INSTALLED = True
