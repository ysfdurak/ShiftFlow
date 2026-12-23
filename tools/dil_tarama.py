"""İngilizce arayüz taraması: pencereleri İngilizce açar, ekranda Türkçe kalan metni listeler.

Ölçüt iki türlü: Türkçe harf içeren metin ya da kaynak kodda yazılı bir metnin olduğu gibi kalması
("Temizle", "Tip" gibi Türkçe harfsiz kelimeler ilk taramada bu ikincisi olmadığı için kaçmıştı).
Çıktı satırı: <pencere> :: <metin>. tests/test_ui_dil_tarama.py bunu izinli listeyle karşılaştırır.
Çalıştırma: QT_QPA_PLATFORM=offscreen python tools/dil_tarama.py
"""
import ast, pathlib
import re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import *
from PySide6.QtGui import QAction
from shiftflow.ui import dil
dil.set_language("en"); dil.install()
app = QApplication([])
ROOT = pathlib.Path(__file__).resolve().parents[1]
LITS = set()
for p in list((ROOT / "shiftflow/ui").glob("*.py")) + list((ROOT / "shiftflow/engine").glob("*.py")):
    if p.name in ("dil.py", "excel_en.py"):  # excel_en: İngilizce Excel etiketlerinin kendisi
        continue
    for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            s = n.value.strip()
            if 2 < len(s) < 400 and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{3}", s) and not re.fullmatch(r"[a-z_0-9.]+", s):
                LITS.add(s)
# İki harfli ya da küçük harfli kısa metinler LITS'e girmez ("Al" ve "hepsi" Windows denemesinde kaldı, 23 Aralık 2026)
KISA = {"al", "hepsi", "tümü", "yok", "var", "evet", "hayır", "iptal", "tamam", "sil"}
TR = re.compile(r"[çğışöüÇĞİŞÖÜ]")
seen=set()
def note(where, t):
    if not isinstance(t,str): return
    for line in t.split("\n"):
        s=re.sub(r'<[^>]+>','',line).strip()
        if not s or s in seen: continue
        if TR.search(s) or s in LITS or s.lower() in KISA:
            seen.add(s); print(where, "::", s[:150], flush=True)
def walk(obj, where):
    note(where+".title", obj.windowTitle())
    for wd in obj.findChildren(QWidget):
        for attr in ("text","toolTip","placeholderText","title","windowTitle","specialValueText"):
            f=getattr(wd,attr,None)
            if callable(f):
                try: note(where, f())
                except TypeError: pass
        if isinstance(wd, QTabWidget):
            for i in range(wd.count()): note(where, wd.tabText(i))
        if isinstance(wd, QComboBox) and wd.count() and wd.itemData(0) is not None:
            for i in range(wd.count()): note(where+".combo", wd.itemText(i))
        if isinstance(wd, QListWidget):
            for i in range(min(wd.count(),30)): note(where+".list", wd.item(i).text())
    for a in obj.findChildren(QAction): note(where, a.text()); note(where, a.toolTip())
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
def fake_exec(self):
    walk(self, type(self).__name__); return 0
QDialog.exec = fake_exec
from shiftflow.ui.main_window import MainWindow
from shiftflow.ui import dialogs as dlg
w = MainWindow(); w.show()
walk(w,"empty")
w.open_sample()
for key in dlg.STEP_DIALOGS:
    try: w.add_step(key)
    except Exception as e: print("ERR", key, e)
for key in dlg.DERIVED_DIALOGS:
    try: w.add_derived(key)
    except Exception as e: print("ERR", key, e)
from shiftflow.ui.source_dialogs import ImportDialog
d = ImportDialog(w, text="Ad\tAdet\nA\t1\nB\t2", name="deneme"); walk(d, "ImportDialog")
d = QProgressDialog("Rapor oluşturuluyor…", "İptal", 0, 0, w); walk(d, "QProgressDialog")
note("rapor", "Sayfalar: Satis") if dil.T("Sayfalar: Satis").startswith("Sayfalar") else None
for name in ("add_join","add_append","open_parameters","open_find","about"):
    try: getattr(w,name)()
    except Exception as e: print("ERR", name, e)
for name in dir(w):
    if name.startswith(("open_","show_")) and name not in ("open_sample","open_workflow","open_find","open_parameters","open_file"):
        f=getattr(w,name)
        if callable(f):
            try: f()
            except Exception as e: print("ERR", name, type(e).__name__, str(e)[:80])
try: w._welcome()
except Exception as e: print("ERR welcome", e)
walk(w,"main")
