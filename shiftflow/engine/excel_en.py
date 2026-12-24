"""Excel çıktısının İngilizce sistem etiketleri (Toplam, Uyarılar, Rapor bilgisi…).

Masaüstü (Görünüm → English interface) ve tarayıcı demosu (?lang=en) aynı çeviriyi kullanır: iki arayüzün
Excel çıktısı eşit kalsın (kullanıcı kararı, 15 Aralık 2026). Veri ve sütun adları kullanıcınındır, çevrilmez.
Bu dosya tools/dil_tarama.py'de taranmaz: içindeki İngilizce metin zaten çevirinin kendisidir."""
from __future__ import annotations

import re

LABELS_EN = {"total": "Total", "grand_total": "Grand Total", "notes_sheet": "Warnings",
             "notes_head": ("Dataset", "Step", "Warning"), "info_sheet": "Report info",
             "info_head": ("Section", "Item", "Value"), "period": "Data period",
             "date": "d mmm yyyy"}  # 03/05/2001 ABD'de 5 Mart, İngiltere'de 3 Mayıs okunur; ay adla yazılır

# Adsız akışın rapor adı ve klasör seçilmemişse Belgeler'deki klasör (autorun.py)
REPORT, REPORT_FOLDER = "Report", "ShiftFlow Reports"

_INFO_EN = {"Rapor": "Report", "Oluşturuldu": "Created", "Kaynak": "Source", "Veri dönemi": "Data period",
            "Adım": "Step", "Doğrulama": "Validation", "yapıştırılan / örnek veri": "pasted / sample data",
            "Vardiya günü": "Shift day"}


def where_en(where: str) -> str:
    """Adım yeri İngilizcede: başlangıç → start, 3. adım → step 3."""
    return re.sub(r"(^|› )başlangıç$", r"\1start", re.sub(r"(^|› )(\d+)\. adım$", r"\1step \2", where))


# Hazır vardiya adlarının İngilizcesi (periods.shift_text); kullanıcının verdiği ad veridir, çevrilmez.
SHIFTS_EN = {"Gece": "Night", "Gündüz": "Day", "Akşam": "Evening", "Sabah": "Morning", "Tüm gün": "Whole day"}


def notes_en(notes, translate=None):
    """Uyarılar sayfası İngilizcede: adım yeri, uyarı metni arayüz sözlüğüyle (translate)."""
    t = translate or (lambda s: s)
    return [(ds, where_en(where), t(text)) for ds, where, text in notes]


def info_en(rows, translate=None):
    """Rapor bilgisi sayfasının sistem metinleri İngilizcede; adım etiketleri ve veri olduğu gibi kalır."""
    out = []
    for sec, item, val in rows:
        if translate and sec == "Adım":  # "Kaynak: satis (1 uyarı)": durum ayracı aşağıda çevrilir
            m = re.fullmatch(r"(.*) (\([^()]*\))", val, re.S)
            val = f"{translate(m.group(1))} {m.group(2)}" if m else translate(val)
        val = re.sub(r"\((\d+) uyarı\)$", lambda m: f"({m.group(1)} warning{'' if m.group(1) == '1' else 's'})",
                     re.sub(r"\(tamam\)$", "(ok)", re.sub(r"\(kapalı\)$", "(off)", val)))
        val = val.replace("aralık dışında (kırmızı): Excel satırı", "out of range (red): Excel row")
        out.append((_INFO_EN.get(sec, sec), _INFO_EN.get(item, where_en(item)), _INFO_EN.get(val, val)))
    return out
