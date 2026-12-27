"""İngilizce arayüz, kaynak koddan (tools/dil_statik.py): ekrana giden her metnin sözlükte karşılığı var.

24 Aralık 2026'da gerçek Windows'ta "Rapor oluştur" pencerelerinde Türkçe kaldı; ekran taraması o pencereleri açmıyordu."""
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import dil_statik  # noqa: E402

from shiftflow.engine import autorun, periods  # noqa: E402
from shiftflow.ui import dil  # noqa: E402


@pytest.fixture
def en():
    dil.set_language("en")
    yield
    dil.set_language("tr")


def test_kaynak_koddaki_her_metnin_karsiligi_var(en):
    allowed = {line for line in (ROOT / "tests" / "dil_statik_izinli.txt").read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#")}
    found = {f"{file} :: " + text.replace("\n", "\\n") for text, file in dil_statik.scan().items()}
    assert not sorted(found - allowed), "dil_en.tsv'de karşılığı yok:\n" + "\n".join(sorted(found - allowed))
    assert not sorted(allowed - found), "izinli listede artık geçersiz satır:\n" + "\n".join(sorted(allowed - found))


def test_sozlukte_ulasilamayan_sablon_yok(en):
    """Anahtarda "30 gün" yazılıp koddaki sayı {n} olunca şablon hiç eşleşmiyordu (silme soruları Türkçe kalmıştı)."""
    dead = []
    for k in dil._D:
        if k.startswith(("@", "başlık:")) or not re.search(r"\{[nqst]\}|\d", k):
            continue
        sample = k.replace("{n}", "7").replace("{q}", "'Xx'").replace("{s}", "Xx").replace("{t}", "Xx")
        if not dil_statik.clean(dil.T(sample)):
            dead.append(k)
    assert not dead, dead


@pytest.mark.parametrize("tr, expected", [
    ("Picking için dosya", "File for Picking"),
    ("176 satırın alan sayısı başlıkla tutmuyor; ilk örnek: satır 4. Başlıkta 14 alan var (175 satırda fazla, 1 satırda eksik). Sütunlar kaymasın "
     "diye bu satırlar alınmadı: okunan 654, atlanan 176. Bütün sütunların toplamı bu satırlar kadar eksiktir.",
     "The field count of 176 rows does not match the header; first example: row 4. The header has 14 fields (too many in 175 rows, missing in 1). "
     "These rows were not loaded so that columns do not shift: read 654, skipped 176. The totals of all columns are short by these rows."),
    ("✖ Açık rapor bulunamadı", "✖ No open report found"),
    ("Dosya: staff_list.xlsx (son değişiklik 24 Dec 2026 13:22)", "File: staff_list.xlsx (last changed 24 Dec 2026 13:22)"),
    ("Vardiya günü 07:00'de başlar: ertesi gün 07:00'den önceki kayıtlar önceki güne sayıldı.",
     "The shift day starts at 07:00: records before 07:00 on the next day were counted in the previous day."),
    ("Çözülmesi gereken kaynak var: Picking (Açık rapor bulunamadı). Bu iş akışını ayrıca açıp Rapor oluştur'u çalıştırın.",
     "Sources need a decision: Picking (No open report found). Open this workflow separately and run Create report."),
    ("Tipi değişen: Adet (Sayı → Metin)", "Type changed: Adet (Number → Text)"),
    ("Birleştir (Sol birleştirme): Sicil = No", "Join (Left join): Sicil = No"),
    ("Dönem filtresi: Zaman seçili gün (07:00 → ertesi gün 07:00)", "Period filter: Zaman selected day (07:00 → next day 07:00)"),
    ("Bu adlarla sütun zaten var: Ad, Soyad. Farklı ad yazın.",
     "Columns with these names already exist: Ad, Soyad. Write different names."),
    ("1 satır", "1 row"),
    # Kullanıcının sütun adı çevrilmez, düğme adı çevrilir
    ("'Tarih' sütununda 12 değer sayı tipine çevrilemedi.", "12 values in column 'Tarih' could not be converted to number."),
    ("'Durum' kaynağının verisi yüklenmedi. 'Kaynakları bağla' ile dosya seçin.",
     "The data of source 'Durum' is not loaded. Choose a file with 'Link sources'."),
])
def test_parcali_iletilerin_butunu(en, tr, expected):
    assert dil.T(tr) == expected


def test_vardiya_adi_ingilizce_gorunur_kayit_ayni_kalir(en, qtbot, tmp_path, monkeypatch):
    """Posta ayarı ve arşiv vardiyayı asıl adıyla tutar; İngilizce pencerede kaydetmek anahtarı değiştirmemeli."""
    from shiftflow.engine.library import ReportLibrary
    from shiftflow.engine.workflow import Workflow
    from shiftflow.ui import stage_dialogs as sdlg

    wf = Workflow()
    wf.run_settings = {"mail": {"per_shift": {"Gece": {"to": "a@example.com", "cc": ""}}}}
    d = sdlg.ReportSettingsDialog(wf, shifts=periods.DEFAULT_SHIFTS)
    qtbot.addWidget(d)
    assert [d.per_shift.item(i, 0).text() for i in range(3)] == ["Night", "Day", "Evening"]
    assert d.settings_dict()["mail"]["per_shift"] == {"Gece": {"to": "a@example.com", "cc": ""}}
    assert d.dir.text().endswith("ShiftFlow Reports") and autorun.default_output_folder().endswith("ShiftFlow Reports")

    s = sdlg.ShiftSettingsDialog(ReportLibrary(str(tmp_path / "k.db")))
    qtbot.addWidget(s)
    assert s.table.item(0, 0).text() == "Night" and s.shifts() == periods.DEFAULT_SHIFTS
    s.table.item(0, 0).setText("Late")
    assert s.shifts()[0]["name"] == "Late"
