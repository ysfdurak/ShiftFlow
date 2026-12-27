"""Veri içe ve dışa aktarma.

Kaynak dosyalar yalnızca okunur. Dışa aktarma, bir kaynak dosyanın
üzerine yazmayı reddeder.
"""

from __future__ import annotations

import os
import posixpath
import re
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

import pandas as pd

from .errors import DataImportError, ExportError
from .ice_aktarma import IceAktarmaHatasi, alan_sayisi_denetle, baslik_satiri_bul, kod_metni, kodlama_suphesi, metin_coz, satirlari_oku, uyari_metni
from .values import infer_types, is_total_cell, number_style, sum_rows, table_hints, total_rows

try:  # Hızlı okuma motoru; yoksa openpyxl kullanılır.
    import python_calamine  # noqa: F401

    _EXCEL_ENGINE = "calamine"
except ImportError:  # pragma: no cover
    _EXCEL_ENGINE = "openpyxl"

EXCEL_EXT = {".xlsx", ".xlsm", ".xls"}
CSV_EXT = {".csv", ".txt", ".tsv"}


def excel_engine() -> str:
    return _EXCEL_ENGINE


def list_sheets(path: str) -> list[str]:
    ext = os.path.splitext(path)[1].lower()
    if ext not in EXCEL_EXT:
        return []
    if _file_kind(path) == "html":  # sayfası yok, CSV gibi tek tablo
        return []
    try:
        with pd.ExcelFile(path, engine=_EXCEL_ENGINE) as xf:
            return list(xf.sheet_names)
    except Exception as exc:
        raise _excel_error(path, exc) from exc


# ---- Adı Excel, içi başka dosya. Uzantıya değil ilk baytlara bakılır: WMS ve ERP ekranları ".xls" adıyla web sayfası indirir,
# parolalı .xlsx ise zip değil OLE kabıdır. Hepsi "okunamadı" yazıyordu (portföy denetimi SHI-06, 24 Aralık 2026).
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _file_kind(path: str) -> str:
    """'zip' (.xlsx), 'xls' (eski Excel), 'parola', 'html', 'xml' (Excel 2003 XML), 'baska' ya da 'okunmuyor'."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
            if head.startswith(_OLE):
                return "parola" if "EncryptedPackage".encode("utf-16le") in head + fh.read(1 << 20) else "xls"
    except OSError:
        return "okunmuyor"
    if head.startswith(b"PK"):
        return "zip"
    text = head.decode("utf-16", "ignore") if head[:2] in (b"\xff\xfe", b"\xfe\xff") else head.decode("latin-1")
    text = text.lstrip("\ufeff\u00ef\u00bb\u00bf \t\r\n").lower()
    if not text.startswith("<"):
        return "baska"
    if "urn:schemas-microsoft-com:office:spreadsheet" in text and "<html" not in text:
        return "xml"
    return "html" if re.search(r"<(?:html|table|!doctype html|head|body|meta|style)\b", text) else "baska"


def _excel_error(path: str, exc: Exception) -> DataImportError:
    """Okunamayan Excel için ne olduğunu ve ne yapılacağını söyleyen hata. Dosya adı tırnak içinde: çeviride {q} olur."""
    ad, kind = os.path.basename(path).replace("'", "’")[:80], _file_kind(path)
    if kind == "parola" or (kind == "xls" and "password" in str(exc).lower()):
        msg = f"Excel dosyası parola korumalı: '{ad}'. Excel'de parolayı kaldırıp yeniden kaydedin."
    elif kind == "okunmuyor" or isinstance(exc, PermissionError):
        msg = f"Excel dosyası açılamadı: '{ad}'. Başka bir programda açık olabilir; kapatıp yeniden deneyin."
    elif kind == "xml":
        msg = f"Dosya eski Excel XML biçiminde: '{ad}'. Excel'de açıp .xlsx olarak kaydedin."
    elif kind == "xls" and _EXCEL_ENGINE == "openpyxl":  # tarayıcı demosunda .xls okuyan motor yok
        msg = f"Eski Excel dosyası (.xls) burada okunamıyor: '{ad}'. Excel'de açıp .xlsx olarak kaydedin."
    elif kind == "baska":
        msg = f"Dosya Excel dosyası değil: '{ad}'. Uzantısı Excel ama içeriği başka."
    else:
        msg = f"Excel dosyası bozuk ya da yarım inmiş: '{ad}'. Dosyayı yeniden indirin ya da Excel'de açıp kaydedin."
    return DataImportError(msg, detail=str(exc))


class _Tables(HTMLParser):
    """HTML'deki tabloların hücre yazıları; birleşik hücrede (rowspan, colspan) değer ilk hücrede kalır, gerisi boştur."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.stack, self.cell = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.stack.append({"rows": [], "span": {}, "merged": []})
        elif not self.stack:
            return
        elif tag == "tr":
            self.stack[-1]["rows"].append([])
        elif tag in ("td", "th"):
            t = self.stack[-1]
            if not t["rows"]:
                t["rows"].append([])
            row, r, a = t["rows"][-1], len(t["rows"]) - 1, dict(attrs)
            while (r, len(row)) in t["span"]:
                row.append(None)
            n = [min(max(int(v), 1), 500) if (v := a.get(k) or "1").isdigit() else 1 for k in ("rowspan", "colspan")]
            for i in range(n[0]):
                for j in range(n[1]):
                    if i:
                        t["span"][r + i, len(row) + j] = True
            if n[0] > 1:
                t["merged"].append((r, r + n[0] - 1, len(row)))
            row.extend([None] * n[1])
            self.cell = (row, len(row) - n[1], [])
        elif tag == "br" and self.cell:
            self.cell[2].append(" ")

    def handle_data(self, data):
        if self.cell:
            self.cell[2].append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell:
            row, c, parts = self.cell
            row[c], self.cell = re.sub(r"\s+", " ", "".join(parts)).strip() or None, None
        elif tag == "table" and self.stack:
            self.tables.append(self.stack.pop())


HTML_NOTE = "Dosya adı Excel ama içi web sayfası; en büyük tablosu okundu."


def _html_table(path: str) -> dict:
    """En çok dolu hücresi olan tablo: {"rows": …, "merged": [(ilk satır, son satır, sütun)]}."""
    with open(path, "rb") as fh:
        data = fh.read()
    p = _Tables()
    p.feed(metin_coz(data)["metin"])
    p.close()
    return max(p.tables, key=lambda t: sum(v is not None for r in t["rows"] for v in r), default={"rows": [], "merged": []})


def _html_frame(path: str) -> pd.DataFrame:
    rows = _html_table(path)["rows"]
    if not any(v is not None for r in rows for v in r):
        raise DataImportError(f"Dosyanın içi web sayfası ve içinde tablo yok: '{os.path.basename(path)[:80]}'.")
    width = max(map(len, rows))
    return pd.DataFrame([r + [None] * (width - len(r)) for r in rows], dtype=object)


def _raw_excel(path: str, sheet: str | None) -> pd.DataFrame:
    """Sayfanın ham hücreleri (başlıksız). Okunamazsa nedenini söyleyen DataImportError."""
    if _file_kind(path) == "html":
        return _html_frame(path)
    try:
        return pd.read_excel(path, sheet_name=sheet if sheet else 0, header=None, engine=_EXCEL_ENGINE, dtype=object)
    except ValueError as exc:
        if sheet and _file_kind(path) in ("zip", "xls") and re.search("worksheet|sheet", str(exc), re.I):
            raise DataImportError(f"'{sheet}' adlı çalışma sayfası bulunamadı.", detail=str(exc)) from exc
        raise _excel_error(path, exc) from exc
    except Exception as exc:
        raise _excel_error(path, exc) from exc


# Başlıksız sütunun adı arayüz diliyle: Türkçe "Sütun 3", İngilizce "Column 3". Bir dilde kaydedilen akış öbür
# dilde açılınca session._aliased iki adı aynı sayar.
_EMPTY_HEADER = {"tr": "Sütun", "en": "Column"}
_header_lang = "tr"


_MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def screen_date(v, *, year: bool = True, time: bool | None = None) -> str:
    """Ekranda ve rapor bilgisinde gösterilen tarih, arayüz dilinde: 02.03.2026 07:30 / 2 Mar 2026 07:30.

    İngilizcede ay adıyla yazılır: "02.03.2026"yı ABD'li okur 3 Şubat okur. Veriyi değiştiren adımlar
    (metne çevirme, birleştirme) bunu kullanmaz; akışın çıktısı dile göre değişmez."""
    if _header_lang == "en":
        s = f"{v.day} {_MONTHS_EN[v.month - 1]}" + (f" {v.year}" if year else "")
    else:
        s = v.strftime("%d.%m.%Y" if year else "%d.%m")
    return s + (v.strftime(" %H:%M") if (time if time is not None else bool(v.hour or v.minute)) else "")


def set_header_language(lang: str) -> None:
    global _header_lang
    _header_lang = "en" if lang == "en" else "tr"


def header_language() -> str:
    return _header_lang


def count(n: int) -> str:
    """İletilerdeki satır sayısı, arayüz dilinde: 84.711 / 84,711 (İngilizcede "84.711" ondalık okunur)."""
    s = f"{n:,}"
    return s if _header_lang == "en" else s.replace(",", ".")


def empty_header(n: int) -> str:
    return f"{_EMPTY_HEADER[_header_lang]} {n}"


def alias_headers(df: pd.DataFrame, expected) -> pd.DataFrame:
    """Akış "Sütun 3" bekliyor, dosya bu dilde "Column 3" okunduysa (ya da tersi) beklenen adı verir."""
    want, m = {str(c) for c in expected}, {}
    for c in df.columns:
        hit = re.fullmatch(r"(Sütun|Column) (\d+)", str(c))
        if hit and str(c) not in want:
            other = f"{'Column' if hit.group(1) == 'Sütun' else 'Sütun'} {hit.group(2)}"
            if other in want and other not in df.columns:
                m[c] = other
    if not m:
        return df
    out = df.rename(columns=m)
    out.attrs = dict(df.attrs)
    return out


def clean_headers(df: pd.DataFrame, header: bool) -> pd.DataFrame:
    """Başlıkları düzenler: boş başlık -> 'Sütun N', tekrarlar -> 'Ad_2'."""
    if not header:
        df.columns = [empty_header(i + 1) for i in range(df.shape[1])]
        return df
    names, seen = [], {}
    for i, c in enumerate(df.columns):
        if c is None or (isinstance(c, float) and pd.isna(c)):
            name = ""
        elif isinstance(c, float) and c.is_integer():
            name = str(int(c))
        elif isinstance(c, pd.Timestamp):
            name = c.strftime("%d.%m.%Y")
        else:
            name = str(c).strip()
        if not name or name.startswith("Unnamed:"):
            name = empty_header(i + 1)
        base = name
        n = seen.get(base, 0)
        while name in names:
            n += 1
            name = f"{base}_{n + 1}"
        seen[base] = n
        names.append(name)
    df.columns = names
    return df


_MERGE_RE = re.compile(rb'<(?:\w+:)?mergeCell\s+ref="([A-Z]+)(\d+):([A-Z]+)(\d+)"')


def _col_no(letters: bytes) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ch - 64
    return n - 1


def _sheet_part(z: zipfile.ZipFile, sheet: str | None) -> str:
    """Sayfanın paket içindeki dosyası (xl/worksheets/sheetN.xml); ad verilmezse ilk sayfa."""
    rid = None
    for el in ElementTree.fromstring(z.read("xl/workbook.xml")).iter():
        if el.tag.endswith("}sheet") and (not sheet or el.get("name") == sheet):
            rid = next(v for k, v in el.attrib.items() if k.endswith("}id"))
            break
    target = next(el.get("Target") for el in ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))
                  if el.get("Id") == rid)
    return target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))


def excel_row_count(path: str, sheet: str | None = None) -> int:
    """Değer taşıyan satır sayısı, tabloya çevirmeden (.xlsx/.xlsm); okunamazsa 0. Yalnız biçimlendirilmiş boş satırlar
    sayılmaz: Excel'in kendi yazdığı satır aralığı onları da içerdiği için sınır denetiminde kullanılamaz."""
    if os.path.splitext(path)[1].lower() not in {".xlsx", ".xlsm"}:
        return 0
    n, rest = 0, b""
    try:
        with zipfile.ZipFile(path) as z, z.open(_sheet_part(z, sheet)) as fh:
            while chunk := fh.read(1 << 20):   # sayfa bütünüyle belleğe alınmaz
                rows = (rest + chunk).split(b"</row>")
                rest = rows.pop()
                n += sum(b"<v>" in r or b"<is>" in r or b"<v " in r for r in rows)
    except (OSError, KeyError, StopIteration, AttributeError, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError):
        return 0
    return n


def merged_rows(path: str, sheet: str | None = None) -> list[tuple[int, int, int]]:
    """Birden çok satıra birleştirilmiş hücreler: (ilk satır, son satır, sütun), 0'dan sayılır.

    Okuma motorları birleştirmeyi bildirmez; değer yalnız ilk hücrede kalır, altı boş gelir ve gruplamada
    eksik toplanır. Bilgi dosyanın kendisinden alınır (.xlsx/.xlsm); okunamazsa boş liste döner, yükleme durmaz."""
    if _file_kind(path) == "html":
        return _html_table(path)["merged"]
    if os.path.splitext(path)[1].lower() not in {".xlsx", ".xlsm"}:
        return []
    out = []
    try:
        with zipfile.ZipFile(path) as z:
            part = _sheet_part(z, sheet)
            with z.open(part) as fh:
                rest = b""
                while chunk := fh.read(1 << 20):   # sayfa bütünüyle belleğe alınmaz
                    text = rest + chunk
                    end = 0
                    for m in _MERGE_RE.finditer(text):
                        end = m.end()
                        r0, r1 = int(m[2]) - 1, int(m[4]) - 1
                        if r1 > r0:
                            out.append((r0, r1, _col_no(m[1])))
                    rest = text[max(end, len(text) - 120):]
    except (OSError, KeyError, StopIteration, AttributeError, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError):
        return []
    return out


# Excel hata hücreleri: okuma motoru bunları boş verir. Dosyada İngilizce kod durur, CSV'de Türkçesi de yazılabilir.
_ERR_TR = {"#N/A": "#YOK", "#REF!": "#BAŞV!", "#VALUE!": "#DEĞER!", "#NAME?": "#AD?", "#DIV/0!": "#SAYI/0!", "#NUM!": "#SAYI!", "#NULL!": "#BOŞ!"}
_ERR_TEXT = {**{k: k for k in _ERR_TR}, **{v: k for k, v in _ERR_TR.items()}}
_ERR_CELL_RE = re.compile(rb'<(?:\w+:)?c\s([^>]*\bt="e"[^>]*)>(.*?)</(?:\w+:)?c>', re.S)


def error_cells(path: str, sheet: str | None = None) -> dict[tuple[int, int], str]:
    """Hata veren hücreler (#N/A, #REF! …): (satır, sütun) → kod, 0'dan sayılır. Yalnız .xlsx/.xlsm; okunamazsa boş."""
    if os.path.splitext(path)[1].lower() not in {".xlsx", ".xlsm"}:
        return {}
    out, rest = {}, b""
    try:
        with zipfile.ZipFile(path) as z, z.open(_sheet_part(z, sheet)) as fh:
            while True:
                chunk = fh.read(1 << 20)
                rows = (rest + chunk).split(b"</row>")
                rest = rows.pop() if chunk else b""
                for row in rows:
                    if b't="e"' not in row:
                        continue
                    for m in _ERR_CELL_RE.finditer(row):
                        ref, val = re.search(rb'\br="([A-Z]+)(\d+)"', m[1]), re.search(rb"<(?:\w+:)?v>(.*?)</", m[2])
                        if ref:
                            out[int(ref[2]) - 1, _col_no(ref[1])] = val[1].decode() if val else "#N/A"
                if not chunk:
                    break
    except (OSError, KeyError, StopIteration, AttributeError, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError):
        return {}
    return out


def _error_warnings(raw: pd.DataFrame, errors: dict, header: bool, names, offset: int) -> list[str]:
    """Hata hücreleri için sütun başına bir uyarı; metin olarak yazılmış "#YOK" hücresi de boşaltılır (raw yerinde değişir)."""
    found: dict[int, list] = {}
    row_pos, col_pos, first = {r: i for i, r in enumerate(raw.index)}, {c: i for i, c in enumerate(raw.columns)}, 1 if header else 0
    for (r, c), code in errors.items():
        if c in col_pos and row_pos.get(r, -1) >= first:
            found.setdefault(col_pos[c], []).append((r, code))
    for j in range(raw.shape[1]):
        col = raw.iloc[:, j]
        hit = col.isin(_ERR_TEXT)
        if hit.any():
            found.setdefault(j, []).extend((r, _ERR_TEXT[v]) for r, v in col[hit].items() if row_pos[r] >= first)
            raw.iloc[hit.to_numpy().nonzero()[0], j] = None
    out = []
    for j, cells in sorted(found.items()):
        cells = sorted(set(cells))
        if not cells:
            continue
        at = ", ".join(str(r + 1 + offset) for r, _ in cells[:5])
        code = cells[0][1] if _header_lang == "en" else _ERR_TR.get(cells[0][1], cells[0][1])
        out.append(f"'{names[j]}' sütununda {len(cells)} hücre hata veriyor ('{code}'); boş sayıldı, toplama girmedi. "
                   f"{'İlk satırlar' if len(cells) > 5 else 'Satır'}: {at}.")
    return out


def _merged_blanks(raw: pd.DataFrame, merged, header: bool) -> dict[int, int]:
    """Sütun sırası → birleştirme yüzünden boş gelen satır sayısı. Sayı hücreleri sayılmaz: birleştirilmiş bir
    tutar zaten bir kez toplanır, aşağı doldurulursa toplam şişer."""
    if not merged:
        return {}
    row_pos = {r: i for i, r in enumerate(raw.index)}
    col_pos = {c: i for i, c in enumerate(raw.columns)}
    first = 1 if header else 0
    out: dict[int, int] = {}
    for r0, r1, c in merged:
        if c not in col_pos or row_pos.get(r0, -1) < first:
            continue
        v = raw.iat[row_pos[r0], col_pos[c]]
        if v is None or isinstance(v, (int, float)) or not str(v).strip():
            continue
        n = sum(r in row_pos for r in range(r0 + 1, min(r1, raw.index[-1]) + 1))
        if n:
            out[col_pos[c]] = out.get(col_pos[c], 0) + n
    return out


def _drop_empty_edges(df: pd.DataFrame) -> pd.DataFrame:
    """Tamamen boş satır ve sütunları atar (Excel raporlarında sık görülür)."""
    def _blank(v):
        return v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and not v.strip())

    if df.empty:
        return df
    blank = df.map(_blank)
    return df.loc[~blank.all(axis=1), ~blank.all(axis=0)]  # satır/sütun sırası dosyadakiyle eşlensin diye korunur


def read_excel(path: str, sheet: str | None = None, header: bool = True) -> pd.DataFrame:
    raw = _raw_excel(path, sheet)
    return _finish(raw, header, merged_rows(path, sheet), errors=error_cells(path, sheet))


def _finish(raw: pd.DataFrame, header: bool, merged=(), delimiter: str | None = None, errors=None, offset: int = 0) -> pd.DataFrame:
    """errors: hata hücreleri (raw'ın satır ve sütun sırasıyla). offset: raw'ın üstünde atlanan satır sayısı (iletide dosya satırı yazılsın)."""
    raw = _drop_empty_edges(raw).copy()
    blanks = _merged_blanks(raw, merged, header)
    labelled, raw = raw, raw.reset_index(drop=True)
    if raw.empty:
        raise DataImportError("Seçilen kaynakta veri bulunamadı (tablo boş).")
    if header:
        cols = list(raw.iloc[0])
        df = raw.iloc[1:].reset_index(drop=True)
        df.columns = cols
    else:
        df = raw
    df = clean_headers(df, header)
    err_warn = _error_warnings(labelled, errors or {}, header, list(df.columns), offset)
    if err_warn:
        kept, body = df.columns, labelled.iloc[1:] if header else labelled
        df = body.reset_index(drop=True)
        df.columns = kept
    df = df.map(lambda v: v.strip() if isinstance(v, str) else v)
    df = df.replace({"": None})
    totals = total_rows(df)  # tip tespitinden önce: 'TOPLAM' yazan tarih hücresi sonra boşalır
    hint, _ = table_hints(df, delimiter)
    inner, parents = sum_rows(df, {i: number_style(df.iloc[:, i].to_numpy(dtype=object), hint) for i in range(df.shape[1])})
    inner = sorted((set(inner) | set(parents)) - set(totals))
    totals = sorted(set(totals) | set(inner))
    out = infer_types(df, mostly_dates=True, delimiter=delimiter)
    if err_warn:
        out.attrs["read_warnings"] = err_warn + list(out.attrs.get("read_warnings", []))
    if totals:
        out.attrs["total_rows"] = totals
    if inner:
        out.attrs["inner_totals"] = len(inner)
    if blanks:
        out.attrs["merged_cols"] = {df.columns[i]: n for i, n in sorted(blanks.items())}
    return out


def frame_from_rows(rows: list[list], header_row: int = 0, header: bool = True, merged=(),
                    delimiter: str | None = None, errors=None) -> pd.DataFrame:
    """Ham satırlardan (açık Excel, ham sayfa) tablo üretir.

    `header_row` başlık satırının sırasıdır; üstündeki rapor başlığı/tarih
    satırları atılır. Altındaki tamamen boş satırlar da atılır.
    """
    body = rows[header_row:] if header_row else rows
    if not body:
        raise DataImportError("Seçilen kaynakta veri bulunamadı (tablo boş).")
    width = max(len(r) for r in body)
    raw = pd.DataFrame([list(r) + [None] * (width - len(r)) for r in body], dtype=object)
    return _finish(raw, header, [(a - header_row, b - header_row, c) for a, b, c in merged], delimiter=delimiter,
                   errors={(a - header_row, c): v for (a, c), v in (errors or {}).items()}, offset=header_row)


_NUM_TEXT_RE = re.compile(r"^[-+(]?\s*[₺$€£]?\s*\d[\d.,\s\u00a0]*\s*(?:TL|₺|€|\$|%)?\s*\)?$")
_DATE_TEXT_RE = re.compile(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}(?:[ T]\d{1,2}:\d{2}.*)?$")


def _cell_kind(v) -> str | None:
    """Hücrenin türü: 'num', 'date', 'text'; boş ve hata hücresi None."""
    if v is None or v != v or (isinstance(v, str) and (not v.strip() or v.strip() in _ERR_TEXT)):
        return None
    if isinstance(v, str):
        t = v.strip()
        return "date" if _DATE_TEXT_RE.match(t) else "num" if _NUM_TEXT_RE.match(t) else "text"
    return "num" if isinstance(v, (int, float)) and not isinstance(v, bool) else "text" if isinstance(v, bool) else "date"


def _no_header(rows: list[list], hr: int) -> bool:
    """Başlık sanılan satır aslında veri mi? Her sütunda satırın hücresi altındakilerle karşılaştırılır.

    Sayı sütununda sayı, tarih sütununda tarih ya da kod sütununda aynı kalıpta kod ('K1' üstünde 'K2') veri olduğunu;
    sayı ya da tarih sütununda yazı ise başlık olduğunu gösterir. Yıl (2023, 2024) ve gün (1, 2, 3 …) başlıkları başlıktır.
    Kural Kıyas (core.js › headless) ve Otopano eklentisiyle (DzNoHead) aynıdır."""
    if hr >= len(rows):
        return False
    head = rows[hr]
    body = [r for r in rows[hr + 1:hr + 201] if any(_cell_kind(v) for v in r)]
    if len(body) < 2:
        return False
    nums = [float(v) for v in head if _cell_kind(v) == "num" and not isinstance(v, str)]
    run = len(nums) >= 3 and all(v.is_integer() and (i == 0 or v == nums[i - 1] + 1) for i, v in enumerate(nums))

    def shape(v):
        return re.sub(r"\d+", "9", re.sub(r"[^\W\d_]+", "A", str(v).strip()))

    def year(v):
        t = str(v).strip()
        return bool(re.fullmatch(r"(19|20)\d\d(\.0)?|2100", t))

    hits = 0
    for c, v in enumerate(head):
        kind = _cell_kind(v)
        col = [r[c] for r in body if c < len(r) and _cell_kind(r[c])]
        if kind is None or len(col) < 2:
            continue
        kinds = [_cell_kind(x) for x in col]
        if kinds.count("num") >= 0.9 * len(col):
            if kind != "num" or run or (year(v) and sum(map(year, col)) < len(col) / 2):
                return False
            hits += 1
        elif kinds.count("date") >= 0.9 * len(col):
            if kind != "date":
                return False
            hits += 1
        elif kind == "text" and any(ch.isdigit() for ch in str(v)) and sum(shape(x) == shape(v) for x in col) >= 0.8 * len(col):
            hits += 1
    return hits > 0


NO_HEADER = "Başlık satırı bulunamadı; sütunlar numaralandırıldı."


def _group_heads(rows: list[list], hr: int) -> list | None:
    """İki satırlı başlık: üstte grup adı (birleştirilmiş 'Krediler'), altta alt başlık ('Kamu', 'Özel').
    Üst satır yalnız metinse, altı dolu bir sütunda boşsa ve altı boş bir sütunun adını taşıyorsa (ör. 'İller')
    iki satır tek başlık olur: 'Krediler Kamu', 'Krediler Özel'."""
    if hr < 1 or hr >= len(rows):
        return None

    def blank(v):
        return v is None or v != v or (isinstance(v, str) and not v.strip())

    top, sub = rows[hr - 1], rows[hr]
    filled = [v for v in top if not blank(v)]
    if len(filled) < 2 or not all(isinstance(v, str) for v in filled):
        return None
    if not any(blank(t) and not blank(s) for t, s in zip(top, sub)) or not any(not blank(t) and blank(s) for t, s in zip(top, sub)):
        return None
    out, g = [], None
    for t, s in zip(top, sub):
        if not blank(t):
            g = str(t).strip()
        out.append((g if not blank(t) else None) if blank(s) else f"{g} {str(s).strip()}" if g else s)
    return out


def read_excel_find_header(path: str, sheet: str | None = None) -> pd.DataFrame:
    """Excel'i okur; üstte rapor başlığı ("WMS Toplama Raporu …", "Oluşturma: …") varsa asıl
    başlık satırını masaüstünün rapor tanıma tahminiyle (`reports.guess_header_row`) bulur.

    Yalnız başlık satırının üstündeki satırların hepsi seyrekse (tablo genişliğinin %60'ından
    az dolu hücre: başlık/tarih satırı) atlanır; ilk satır tam doluysa olduğu gibi okunur.
    Atlanan satırlar `df.attrs["read_messages"]`e yazılır (çok gözlü tarama M7)."""
    from .reports import _row_cells, guess_header_row
    raw = _raw_excel(path, sheet)
    rows = raw.to_numpy(dtype=object).tolist()
    hr, errors = guess_header_row(rows), error_cells(path, sheet)
    group = _group_heads(rows, hr)
    if hr > 0:
        cells = [_row_cells(r) for r in rows[:hr + 1]]
        above = cells[:-2] if group else cells[:-1]
        # yalnız sayı taşıyan satır (dönem kodu: 202401, 202402 …) veri değil, başlığın üst satırıdır
        if any(len(c) >= 0.6 * len(cells[-1]) and any(isinstance(v, str) for v in c) for c in above):
            hr, group = 0, None  # üstteki satırlardan biri tablo gibi dolu: başlık tahmini güvenilmez
    if not group and _no_header(rows, hr):  # başlığı olmayan liste: ilk veri satırı sütun adı yapılmaz
        df = frame_from_rows(rows, hr, header=False, merged=merged_rows(path, sheet), errors=errors)
        df.attrs["read_messages"] = [NO_HEADER]
        return df
    merged = merged_rows(path, sheet)
    if not hr:
        return _finish(raw, True, merged, errors=errors)
    if group:
        rows = rows[:hr] + [group] + rows[hr + 1:]
    df = frame_from_rows(rows, hr, merged=merged, errors=errors)
    skipped = ["'" + str(c).strip().replace("'", "’")[:40] + "'" for r in rows[:hr] for c in _row_cells(r)][:3]
    df.attrs["read_messages"] = [f"Başlık {hr + 1}. satırda bulundu; üstteki {hr} satır atlandı"
                                 + (f" ({', '.join(skipped)})" if skipped else "") + "."]
    df.attrs["header_row"] = hr
    return df


def read_csv(path: str, header: bool = True, delimiter: str | None = None, find: bool = True) -> pd.DataFrame:
    """Kodlama ve ayraç ortak paketten (ice_aktarma.py; kaynağı ysfdurak.com/sablonlar/ice-aktarma)."""
    with open(path, "rb") as fh:
        bayt = fh.read()
    ad = os.path.basename(path)
    try:
        data = metin_coz(bayt)["metin"]
    except IceAktarmaHatasi as exc:
        if exc.kod == "bos":
            raise DataImportError(f"Dosya boş: '{ad}'. İçinde okunacak satır yok.") from exc
        if exc.kod == "kodlama":
            raise DataImportError(f"Dosya okunamadı: '{ad}'. {kod_metni(exc.kod)}") from exc
        raise DataImportError(f"Dosya okunamadı: '{ad}'. Metin dosyası değil ya da bozuk.") from exc
    if not data.strip():  # "Yapıştırılan içerik boş" dosya için yanlış iletiydi (M5)
        raise DataImportError(f"Dosya boş: '{ad}'. İçinde okunacak satır yok.")
    df, suphe = parse_text_table(data, header=header, delimiter=delimiter, find=find), kodlama_suphesi(bayt)
    if suphe:
        df.attrs["read_warnings"] = [uyari_metni({"kod": "kodlama-supheli", "neden": suphe})] + list(df.attrs.get("read_warnings", []))
    return df


def _text_header(rows: list[list]) -> int:
    """Başlık satırının sırası: üstteki rapor adı, tarih ve "Şirket;1000" gibi bilgi satırları atlanır (ortak paketin kuralı).
    Üstte tablo kadar dolu, hep sayı ya da tarih bir satır varsa o veridir ve atlanmaz."""
    at = baslik_satiri_bul(rows)   # boş satırlar da kanıttır; dönüş boş satırlar atılmış listedeki sıradır
    hr, rows = sum(1 for r in rows[:max(at, 0)] if any(h.strip() for h in r)), [r for r in rows if any(h.strip() for h in r)]
    usual = max(sum(1 for h in r if h.strip()) for r in rows[hr:hr + 20]) if hr else 0
    for r in rows[:hr]:
        kinds = [k for k in map(_cell_kind, r) if k]
        if len(kinds) * 5 >= usual * 3 and "text" not in kinds:
            return 0
    return hr


def parse_text_table(text: str, header: bool = True, delimiter: str | None = None, find: bool = True) -> pd.DataFrame:
    """CSV veya Excel'den kopyalanan (sekmeyle ayrılmış) metni tabloya çevirir. find: başlık ilk satırda değilse aranır."""
    if not text or not text.strip():
        raise DataImportError("Yapıştırılan içerik boş.")
    if delimiter is None and "\t" in text.splitlines()[0]:
        delimiter = "\t"   # Excel'den kopyalanan tablo
    try:
        read = satirlari_oku(text, delimiter)
        rows, delimiter = read["satirlar"], read["ayrac"]
        numbered = _numbered(rows)
        hr = _text_header(rows) if header and find else 0
        rows = [r for _, r in numbered]
        bare = not header or _no_header(rows, hr)
        skipped, warns, notes = _field_check(numbered[hr:], bare, delimiter)
    except IceAktarmaHatasi as exc:
        raise DataImportError(_read_error(exc)) from exc
    lost = {id(r) for _, r, _ in skipped}
    df = frame_from_rows([r for r in rows if id(r) not in lost], hr, header=not bare, delimiter=delimiter)
    if hr:
        line = numbered[hr][0]
        above = ["'" + h.strip().replace("'", "’")[:40] + "'" for r in rows[:hr] for h in r if h.strip()][:3]
        notes.insert(0, f"Başlık {line}. satırda bulundu; üstteki {line - 1} satır atlandı ({', '.join(above)}).")
    if bare and header:
        notes = [NO_HEADER] + notes[bool(hr):]
    if notes:
        df.attrs["read_messages"] = notes
    for u in read["uyarilar"]:
        warns.append(uyari_metni(u))
    if warns:
        df.attrs["read_warnings"] = warns + list(df.attrs.get("read_warnings", []))
    if skipped:
        df.attrs["skipped_rows"] = SkippedRows({"satir": n, "neden": why, "hucreler": list(r)} for n, r, why in skipped)
    return df


class SkippedRows(list):
    """Okunurken alınmayan satırlar: {"satir": dosyadaki satır no, "neden": ice_aktarma kodu, "hucreler": ham hücreler}.
    pandas her işlemde attrs'ı derin kopyalar; liste değişmez, kopyalanmadan taşınır."""

    def __deepcopy__(self, memo):
        return self


def _numbered(rows: list[list]) -> list[tuple[int, list]]:
    """(dosyadaki satır numarası, hücreler): hücre içindeki satır sonları sayılır, boş satırlar atılır."""
    out, line = [], 1
    for r in rows:
        if any(h.strip() for h in r):
            out.append((line, r))
        line += 1 + sum(c.count("\n") + c.count("\r") - c.count("\r\n") for c in r)
    return out


# Ortak kural K4 (bozuk dosya sessizce okunmaz). Karar ortak paketin (alan_sayisi_denetle); cümleler Otopano'dakiyle aynıdır.
def _read_error(exc: IceAktarmaHatasi) -> str:
    if exc.kod == "kapanmayan-tirnak":
        return (f"Satır {exc.ayrinti.get('dosyaSatiri') or exc.ayrinti.get('satir')}: açılan tırnak kapanmamış; dosyanın kalanı tek hücre "
                f"olarak okunurdu. Tırnağı kapatıp ya da silip yeniden deneyin.")
    if exc.kod == "baslik-uyusmuyor":
        d = exc.ayrinti
        return (f"Başlık satırı veriyle uyuşmuyor: {count(d['veri'])} satırın {count(d['sayi'])} tanesinde başlıktakinden fazla alan var "
                f"(başlıkta {d['beklenen']}, satırlarda {d['bulunan']}). Tırnaksız yazılmış ayraç ya da eksik başlık olabilir; dosya okunmadı.")
    return kod_metni(exc.kod)


def _field_check(numbered: list, bare: bool, delimiter: str) -> tuple[list, list[str], list[str]]:
    """Alan sayısı başlıkla tutmayan satırlar → (alınmayan satırlar [(satır no, hücreler, neden)], uyarılar, bilgi notları).

    Tablonun üstündeki rapor adı satırları, toplam satırları ve tek yazılık dip notlar denetlenmez: okunuşları öteden beri aynıdır."""
    def filled(r):
        return [h for h in r if h.strip()]

    if not numbered:
        return [], [], []
    start = 0
    if not bare:
        usual = pd.Series([len(r) for _, r in numbered[:500]]).mode().max()   # tek bir bozuk uzun satır ölçü olmaz
        start = next((i for i, (_, r) in enumerate(numbered) if len(filled(r)) * 5 >= usual * 3), 0)
    part = [(n, r) for k, (n, r) in enumerate(numbered) if k >= start and (k == start or not (
        is_total_cell(filled(r)[0]) or len(filled(r)) == 1 and not any(ch.isdigit() for ch in filled(r)[0])))]
    d = alan_sayisi_denetle([r for _, r in part], -1 if bare else 0, delimiter)

    def line(k):
        return part[k - 1][0]
    skipped = [(line(a["satir"]), part[a["satir"] - 1][1], a["neden"]) for a in d["atlananlar"]]
    warns, notes = [], []
    trimmed = not d["atlananlar"] and _trims_ends([r for _, r in part[0 if bare else 1:]], d["genislik"])
    for u in d["uyarilar"]:
        n, lost = u.get("sayi"), u.get("yutulan", 0)
        if u["kod"] == "alan-sayisi":
            warns.append(f"{count(n)} satırın alan sayısı başlıkla tutmuyor; ilk örnek: satır {line(u['ilk'])}. Başlıkta {u['beklenen']} alan var "
                         f"({count(u['fazla'])} satırda fazla, {count(u['eksik'])} satırda eksik). Sütunlar kaymasın diye bu satırlar alınmadı: "
                         f"okunan {count(u['veri'] - n)}, atlanan {count(n + lost)}. Bütün sütunların toplamı bu satırlar kadar eksiktir.")
            if lost:
                warns.append(f"Yanlış yerdeki bir tırnak {count(lost)} satırı başka bir satırın hücresine katmış; atlanan sayısına bunlar da girdi. "
                             "Dosyada o satırın tırnağını düzeltip yeniden yükleyin.")
            warns.append("Alınmayan satırlar: " + " · ".join(f"{k}: {_short(r, delimiter)}" for k, r, _ in skipped[:10])
                         + (" · …" if len(skipped) > 10 else ""))
        elif u["kod"] == "alan-dolduruldu" and trimmed and not d["onay_gerekir"]:
            notes.append(f"{count(n)} satırın sonundaki boş hücreler dosyada yazılmamış; boş okundu.")
        elif u["kod"] == "alan-dolduruldu":
            warns.append(f"{count(n)} satırın alan sayısı başlıkla tutmuyor; ilk örnek: satır {line(u['ilk'])}. Başlıkta {u['beklenen']} alan var, "
                         f"bu satırlarda daha az. Bu satırlar alındı, eksik alanlar satır sonunda boş bırakıldı.")
        elif u["kod"] == "onay-gerekir":
            warns.append("Satırların çoğunda başlıktakinden az alan var; ortadan bir sütun düşmüş olabilir. Sütunları önizlemede kontrol edin.")
        else:
            warns.append(uyari_metni({**u, "ilk": line(u["ilk"])}))
    return skipped, warns, notes


def _trims_ends(body: list[list], width: int) -> bool:
    """Dosyayı yazan program boş son hücrelerin ayracını yazmıyor mu (birçok ERP çıktısı)? Öyleyse kısa satır bozukluk değildir.

    Kısa satır tek tük değil, hiçbir tam satır boş hücreyle bitmiyor ve kısa satırların son hücresi kendi sütununa ait: sütunun türünde ya da
    o sütunda başka satırda da geçiyor. Sağdaki sütunun değerini taşıyan tek satır bile varsa ortadan alan düşmüş olabilir."""
    short, full = [r for r in body if len(r) < width], [r for r in body if len(r) >= width]
    if len(short) < 3 or len(short) * 20 < len(body) or not full or any(not r[width - 1].strip() for r in full):
        return False
    seen = [{r[j].strip() for r in full} for j in range(width)]
    kinds = [{_cell_kind(r[j]) for r in full} - {None} for j in range(width)]
    own = 0
    for r in short:
        j, v = len(r) - 1, r[-1].strip()
        if len(r) * 2 < width or (v and v in seen[j + 1] and v not in seen[j]):
            return False
        own += v in seen[j] or (kinds[j] == {_cell_kind(v)} and kinds[j] != {"text"} and kinds[j] != kinds[j + 1])
    return own * 5 >= len(short) * 4


def _short(r: list, delimiter: str) -> str:
    t = " ".join((" " if delimiter == "\t" else delimiter).join(r).split())
    return t if len(t) <= 80 else t[:79] + "…"


FILE_COLUMN = "Kaynak dosya"


def is_pattern(path: str) -> bool:
    """Klasör kaynağı: yol bir desen içerir (C:\\Raporlar\\toplama_*.xlsx)."""
    return bool(path) and any(ch in os.path.basename(path) for ch in "*?")


def folder_files(pattern: str) -> list[str]:
    import glob
    files = [f for f in glob.glob(pattern) if os.path.isfile(f)
             and not os.path.basename(f).startswith("~$")]  # Excel'in kilit dosyaları
    return sorted(files, key=lambda f: (os.path.getmtime(f), f))


def read_folder(pattern: str, sheet: str | None = None, header: bool = True) -> pd.DataFrame:
    """Desene uyan tüm dosyaları alt alta okur; her satıra '{FILE_COLUMN}' sütunu eklenir.

    Sütunları farklı dosyalar birleşimle (eksik sütunlar boş) okunur ve `df.attrs["notes"]` içinde bildirilir."""
    files = folder_files(pattern)
    if not files:
        raise DataImportError(f"Bu desene uyan dosya yok: {pattern}")
    frames, notes, first_cols = [], [], None
    merged: dict = {}
    inner = 0
    warns: list[str] = []
    skipped = SkippedRows()
    zero: list = []  # baştaki sıfırı korunan sütunlar, dosya başına (values.first_reading)
    totals, offset = [], 0  # her dosyanın dibindeki toplam satırı, birleşik tablodaki sırasıyla
    for f in files:
        try:
            df = read_source(f, sheet, header)
        except DataImportError as exc:
            raise DataImportError(f"{os.path.basename(f)} okunamadı: {exc.message}", detail=exc.detail) from exc
        if first_cols is None:
            first_cols = list(df.columns)
        else:
            miss = [c for c in first_cols if c not in df.columns]
            extra = [c for c in df.columns if c not in first_cols]
            if miss or extra:
                notes.append(f"{os.path.basename(f)}: " + "; ".join(
                    ([f"eksik sütun: {', '.join(map(str, miss))}"] if miss else [])
                    + ([f"fazla sütun: {', '.join(map(str, extra))}"] if extra else [])))
        totals += [offset + i for i in df.attrs.get("total_rows", [])]
        offset += len(df)
        inner += df.attrs.get("inner_totals", 0)
        warns += [f"{os.path.basename(f)}: {w}" for w in df.attrs.get("read_warnings", [])]
        skipped += [{**x, "dosya": os.path.basename(f)} for x in df.attrs.get("skipped_rows", [])]
        for c, n in df.attrs.get("merged_cols", {}).items():
            merged[c] = merged.get(c, 0) + n
        zero.append((offset - len(df), offset, {df.columns[i]: h for _, _, cols in df.attrs.get("zero_codes", []) for i, h in cols.items()}))
        df = df.copy()
        df[FILE_COLUMN] = os.path.basename(f)
        frames.append(df)
    out = pd.concat(frames, ignore_index=True, sort=False)
    cols = [c for c in out.columns if c != FILE_COLUMN] + [FILE_COLUMN]
    out = out[cols]
    out.attrs = {"total_rows": totals} if totals else {}
    if any(z for _, _, z in zero):
        at = {c: i for i, c in enumerate(out.columns)}
        out.attrs["zero_codes"] = [(a, b, {at[c]: h for c, h in z.items()}) for a, b, z in zero]
    if inner:
        out.attrs["inner_totals"] = inner
    if merged:
        out.attrs["merged_cols"] = merged
    if warns:
        out.attrs["read_warnings"] = warns
    if skipped:
        out.attrs["skipped_rows"] = skipped
    out.attrs["notes"] = [f"{len(files)} dosya okundu, {count(len(out))} satır."] + notes
    out.attrs["files"] = [os.path.basename(f) for f in files]
    return out


def read_source(path: str, sheet: str | None = None, header: bool = True, expected=None) -> pd.DataFrame:
    """header: tabloda sütun başlıkları var; Excel'de yeri kendiliğinden bulunur (üstteki rapor adı satırları atlanır).
    expected: kayıtlı akışın beklediği sütunlar. Başlık aranmadan önce kaydedilmiş akış ilk satırı sütun adı saymış olabilir;
    beklenen sütunlar yalnız o okumada varsa öyle okunur, akış bozulmaz."""
    if is_pattern(path):
        return read_folder(path, sheet, header)
    if not os.path.exists(path):
        raise DataImportError(f"Dosya bulunamadı: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in EXCEL_EXT:
        if not header:
            return read_excel(path, sheet, False)
        df = read_excel_find_header(path, sheet)
        if _file_kind(path) == "html":
            df.attrs["read_messages"] = [HTML_NOTE] + df.attrs.get("read_messages", [])
        if expected and not set(expected) <= set(df.columns):
            plain = read_excel(path, sheet, True)
            if set(expected) <= set(plain.columns):
                return plain
        return df
    if ext in CSV_EXT:
        df = read_csv(path, header)
        if header and expected and not set(expected) <= set(df.columns):   # akış, ilk satır başlık sayılırken kaydedilmiş olabilir
            try:
                plain = read_csv(path, header, find=False)
                if set(expected) <= set(plain.columns):
                    return plain
            except DataImportError:
                pass
            # Ayraç ya da başlık akış kaydedilirkenkinden farklı okunuyor olabilir: sonuç değişecekse sessiz kalmaz
            gone = [c for c in expected if c not in alias_headers(df, expected).columns]
            if gone:
                df.attrs["read_warnings"] = list(df.attrs.get("read_warnings", [])) + [
                    f"Akışın beklediği sütunlar bu dosyada yok: {', '.join(gone[:5])}."]
        return df
    raise DataImportError(f"Desteklenmeyen dosya türü: {ext}. Excel (.xlsx) veya CSV seçin.")


# Excel çıktısı ayrı modülde (grafik ve şablon desteğiyle). Eski adlar korunur.
from .excel_out import safe_sheet_name, write_excel  # noqa: E402,F401
