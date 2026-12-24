"""Excel çıktısı: çok sayfalı tablo, gerçek Excel grafikleri ve şablona yazma.

Sayfa seçenekleri (iş akışındaki her çıktı satırında saklanır):
    {"dataset": "Ekip Özeti", "sheet": "Özet",
     "start_cell": "A5",              # şablonda tablonun başlayacağı hücre (varsayılan A1)
     "chart": {"type": "col",         # col (sütun), bar (yatay çubuk), line (çizgi), pie (pasta)
               "category": "Ekip Lideri",
               "values": ["Toplanan Adet (Toplam)"],   # boşsa: tüm sayısal sütunlar
               "title": "Ekiplere göre toplama",
               "position": "right"}}  # right | below

Şablon (iş akışı çıktı ayarlarında):
    {"path": "C:/.../vardiya_sablonu.xlsx",
     "cells": [{"sheet": "Kapak", "cell": "B2", "value": "{vardiya} vardiyası – {tarih}"}]}

Şablondaki biçimler, sütun genişlikleri, birleştirilmiş hücreler, koşullu
biçimlendirme ve FORMÜLLER korunur. Excel dosyayı açınca şablondaki
formüller yeni veriyle hesaplanır; böylece özet hücreleri şablonda formülle
kurulabilir. Uyarı: openpyxl şablondaki resimleri (logo) ve şablonda
hazır duran grafikleri koruyamaz; ShiftFlow'un eklediği grafikler sorunsuzdur.
"""

from __future__ import annotations

import math
import os
import re
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd

from .errors import ExportError, ShiftFlowError

TOTAL_LABEL = "Genel Toplam"
# Çıktıya yazılan sistem etiketleri; tarayıcı demosu İngilizcede bunları değiştirir (çok gözlü tarama M31,
# İngilizceleri web/sfweb.py'de: masaüstü dil taraması kaynak koddaki İngilizce metni "çevrilmemiş" sanmasın).
LABELS = {"total": "Toplam", "grand_total": TOTAL_LABEL, "notes_sheet": "Uyarılar",
          "notes_head": ("Veri kümesi", "Adım", "Uyarı"), "info_sheet": "Rapor bilgisi",
          "info_head": ("Bölüm", "Öğe", "Değer"), "period": "Veri dönemi", "date": "dd.mm.yyyy"}


_AVG_WORDS = ("ortalama", "ort.", "average", "mean")


def decimals(series, name=None) -> int:
    """Sütunun gösterilecek ondalık sayısı: veride gerçekten kaç ondalık varsa (en çok 4).

    YUVARLA(…; 3) sonucu Excel'de 2 ondalıkla (0,41) görünüyordu; yuvarlanmamış değerler ve
    ortalama sütunları (120,4625…) en çok 2 ondalıkla gösterilir (çok gözlü tarama M77)."""
    v = pd.to_numeric(series, errors="coerce").dropna()
    v = v[np.isfinite(v)]
    if not len(v):
        return 0
    k = 2
    for n in range(5):
        scaled = v * 10 ** n
        if (np.abs(scaled - np.round(scaled)) <= 1e-6 * np.maximum(1, np.abs(scaled))).all():
            k = n
            break
    name = str(series.name if name is None else name).lower()
    return min(k, 2) if any(w in name for w in _AVG_WORDS) else k


def number_format(series) -> str:
    k = decimals(series)
    return "#,##0" + ("." + "0" * k if k else "")
CHART_TYPES = {"col": "Sütun", "bar": "Yatay çubuk", "line": "Çizgi", "pie": "Pasta"}
MAX_CHART_POINTS = 200
_BAD_SHEET = re.compile(r"[\[\]\:\*\?\/\\]")


def safe_sheet_name(name: str, used: set[str]) -> str:
    base = _BAD_SHEET.sub("_", str(name)).strip("'") or "Sayfa"
    base = base[:31]
    candidate, n = base, 1
    while candidate.lower() in {u.lower() for u in used}:
        n += 1
        suffix = f" ({n})"
        candidate = base[: 31 - len(suffix)] + suffix
    used.add(candidate)
    return candidate


def template_warnings(path: str) -> list[str]:
    """Şablonda korunamayacak öğeleri bildirir."""
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except (OSError, zipfile.BadZipFile):
        return ["Şablon dosyası okunamadı (.xlsx olmalı)."]
    if any(n.startswith("xl/media/") for n in names):
        out.append("Şablondaki resimler (logo vb.) çıktıya taşınamaz.")
    if any(n.startswith("xl/charts/") for n in names):
        out.append("Şablonda hazır duran grafikler çıktıya taşınamaz; grafikleri ShiftFlow'un çıktı ayarlarından ekleyin.")
    if any(n.startswith("xl/pivotTables/") for n in names):
        out.append("Şablondaki Excel PivotTable'ları korunamaz.")
    if any(n.endswith("vbaProject.bin") for n in names):
        out.append("Şablondaki makrolar korunamaz.")
    return out


# Yer tutucuların İngilizce adları: İngilizce arayüz {flow} {date} {shift} gösterir; iki yazım da çalışır.
FIELDS_EN = {"flow": "akis", "date": "tarih", "shift": "vardiya", "time": "saat", "day": "gun", "month": "ay", "year": "yil",
             "period": "donem", "created": "olusturma"}


def fields_en(text: str) -> str:
    """"{akis} {tarih}" → "{flow} {date}" (İngilizce arayüzdeki varsayılan metinler)."""
    names = {tr: en for en, tr in FIELDS_EN.items()}
    return re.sub(r"\{(\w+)\}", lambda m: "{" + names.get(m.group(1), m.group(1)) + "}", text)


def fill_placeholders(text, context: dict | None):
    if not isinstance(text, str) or not context:
        return text
    return re.sub(r"\{(\w+)\}", lambda m: str(context.get(FIELDS_EN.get(m.group(1), m.group(1)), m.group(0))), text)


def _py(v):
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, float) and np.isnan(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime().replace(tzinfo=None)
    if isinstance(v, np.generic):
        v = v.item()
        if isinstance(v, float) and np.isnan(v):
            return None
    return v


def _metin(cell):
    """Veriden gelen "=" ile başlayan metni formül değil metin olarak yazar (formül enjeksiyonu).

    openpyxl "=" ile başlayan her dizeyi formül sayar; kaynak dosyadaki `=cmd|'/C calc'!A0` ya da
    `=HYPERLINK(...)` hücresi çıktıda çalışan formüle dönüşüyordu. Bilerek yazılan formüller
    (formül sütunu, SUBTOTAL) bu yoldan geçmez.
    """
    if isinstance(cell.value, str) and cell.value.startswith("="):
        cell.data_type = "s"
    return cell


def _cell_ref(ref: str) -> tuple[int, int]:
    from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
    try:
        col, row = coordinate_from_string((ref or "A1").strip().upper())
    except Exception as exc:
        raise ShiftFlowError(f"Hücre adresi anlaşılamadı: '{ref}' (örn. A5).") from exc
    return row, column_index_from_string(col)


COLORS = {"red": ("FFC7CE", "9C0006", "Kırmızı"), "green": ("C6EFCE", "006100", "Yeşil"),
          "yellow": ("FFEB9C", "9C5700", "Sarı"), "blue": ("DDEBF7", "1F4E78", "Mavi"),
          "gray": ("EDEDED", "404040", "Gri")}
RULE_OPS = {">": "greaterThan", "<": "lessThan", ">=": "greaterThanOrEqual", "<=": "lessThanOrEqual",
            "=": "equal", "<>": "notEqual"}


def _add_rules(ws, df, row0, col0, rules, warnings):
    """Koşullu renk (Excel'in kendi koşullu biçimlendirmesi; dosyada değer değişince renk de değişir)."""
    from openpyxl.formatting.rule import CellIsRule, FormulaRule
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    if not len(df):
        return
    cols = list(map(str, df.columns))
    last_row = row0 + len(df)
    for rule in rules:
        col = str(rule.get("column", ""))
        if col not in cols:
            if warnings is not None:
                warnings.append(f"Koşullu renk: '{col}' sütunu çıktıda yok; kural atlandı.")
            continue
        letter = get_column_letter(col0 + cols.index(col))
        fill_c, font_c, _ = COLORS.get(rule.get("color", "red"), COLORS["red"])
        fill = PatternFill("solid", start_color=fill_c, end_color=fill_c)
        font = Font(color=font_c)
        raw = str(rule.get("value", "")).strip()
        from .values import _parse_number_text
        num = _parse_number_text(raw) if raw else None
        val = str(num) if num is not None else '"' + raw.replace('"', '""') + '"'
        op = rule.get("op", ">")
        first, end_col = f"{letter}{row0 + 1}", get_column_letter(col0 + len(cols) - 1)
        if rule.get("whole_row"):
            sym = {"=": "=", "<>": "<>"}.get(op, op)
            rng = f"{get_column_letter(col0)}{row0 + 1}:{end_col}{last_row}"
            ref = f"${letter}{row0 + 1}"
            ws.conditional_formatting.add(rng, FormulaRule(formula=[f"{ref}{sym}{val}"], fill=fill, font=font))
        else:
            ws.conditional_formatting.add(f"{first}:{letter}{last_row}",
                                          CellIsRule(operator=RULE_OPS.get(op, "greaterThan"), formula=[val],
                                                     fill=fill, font=font))


# "/" ve "başına": birim başına oran (Adet/Saat, Kg/Adet); toplamı "Hata %" gibi anlamsızdır.
_NO_SUM_WORDS = ("%", "oran", "yüzde", "yuzde", "ortalama", "ort.", "ratio", "rate", "percent", "skor", "puan",
                 "başına", "basina", " per ")
# Formülü bilinmeyen (kaynaktan gelen) sütunda "Adet/Saat", "Kg/Adet": "/" sonrası tek birim sözcüğüyse orandır.
# "Giriş/Çıkış Adet" oran değildir, toplanır.
_UNIT_RATIO = re.compile(r"/\s*(saat|sa|dk|dakika|gün|gun|vardiya|kişi|kisi|personel|adet|koli|palet|sipariş|siparis|satır|"
                         r"satir|hafta|ay|m2|m²|m3|m³|hour|hr|h|min|day|shift|person|unit|piece|pcs|case|pallet|order|"
                         r"line|week|month)\s*(\(.*\))?$")
_ID_SUFFIX = (" no", "no", " id", "id", " kodu", " kod", " numarası", " numarasi")


def _summable(name, sums: dict | None = None) -> bool:
    """sums: formülü bilinen sütunlar için {ad: toplanır mı} (Session.column_sums); ada göre karar yerine geçer.

    Toplamı anlamlı sütun mu? Yüzde/oran/ortalama, birim başına oran (Adet/Saat) ve kimlik
    (No, ID, Kod) sütunları toplanmaz: önceden 'Gerçekleşme %' ve 'Adet/Saat' toplanıp anlamsız
    sayılar (385,50; 21.597,7) yazılıyordu."""
    if sums and str(name) in sums:
        return sums[str(name)]
    low = str(name).strip().lower()
    if any(w in low for w in _NO_SUM_WORDS) or _UNIT_RATIO.search(low):
        return False
    return not any(low == s.strip() or low.endswith(s) for s in _ID_SUFFIX)


_YEAR_NAMES = {"yıl", "yil", "year"}


def year_columns(df: pd.DataFrame, extra=()) -> set[str]:
    """Binlik ayırıcısız yazılacak yıl sütunları: '2.026' değil 2026 (çok gözlü tarama M44).

    Yalnız adı yıl olan ya da YIL()/YEAR() formülüyle üretilen (extra) tam sayı sütunları; değerler
    1000–9999 arasında olmalı. Adet gibi sayılar binlik ayırıcıyla kalır."""
    out = set()
    for c in df.columns:
        s = df[c]
        if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
            continue
        if str(c) not in extra and str(c).strip().lower() not in _YEAR_NAMES:
            continue
        v = s.dropna()
        if len(v) and (v % 1 == 0).all() and v.between(1000, 9999).all():
            out.add(str(c))
    return out


def _add_totals(ws, df, row0, col0, label: str = "Toplam", skip=(), sums=None):
    """Tablonun altına toplam satırı: ALTTOPLAM(109; …) — Excel'de filtrelenince yalnız görünenleri toplar."""
    from openpyxl.styles import Border, Font, Side
    from openpyxl.utils import get_column_letter
    if not len(df):
        return
    # Toplanacak sayı sütunu yoksa (personel listesi gibi) boş "Toplam" satırı yazılmaz (M40).
    if not any(pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
               and _summable(c, sums) and str(c) not in skip for c in df.columns):
        return
    r = row0 + len(df) + 1
    first, last = row0 + 1, row0 + len(df)
    bold, top = Font(bold=True), Border(top=Side(style="thin"))
    label_done = False
    for j, c in enumerate(df.columns):
        cell = ws.cell(row=r, column=col0 + j)
        s = df[c]
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            if not _summable(c, sums) or str(c) in skip:
                cell.border = top
                continue
            L = get_column_letter(col0 + j)
            cell.value = f"=SUBTOTAL(109,{L}{first}:{L}{last})"
            cell.number_format = number_format(s)
        elif not label_done:
            cell.value = label
            label_done = True
        cell.font, cell.border = bold, top


def _write_formulas(ws, df: pd.DataFrame, row0: int, col0: int, formulas: dict):
    """'Excel'de hesaplanacak' sütunlara her satır için Excel formülü yazar (Excel açınca hesaplar)."""
    from openpyxl.utils import get_column_letter

    from .excel_formula import render_template
    letters = {str(c): get_column_letter(col0 + j) for j, c in enumerate(df.columns)}
    for name, tpl in formulas.items():
        if name not in letters:
            continue
        j = list(map(str, df.columns)).index(name)
        for i in range(len(df)):
            r = row0 + 1 + i
            c = ws.cell(row=r, column=col0 + j, value=render_template(tpl, letters, r))
            c.number_format = "General"


def _write_table(ws, df: pd.DataFrame, row0: int, col0: int, styled: bool, clear: bool,
                 plain=(), grand_total: str = TOTAL_LABEL, date: str = "dd.mm.yyyy"):
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    ncols = df.shape[1]
    if clear and ws.max_row >= row0:
        for r in ws.iter_rows(min_row=row0, max_row=ws.max_row, min_col=col0, max_col=col0 + max(ncols, 1) - 1):
            for c in r:
                if not isinstance(c.value, str) or not c.value.startswith("="):
                    c.value = None
    fill = PatternFill("solid", fgColor="DDE7F0")
    for j, name in enumerate(df.columns):
        head = str(name)
        if grand_total != TOTAL_LABEL and (head == TOTAL_LABEL or head.endswith(" | " + TOTAL_LABEL)):
            head = head[: -len(TOTAL_LABEL)] + grand_total
        c = _metin(ws.cell(row=row0, column=col0 + j, value=head))
        if styled:
            c.font = Font(bold=True)
            c.fill = fill
    date_cols = {j for j, c in enumerate(df.columns) if pd.api.types.is_datetime64_any_dtype(df[c])}
    has_time = {j for j in date_cols if (df.iloc[:, j].dropna().dt.floor("D") != df.iloc[:, j].dropna()).any()}
    num_fmt = {}
    for j, c in enumerate(df.columns):
        s = df.iloc[:, j]
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            vals = s.dropna()
            num_fmt[j] = "0" if str(c) in plain else number_format(vals)
    for i, row in enumerate(df.itertuples(index=False), start=1):
        for j, v in enumerate(row):
            c = _metin(ws.cell(row=row0 + i, column=col0 + j, value=_py(v)))
            if c.value is None:
                continue
            if j in date_cols:
                c.number_format = f"{date} hh:mm" if j in has_time else date
            elif j in num_fmt and c.number_format == "General":
                c.number_format = num_fmt[j]
    if styled:
        ws.freeze_panes = ws.cell(row=row0 + 1, column=col0)
        if len(df):
            # Pivot/grup "Genel Toplam" satırı filtre aralığına girmez: Excel'de sıralanınca
            # toplam verinin arasına karışıyordu (çok gözlü tarama M12). Satır kalın yazılır.
            total = str(df.iloc[-1, 0]) == TOTAL_LABEL
            last = row0 + len(df) - (1 if total and len(df) > 1 else 0)
            ws.auto_filter.ref = f"{get_column_letter(col0)}{row0}:{get_column_letter(col0 + ncols - 1)}{last}"
            if total:
                if grand_total != TOTAL_LABEL:
                    ws.cell(row=row0 + len(df), column=col0).value = grand_total
                for j in range(ncols):
                    ws.cell(row=row0 + len(df), column=col0 + j).font = Font(bold=True)
        filt = 3 if len(df) else 0  # filtre oku başlık hücresinde ~3 karakter yer kaplar
        for j, col in enumerate(df.columns):
            sample = [_shown_len(v, num_fmt.get(j)) for v in df[col].head(200) if not pd.isna(v)]
            head = len(str(col)) * 1.1 + filt  # başlık kalın yazılır
            width = max([head] + [x + 2 for x in sample])
            ws.column_dimensions[get_column_letter(col0 + j)].width = min(max(math.ceil(width), 8), 50)


def _shown_len(v, fmt) -> int:
    """Hücrede görünen metnin yaklaşık uzunluğu (binlik ayırıcı ve ondalıklar dahil)."""
    if fmt and isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            k = len(fmt.split(".")[1]) if "." in fmt else 0
            return len(f"{v:,.{k}f}")
        except (TypeError, ValueError):
            pass
    return len(str(v))


def _add_chart(ws, df: pd.DataFrame, row0: int, col0: int, spec: dict, sheet_label: str, warnings: list):
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    from openpyxl.utils import get_column_letter

    cols = [str(c) for c in df.columns]
    cat = spec.get("category") or (cols[0] if cols else None)
    if cat not in cols:
        warnings.append(f"{sheet_label}: grafik için '{cat}' sütunu yok; grafik eklenmedi.")
        return
    wanted = spec.get("values") or [c for c in cols if c != cat and pd.api.types.is_numeric_dtype(df[c])]
    values = [v for v in wanted if v in cols and v != cat]
    missing = [v for v in wanted if v not in cols]
    if missing:
        warnings.append(f"{sheet_label}: grafikte bulunamayan sütunlar atlandı: {', '.join(missing)}")
    if spec.get("exclude_total", True):
        values = [v for v in values if v != TOTAL_LABEL and not v.endswith("| " + TOTAL_LABEL)]
    values = [v for v in values if pd.api.types.is_numeric_dtype(df[v])]
    if not values:
        warnings.append(f"{sheet_label}: grafik için sayısal değer sütunu yok; grafik eklenmedi.")
        return
    n = len(df)
    if spec.get("exclude_total", True) and n and str(df[cat].iloc[-1]) == TOTAL_LABEL:
        n -= 1
    if n == 0:
        warnings.append(f"{sheet_label}: tablo boş olduğu için grafik eklenmedi.")
        return
    if n > MAX_CHART_POINTS:
        warnings.append(f"{sheet_label}: grafik ilk {MAX_CHART_POINTS} satırla sınırlandı ({n} satır var).")
        n = MAX_CHART_POINTS
    typ = spec.get("type", "col")
    if typ == "pie":
        ch = PieChart()
        values = values[:1]
    elif typ == "line":
        ch = LineChart()
    else:
        ch = BarChart()
        ch.type = "bar" if typ == "bar" else "col"
    ch.title = spec.get("title") or (values[0] if len(values) == 1 else sheet_label)
    ch.width, ch.height = (22 if n > 12 else 16), (10 if typ != "bar" else max(8, min(25, n * max(0.6, 0.3 + 0.2 * len(values)))))
    cat_idx = col0 + cols.index(cat)
    cats = Reference(ws, min_col=cat_idx, min_row=row0 + 1, max_row=row0 + n)
    for v in values:
        idx = col0 + cols.index(v)
        ch.add_data(Reference(ws, min_col=idx, min_row=row0, max_row=row0 + n), titles_from_data=True)
    ch.set_categories(cats)
    if typ != "pie":
        # openpyxl eksenleri varsayılan olarak "silinmiş" yazar; gerçek Excel'de eksen etiketleri
        # görünmüyordu (LibreOffice gösterdiği için testte fark edilmedi).
        ch.x_axis.delete = False
        ch.y_axis.delete = False
    if typ != "pie" and len(values) == 1:
        ch.legend = None
    # openpyxl "overlay" yazmayınca gerçek Excel başlığı ve göstergeyi çubukların üstüne bindiriyor
    # (22 Aralık 2026 Windows denemesi; LibreOffice ayrı çizdiği için testte görünmüyordu).
    if ch.title is not None:
        ch.title.overlay = False
    if ch.legend is not None:
        ch.legend.overlay = False
    if spec.get("position") == "below":
        anchor = f"{get_column_letter(col0)}{row0 + len(df) + 3}"
    else:
        # Başlık satırı dondurulur; grafik oradan başlarsa bölme çizgisi grafik başlığının üstünden geçer
        anchor = f"{get_column_letter(col0 + len(cols) + 1)}{row0 + 1}"
    ws.add_chart(ch, anchor)


NOTES_SHEET = "Uyarılar"


def _add_notes_sheet(wb, used: set, notes: list, warnings: list, labels: dict = LABELS):
    """Açık kalan veri uyarılarını (farklı yazılışlar) ayrı sayfaya yazar: okuyan kişi Excel'de de görsün."""
    from openpyxl.styles import Font, PatternFill
    ws = wb.create_sheet(safe_sheet_name(labels["notes_sheet"], used))
    fill = PatternFill("solid", fgColor="FCE9C8")
    for j, h in enumerate(labels["notes_head"], start=1):
        c = ws.cell(row=1, column=j, value=h)
        c.font, c.fill = Font(bold=True), fill
    for i, (ds, step, text) in enumerate(notes, start=2):
        _metin(ws.cell(row=i, column=1, value=str(ds)))
        _metin(ws.cell(row=i, column=2, value=str(step)))
        _metin(ws.cell(row=i, column=3, value=str(text)))
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 110
    warnings.append(f"{len(notes)} veri uyarısı '{ws.title}' sayfasına yazıldı.")


def _add_info_sheet(wb, used: set, info: list, labels: dict):
    """Rapor bilgisi: oluşturma anı, kaynak, veri dönemi, adımlar, aralık dışı satırlar (M15, M16)."""
    from openpyxl.styles import Alignment, Font, PatternFill
    ws = wb.create_sheet(safe_sheet_name(labels["info_sheet"], used))
    fill = PatternFill("solid", fgColor="DDE7F0")
    for j, h in enumerate(labels["info_head"], start=1):
        c = ws.cell(row=1, column=j, value=h)
        c.font, c.fill = Font(bold=True), fill
    for i, (sec, item, val) in enumerate(info, start=2):
        _metin(ws.cell(row=i, column=1, value=str(sec)))
        _metin(ws.cell(row=i, column=2, value=str(item)))
        _metin(ws.cell(row=i, column=3, value=str(val))).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 100
    ws.freeze_panes = "A2"


def write_excel(path: str, sheets: list, protected_paths=(), template: dict | None = None,
                context: dict | None = None, warnings: list | None = None, notes: list | None = None,
                labels: dict | None = None, info: list | None = None, period: str | None = None) -> list[str]:
    """Veri kümelerini sayfalara yazar. Yazılan sayfa adlarını döner.

    sheets: [(sayfa adı, tablo)] veya [(sayfa adı, tablo, seçenekler)].
    notes: [(veri kümesi, adım, uyarı)] — varsa ayrı "Uyarılar" sayfasına yazılır.
    labels: sistem etiketleri (Toplam, Genel Toplam, Uyarılar); varsayılan Türkçe (LABELS).
    info: [(bölüm, öğe, değer)] — varsa "Rapor bilgisi" sayfası. period: veri dönemi; sayfaların alt bilgisine yazılır.
    """
    labels = {**LABELS, **(labels or {})}
    from openpyxl import Workbook, load_workbook

    warnings = warnings if warnings is not None else []
    if not sheets:
        raise ExportError("Dışa aktarılacak veri kümesi seçilmedi.")
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    target = os.path.normcase(os.path.abspath(path))
    for p in protected_paths:
        if p and os.path.normcase(os.path.abspath(p)) == target:
            raise ExportError("Çıktı dosyası bir kaynak veya şablon dosyasıyla aynı. Kaynak dosyalar korunur; "
                              "farklı bir dosya adı seçin.")
    tpath = (template or {}).get("path")
    if tpath:
        if not os.path.exists(tpath):
            raise ExportError(f"Şablon dosyası bulunamadı: {tpath}")
        try:
            wb = load_workbook(tpath)
        except Exception as exc:
            raise ExportError("Şablon dosyası açılamadı (.xlsx olmalı, parola korumasız).", detail=str(exc)) from exc
        warnings.extend(template_warnings(tpath))
        used = set(wb.sheetnames)
        fresh = False
    else:
        wb = Workbook()
        used = set()
        fresh = True
    default_ws = wb.active if fresh else None
    written = []
    for item in sheets:
        name, df = item[0], item[1]
        opts = item[2] if len(item) > 2 and item[2] else {}
        in_template = bool(tpath) and name in wb.sheetnames
        if in_template:
            ws, sname = wb[name], name
        else:
            sname = safe_sheet_name(name, used)
            if default_ws is not None:
                ws = default_ws
                ws.title = sname
                default_ws = None
            else:
                ws = wb.create_sheet(sname)
        row0, col0 = _cell_ref(opts.get("start_cell", "A1")) if in_template else (1, 1)
        out = df.copy()
        for c in out.columns:
            if isinstance(out[c].dtype, pd.DatetimeTZDtype):
                out[c] = out[c].dt.tz_localize(None)
        plain = year_columns(out, opts.get("year_columns", ()))
        _write_table(ws, out, row0, col0, styled=not in_template, clear=in_template, plain=plain,
                     grand_total=labels["grand_total"], date=labels["date"])
        if opts.get("formulas"):
            _write_formulas(ws, out, row0, col0, opts["formulas"])
        if opts.get("rules"):
            _add_rules(ws, out, row0, col0, opts["rules"], warnings)
        if opts.get("totals"):
            _add_totals(ws, out, row0, col0, labels["total"], skip=plain, sums=opts.get("sums"))
        if opts.get("chart"):
            _add_chart(ws, out, row0, col0, opts["chart"], sname, warnings)
        if period and not in_template:
            # Yazdırınca her sayfada dönem görünür; tablonun 1. satırı başlık kalır (filtre, sıralama bozulmaz).
            ws.oddFooter.left.text = f"{labels['period']}: {period}"
            ws.oddFooter.right.text = "&P / &N"
        written.append(sname)
    if notes:
        _add_notes_sheet(wb, used, notes, warnings, labels)
    if info:
        _add_info_sheet(wb, used, info, labels)
    for cell in (template or {}).get("cells", []) if tpath else []:
        sh = cell.get("sheet")
        if sh not in wb.sheetnames:
            warnings.append(f"Şablonda '{sh}' sayfası yok; {cell.get('cell')} hücresi yazılmadı.")
            continue
        r, c = _cell_ref(cell.get("cell"))
        wb[sh].cell(row=r, column=c, value=fill_placeholders(cell.get("value", ""), context))
    try:
        wb.save(path)
    except PermissionError as exc:
        raise ExportError("Dosyaya yazılamadı. Dosya Excel'de açık olabilir; kapatıp tekrar deneyin.",
                          detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - disk dolu: OSError(ENOSPC) ya da lxml SerialisationError gelir
        if _disk_full(exc):
            _remove_partial(path)
            raise ExportError(DISK_FULL_MESSAGE, detail=f"{type(exc).__name__}: {exc}") from exc
        raise
    return written


DISK_FULL_MESSAGE = ("Dosya yazılamadı: diskte yer kalmamış olabilir. Excel çıktısı önce Windows'un geçici "
                     "klasörüne (genellikle C: sürücüsü) yazılır; çıktıyı başka sürücüye kaydetseniz de C:'de "
                     "boş yer gerekir. Yer açıp tekrar deneyin. Kaynak dosyalarınız değişmedi.")


def _disk_full(exc: BaseException) -> bool:
    """openpyxl'in lxml yazıcısı disk dolunca OSError yerine SerialisationError verir (8 Aralık 2026,
    Windows'ta 150 bin satırlık dışa aktarma, C: dolu): ikisini de disk dolu sayarız."""
    import errno
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        return True
    if getattr(exc, "winerror", None) in (39, 112):  # ERROR_HANDLE_DISK_FULL, ERROR_DISK_FULL
        return True
    return type(exc).__name__ == "SerialisationError"


def _remove_partial(path: str):
    try:
        if os.path.exists(path) and os.path.getsize(path) == 0:
            os.remove(path)
    except OSError:
        pass
