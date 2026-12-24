"""İngilizce arayüz, kaynak koddan: ekrana giden her Türkçe metnin sözlükte karşılığı var mı?

tools/dil_tarama.py pencereleri açıp ekrana bakar; açamadığı pencere (rapor oluşturma, kaynak denetimi, hata iletisi)
görünmez kalıyordu (gerçek Windows, 24 Aralık 2026). Bu tarama kodu okur, hangi pencerede durduğuna bakmaz:
  1. arayüzde Qt'ye verilen her metin (düğme, başlık, tablo başlığı, dosya penceresi…): çevrilmeden kalan her sözcük,
  2. arayüz ve motordaki bütün metinler: çeviriden sonra Türkçe harf kalan her ileti.
f-metindeki {ad} dört örnekle denenir (sayı, ad, tırnaklı ad, boş); biri çevriliyorsa geçer. Tırnak içindeki ad kullanıcının verisidir.
Çıktı: <dosya> :: <metin>. tests/test_dil_statik.py izinli listeyle karşılaştırır. Qt gerekmez.
Çalıştırma: python tools/dil_statik.py
"""
import ast
import itertools
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shiftflow.engine import expression as ex  # noqa: E402
from shiftflow.ui import dil  # noqa: E402

TR = re.compile("[çğışöüÇĞİŞÖÜ]")
QT = {"QLabel", "QPushButton", "QCheckBox", "QRadioButton", "QToolButton", "QGroupBox", "QMenu", "QAction", "QTableWidgetItem",
      "QProgressDialog", "addRow", "addTab", "setText", "setTitle", "setWindowTitle", "setToolTip", "setStatusTip",
      "setPlaceholderText", "addAction", "addMenu", "addSection", "showMessage", "information", "warning", "question",
      "critical", "about", "getText", "getItem", "getMultiLineText", "getInt", "getOpenFileName", "getOpenFileNames",
      "getSaveFileName", "getExistingDirectory", "setHorizontalHeaderLabels", "setHeaderLabels", "_help",
      "setInformativeText", "setDetailedText", "setSpecialValueText", "setSuffix", "setPrefix", "addButton", "setLabelText",
      "addItem", "addItems", "pick_file", "info", "ask", "T"}
# Sözlüğün kendisi, İngilizce Excel etiketleri ve tek kaynağı ortak paket olan dosya
ATLA = {"dil.py", "excel_en.py"}


def samples(node):
    """Metnin olası hâlleri; metin değilse boş."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        # "Eksik sütun: " + adlar: ekrana iki noktadan sonrası dolu gider, öyle denenir
        return [node.value + "Xx"] if node.value.endswith(": ") else [node.value]
    if isinstance(node, ast.JoinedStr):
        out = []
        holes = sum(not isinstance(v, ast.Constant) for v in node.values)
        for fills in itertools.product(("7", "Xx", "'Xx'", ""), repeat=min(holes, 5)):
            s, left = "", list(fills)
            for v in node.values:
                s += v.value if isinstance(v, ast.Constant) else ("Xx" if s.endswith("'") else left.pop(0) if left else "Xx")
            out.append(s)
        return out
    return []


def show(node):
    if isinstance(node, ast.Constant):
        return node.value
    return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)


def qt_texts(node):
    """Çağrının argümanındaki metinler: düz, liste, a if b else c, a or b, a + b."""
    if isinstance(node, (ast.List, ast.Tuple)):
        parts = node.elts
    elif isinstance(node, ast.IfExp):
        parts = [node.body, node.orelse]
    elif isinstance(node, ast.BoolOp):
        parts = node.values
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        parts = [node.left, node.right]
    else:
        yield node
        return
    for p in parts:
        yield from qt_texts(p)


def clean(t):
    """Kullanıcının adı ('…', "…", […], {…}) ve Türkçe Excel işlev adı (DÜŞEYARA) dışında Türkçe harf yok."""
    return not TR.search(re.sub(r"'[^']*'|\{[^}]*\}|\"[^\"]*\"|\[[^\]]*\]|\b[A-ZÇĞİÖŞÜ_.]{2,}\b", "", t))


def scan():
    dil.set_language("en")
    english = {v.strip() for v in dil._D.values()}
    names = {n.casefold() for n in list(ex.FUNCTIONS) + list(ex._ALIASES)}
    found = {}
    for p in sorted((ROOT / "shiftflow/ui").glob("*.py")) + sorted((ROOT / "shiftflow/engine").glob("*.py")):
        if p.name in ATLA:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        skip = set()
        for n in ast.walk(tree):  # dil başına ayrı tablosu olan imzalar ve arama kutusunun eş anlamlıları (ekrana yazılmaz)
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                target = n.targets[0] if isinstance(n, ast.Assign) else n.target
                if getattr(target, "id", "") in ("SIGNATURES", "ARG_EN", "_ALIASES", "KEYWORDS", "keywords"):
                    skip.update(id(a) for a in ast.walk(n))
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr):
                skip.add(id(n.body[0].value))  # belge metni
            if isinstance(n, ast.JoinedStr):
                skip.update(id(v) for v in n.values)
            if isinstance(n, ast.Call):
                name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                if name in ("compile", "startswith", "endswith", "sub", "split", "fullmatch", "search", "match", "findall"):
                    skip.update(id(a) for a in ast.walk(n) if isinstance(a, ast.Constant))
        for n in ast.walk(tree):
            if id(n) in skip:
                continue
            for s in [samples(n)]:
                if s and len(show(n)) > 3 and TR.search(s[0]):
                    if s[0].casefold() in names or re.fullmatch(r"[A-ZÇĞİÖŞÜ_.]+", s[0]):  # işlev adı
                        continue
                    if not any(clean(dil.T(x)) for x in s):
                        found.setdefault(show(n), p.name)
            if isinstance(n, ast.Call) and p.parent.name == "engine":  # Türkçe harfsiz ileti: "Referans: …", "Filtre yok"
                name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                if name.endswith("Error") or (name == "append" and getattr(getattr(n.func, "value", None), "attr", "")
                                              in ("messages", "warnings")):
                    for t in [x for a in n.args for x in qt_texts(a)]:
                        s = samples(t)
                        if s and re.search(r"[A-Za-z]{3}", show(t)) and all(dil.T(x) == x for x in s):
                            found.setdefault(show(t), p.name)
            if isinstance(n, ast.Call) and p.parent.name == "ui":
                name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                if name not in QT:
                    continue
                args = list(n.args) + [k.value for k in n.keywords]
                if name == "addItem" and len(args) > 1:
                    args = args[:1]  # ikinci argüman kayıtlı değer
                for a in args:
                    for t in qt_texts(a):
                        s = samples(t)
                        if not s or not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{2}", re.sub(r"<[^>]*>", "", show(t))):
                            continue
                        tr = dil.header if name in ("setHorizontalHeaderLabels", "setHeaderLabels") else dil.T
                        if all(tr(x) == x and x.strip() not in english for x in s):
                            found.setdefault(show(t), p.name)
    return found


if __name__ == "__main__":
    for text, file in scan().items():
        print(file, "::", text.replace("\n", "\\n"))
