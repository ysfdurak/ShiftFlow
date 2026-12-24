"""Arayüz dili: Türkçe (varsayılan) ya da İngilizce.

Kaynak kod Türkçe kalır. İngilizce seçilince ``install()`` Qt'nin metin yazan yöntemlerini (QLabel.setText,
QPushButton(...), QMessageBox.warning, QMenu.addAction, setToolTip, setWindowTitle…) sarar; ekrana giden her metin
``T()`` ile sözlükten (``dil_en.tsv``) çevrilir. Türkçede hiçbir şey sarılmaz, uygulama eskisi gibi çalışır.

Çevrilmeyenler: kullanıcının verisi (tablo hücreleri, sütun adları, açılır liste değerleri: QComboBox ve QTableWidgetItem
bilerek sarılmaz; değerleri metniyle okunur), dosya adları ve sözlükte karşılığı olmayan her metin.

T() sırası (tarayıcı demosundaki web/i18n.js ile aynı mantık):
birebir → "&" kısayolu olmadan → HTML ise etiketler arası parçalar → şablon ({n} sayı, {q} tırnaklı ad) →
açık şablon ({s} tırnaksız ad ya da yol: olduğu gibi kalır; {t} içinde motor iletisi: o da çevrilir) → satırlar →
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
_OPEN: list[tuple[str, re.Pattern, list[str], str, str]] = []
_INSTALLED = False

_NUM = r"(?<!\d)[-+−]?\d(?:[\d.,]*\d)?"
_Q = r"(?<!\w)'[^'\n]{1,80}'"  # "07:00'de" ve "Excel'deki" içindeki kesme işareti tırnak değildir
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
    global LANG, _D, _PHRASES, _OPEN
    LANG = "en" if lang == "en" else "tr"
    _D = (dictionary if dictionary is not None else load()) if LANG == "en" else {}
    io.set_header_language(LANG)
    _PHRASES = sorted(((k[1:], v) for k, v in _D.items() if k.startswith("@")), key=lambda kv: -len(kv[0]))
    _OPEN = _open_templates(_D)


# Arkasından bu kelimeler gelen tırnaklı ad kullanıcının sütun, tablo ya da rapor adıdır: 'Tarih' sütunu 'Date' yazılmaz.
_USER_NAME = re.compile(r"\{q\}(?= (?:sütun|adlı|tablo|veri küme|kayna|sayı sütunu|bir tarih|rapor|arşiv|referans|değerlerinden))")


def _quoted_names(key: str, names: list[str]) -> list[str]:
    """Tırnaklı düğme ve menü adları çevrilir ('Rapor oluştur'), kullanıcının verdiği adlar çevrilmez."""
    user = {m.start() for m in _USER_NAME.finditer(key)}
    places = [m.start() for m in re.finditer(r"\{q\}", key)]
    return [n if at in user else re.sub(r"'([^']*)'", lambda q: "'" + _D.get(q.group(1), q.group(1)) + "'", n)
            for at, n in zip(places, names)]


def _open_templates(d: dict[str, str]):
    """{s} / {t} taşıyan girdiler: (metinde aranacak en uzun sabit parça, düzenli ifade, yer tutucular, İngilizcesi, anahtar).

    Sayı ve tırnaklı ad şablonla ({n}, {q}) bulunur; tırnaksız ad ("Toplama için dosya") onunla bulunamıyordu."""
    out = []
    for k, v in d.items():
        if "{s}" not in k and "{t}" not in k:
            continue
        parts = re.split(r"\{([nqst])\}", k)
        kinds = parts[1::2]
        rx = re.escape(parts[0])
        for kind, literal in zip(kinds, parts[2::2]):
            rx += {"n": rf"({_NUM}(?:, {_NUM})*)", "q": rf"({_Q}(?:, {_Q})*)"}.get(kind, "(.+?)") + re.escape(literal)
        out.append((max(parts[0::2], key=len), re.compile(rx, re.S if "\n" in k else 0), kinds, v, k))  # tek satırlık kalıp satır atlamaz
    return sorted(out, key=lambda o: -len(o[0]))


def _open_template(t: str, depth: int):
    for literal, rx, kinds, english, key in _OPEN:
        if literal not in t:
            continue
        m = rx.fullmatch(t)
        if m is None:
            continue
        every = {k: [_core(g, depth + 1) if kind == "t" else g for kind, g in zip(kinds, m.groups()) if kind == k]
                 for k in "nqst"}
        every["q"] = _quoted_names(key, every["q"])
        left = {k: list(v) for k, v in every.items()}
        return re.sub(r"\{([nqst])(\d?)\}",
                      lambda p: every[p.group(1)][int(p.group(2)) - 1] if p.group(2) else left[p.group(1)].pop(0), english)
    return None


def _template(t: str):
    tokens = []

    def take(m):
        if m.group(1):
            tokens.append(("q", m.group(1)))
            return "{q}"
        tokens.append(("n", m.group(0)))
        return "{n}"

    key = _TOKEN.sub(take, t)
    if not tokens or key not in _D:
        return None
    quoted = _quoted_names(key, [v for k, v in tokens if k == "q"])
    every = {"n": [v for k, v in tokens if k == "n"], "q": quoted}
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
    if found is None:
        found = _open_template(t, depth)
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
    for sep in (" · ", " — "):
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
    if "; " in t:  # cümlelerden sonra: noktalı virgül cümlenin içindedir
        return "; ".join(_core(p.strip(), depth + 1) if p.strip() else p for p in t.split("; "))
    i = t.find(": ")
    if i > 0:
        head = _D.get(t[:i + 1])  # etiket sözlükte iki noktasıyla durabilir: "Tüm sütunlar:"
        return (head or _core(t[:i], depth + 1) + ":") + " " + _core(t[i + 2:], depth + 1)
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
    out = _wrap_ws(text)
    return out if out == text else _PLURAL.sub(lambda m: m.group(0)[:-1], out)


# Türkçe "1 satır" şablondan "1 rows" çıkar; web/i18n.js'teki tekil kuralının aynısı
_PLURAL = re.compile(r"(?<![\d.,])1 (?:data warnings|rows|cells|columns|values|steps|warnings|keys|groups|files|errors|records"
                     r"|days|items|times|periods|minutes|more columns)\b")


def header(text: str) -> str:
    """Sabit tablo başlığı. "Durum", "Ad" gibi kelimeler kullanıcının sütun adı da olabilir; iletide çevrilmesinler
    diye sözlükte "başlık:" önekiyle durur."""
    return _D.get("başlık:" + text) or T(text)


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
    for cls in (W.QSpinBox, W.QDoubleSpinBox):
        _wrap_method(cls, "setSuffix")
        _wrap_method(cls, "setPrefix")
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
        return original_headers(self, [header(x) if isinstance(x, str) else x for x in labels])

    set_headers._sf_dil = True
    W.QTableWidget.setHorizontalHeaderLabels = set_headers
    original_tree = W.QTreeWidget.setHeaderLabels

    def tree_headers(self, labels):
        return original_tree(self, [header(x) if isinstance(x, str) else x for x in labels])

    tree_headers._sf_dil = True
    W.QTreeWidget.setHeaderLabels = tree_headers
    _INSTALLED = True
