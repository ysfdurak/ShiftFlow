"""Excel çıktısının İngilizce sistem etiketleri (Toplam, Uyarılar, Rapor bilgisi…).

Masaüstü (Görünüm → English interface) ve tarayıcı demosu (?lang=en) aynı çeviriyi kullanır: iki arayüzün
Excel çıktısı eşit kalsın (kullanıcı kararı, 15 Aralık 2026). Veri ve sütun adları kullanıcınındır, çevrilmez.
Bu dosya tools/dil_tarama.py'de taranmaz: içindeki İngilizce metin zaten çevirinin kendisidir."""
from __future__ import annotations

import re

LABELS_EN = {"total": "Total", "grand_total": "Grand Total", "notes_sheet": "Warnings",
             "notes_head": ("Dataset", "Step", "Warning"), "info_sheet": "Report info",
             "info_head": ("Section", "Item", "Value"), "period": "Data period"}

_INFO_EN = {"Rapor": "Report", "Oluşturuldu": "Created", "Kaynak": "Source", "Veri dönemi": "Data period",
            "Adım": "Step", "Doğrulama": "Validation", "yapıştırılan / örnek veri": "pasted / sample data",
            "Vardiya günü": "Shift day"}


def where_en(where: str) -> str:
    """Adım yeri İngilizcede: başlangıç → start, 3. adım → step 3."""
    return re.sub(r"(^|› )başlangıç$", r"\1start", re.sub(r"(^|› )(\d+)\. adım$", r"\1step \2", where))


def notes_en(notes):
    """Uyarılar sayfasının 'Adım' sütunu İngilizcede."""
    return [(ds, where_en(where), text) for ds, where, text in notes]


def info_en(rows):
    """Rapor bilgisi sayfasının sistem metinleri İngilizcede; adım etiketleri ve veri olduğu gibi kalır."""
    out = []
    for sec, item, val in rows:
        val = re.sub(r"\((\d+) uyarı\)$", lambda m: f"({m.group(1)} warning{'' if m.group(1) == '1' else 's'})",
                     re.sub(r"\(tamam\)$", "(ok)", re.sub(r"\(kapalı\)$", "(off)", val)))
        val = val.replace("aralık dışında (kırmızı): Excel satırı", "out of range (red): Excel row")
        out.append((_INFO_EN.get(sec, sec), _INFO_EN.get(item, where_en(item)), _INFO_EN.get(val, val)))
    return out
