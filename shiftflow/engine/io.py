"""Veri içe ve dışa aktarma.

Kaynak dosyalar yalnızca okunur. Dışa aktarma, bir kaynak dosyanın
üzerine yazmayı reddeder.
"""

from __future__ import annotations

import csv
import io as _io
import os
import posixpath
import re
import zipfile
from xml.etree import ElementTree

import pandas as pd

from .errors import DataImportError, ExportError
from .values import infer_types, number_style, sum_rows, table_hints, total_rows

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
    try:
        with pd.ExcelFile(path, engine=_EXCEL_ENGINE) as xf:
            return list(xf.sheet_names)
    except Exception as exc:
        raise DataImportError(
            f"Excel dosyası açılamadı: {os.path.basename(path)}. "
            "Dosya bozuk, parola korumalı veya başka bir programda kilitli olabilir.",
            detail=str(exc),
        ) from exc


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
    try:
        raw = pd.read_excel(
            path, sheet_name=sheet if sheet else 0, header=None, engine=_EXCEL_ENGINE, dtype=object
        )
    except ValueError as exc:
        raise DataImportError(f"'{sheet}' adlı çalışma sayfası bulunamadı.", detail=str(exc)) from exc
    except Exception as exc:
        raise DataImportError(
            f"Excel dosyası okunamadı: {os.path.basename(path)}.", detail=str(exc)
        ) from exc
    return _finish(raw, header, merged_rows(path, sheet))


def _finish(raw: pd.DataFrame, header: bool, merged=(), delimiter: str | None = None) -> pd.DataFrame:
    raw = _drop_empty_edges(raw)
    blanks = _merged_blanks(raw, merged, header)
    raw = raw.reset_index(drop=True)
    if raw.empty:
        raise DataImportError("Seçilen kaynakta veri bulunamadı (tablo boş).")
    if header:
        cols = list(raw.iloc[0])
        df = raw.iloc[1:].reset_index(drop=True)
        df.columns = cols
    else:
        df = raw
    df = clean_headers(df, header)
    df = df.map(lambda v: v.strip() if isinstance(v, str) else v)
    df = df.replace({"": None})
    totals = total_rows(df)  # tip tespitinden önce: 'TOPLAM' yazan tarih hücresi sonra boşalır
    hint, _ = table_hints(df, delimiter)
    inner, parents = sum_rows(df, {i: number_style(df.iloc[:, i].to_numpy(dtype=object), hint) for i in range(df.shape[1])})
    inner = sorted((set(inner) | set(parents)) - set(totals))
    totals = sorted(set(totals) | set(inner))
    out = infer_types(df, mostly_dates=True, delimiter=delimiter)
    if totals:
        out.attrs["total_rows"] = totals
    if inner:
        out.attrs["inner_totals"] = len(inner)
    if blanks:
        out.attrs["merged_cols"] = {df.columns[i]: n for i, n in sorted(blanks.items())}
    return out


def frame_from_rows(rows: list[list], header_row: int = 0, header: bool = True, merged=()) -> pd.DataFrame:
    """Ham satırlardan (açık Excel, ham sayfa) tablo üretir.

    `header_row` başlık satırının sırasıdır; üstündeki rapor başlığı/tarih
    satırları atılır. Altındaki tamamen boş satırlar da atılır.
    """
    body = rows[header_row:] if header_row else rows
    if not body:
        raise DataImportError("Seçilen kaynakta veri bulunamadı (tablo boş).")
    width = max(len(r) for r in body)
    raw = pd.DataFrame([list(r) + [None] * (width - len(r)) for r in body], dtype=object)
    return _finish(raw, header, [(a - header_row, b - header_row, c) for a, b, c in merged])


def _numeric_head(rows: list[list], hr: int) -> bool:
    """Başlık sanılan satır aslında veri mi: hücrelerinin çoğu sayı (yıl başlıkları hariç)."""
    cells = [c for c in rows[hr] if not (c is None or c != c or (isinstance(c, str) and not c.strip()))] if hr < len(rows) else []
    nums = [c for c in cells if isinstance(c, (int, float)) and not isinstance(c, bool)]
    if len(cells) < 2 or len(nums) <= len(cells) / 2 or all(float(c).is_integer() and 1900 <= c <= 2100 for c in nums):
        return False
    return not all(float(c).is_integer() and i + 1 == int(c) for i, c in enumerate(nums))  # 1, 2, 3 ... 31 gün başlığı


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
    try:
        raw = pd.read_excel(path, sheet_name=sheet if sheet else 0, header=None, engine=_EXCEL_ENGINE, dtype=object)
    except ValueError as exc:
        raise DataImportError(f"'{sheet}' adlı çalışma sayfası bulunamadı.", detail=str(exc)) from exc
    except Exception as exc:
        raise DataImportError(f"Excel dosyası okunamadı: {os.path.basename(path)}.", detail=str(exc)) from exc
    rows = raw.to_numpy(dtype=object).tolist()
    hr = guess_header_row(rows)
    if _numeric_head(rows, hr):  # başlığı olmayan liste: ilk veri satırı sütun adı yapılmaz
        df = frame_from_rows(rows, 0, header=False, merged=merged_rows(path, sheet))
        df.attrs["read_messages"] = ["Başlık satırı bulunamadı; sütunlar numaralandırıldı."]
        return df
    group = _group_heads(rows, hr)
    if hr > 0:
        cells = [_row_cells(r) for r in rows[:hr + 1]]
        above = cells[:-2] if group else cells[:-1]
        # yalnız sayı taşıyan satır (dönem kodu: 202401, 202402 …) veri değil, başlığın üst satırıdır
        if any(len(c) >= 0.6 * len(cells[-1]) and any(isinstance(v, str) for v in c) for c in above):
            hr, group = 0, None  # üstteki satırlardan biri tablo gibi dolu: başlık tahmini güvenilmez
    merged = merged_rows(path, sheet)
    if not hr:
        return _finish(raw, True, merged)
    if group:
        rows = rows[:hr] + [group] + rows[hr + 1:]
    df = frame_from_rows(rows, hr, merged=merged)
    skipped = ["'" + str(c).strip().replace("'", "’")[:40] + "'" for r in rows[:hr] for c in _row_cells(r)][:3]
    df.attrs["read_messages"] = [f"Başlık {hr + 1}. satırda bulundu; üstteki {hr} satır atlandı"
                                 + (f" ({', '.join(skipped)})" if skipped else "") + "."]
    df.attrs["header_row"] = hr
    return df


def _sniff_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,\t|").delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in (";", "\t", ",", "|")}
        return max(counts, key=counts.get)


def read_csv(path: str, header: bool = True, delimiter: str | None = None) -> pd.DataFrame:
    data = None
    with open(path, "rb") as fh:
        bas = fh.read(2)
    utf16 = bas in (b"\xff\xfe", b"\xfe\xff")   # Excel'in "Unicode metin" kaydı
    for enc in ("utf-16",) if utf16 else ("utf-8-sig", "cp1254", "latin-1"):
        try:
            with open(path, encoding=enc) as fh:
                data = fh.read()
            break
        except UnicodeError:
            continue
    if data is None:  # pragma: no cover
        raise DataImportError("CSV dosyasının karakter kodlaması tanınamadı.")
    if "\x00" in data:  # program ya da resim dosyası .csv adıyla verilmiş: anlamsız tablo yüklenmez
        raise DataImportError(f"Dosya okunamadı: '{os.path.basename(path)}'. Metin dosyası değil ya da bozuk.")
    if not data.strip():  # "Yapıştırılan içerik boş" dosya için yanlış iletiydi (M5)
        raise DataImportError(f"Dosya boş: '{os.path.basename(path)}'. İçinde okunacak satır yok.")
    return parse_text_table(data, header=header, delimiter=delimiter)


def parse_text_table(text: str, header: bool = True, delimiter: str | None = None) -> pd.DataFrame:
    """CSV veya Excel'den kopyalanan (sekmeyle ayrılmış) metni tabloya çevirir."""
    if not text or not text.strip():
        raise DataImportError("Yapıştırılan içerik boş.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if delimiter is None:
        delimiter = "\t" if "\t" in text.split("\n", 1)[0] else _sniff_delimiter(text[:5000])
    try:
        raw = pd.read_csv(
            _io.StringIO(text), sep=delimiter, header=None, dtype=str,
            keep_default_na=False, skip_blank_lines=True, engine="python",
            quoting=csv.QUOTE_MINIMAL,
        )
    except Exception as exc:
        raise DataImportError("Metin tablo olarak okunamadı. Ayırıcı karakteri kontrol edin.",
                              detail=str(exc)) from exc
    raw = raw.astype(object)
    return _finish(raw, header, delimiter=delimiter)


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
        for c, n in df.attrs.get("merged_cols", {}).items():
            merged[c] = merged.get(c, 0) + n
        df = df.copy()
        df[FILE_COLUMN] = os.path.basename(f)
        frames.append(df)
    out = pd.concat(frames, ignore_index=True, sort=False)
    cols = [c for c in out.columns if c != FILE_COLUMN] + [FILE_COLUMN]
    out = out[cols]
    out.attrs = {"total_rows": totals} if totals else {}
    if inner:
        out.attrs["inner_totals"] = inner
    if merged:
        out.attrs["merged_cols"] = merged
    out.attrs["notes"] = [f"{len(files)} dosya okundu, {len(out):,} satır.".replace(",", ".")] + notes
    out.attrs["files"] = [os.path.basename(f) for f in files]
    return out


def read_source(path: str, sheet: str | None = None, header: bool = True) -> pd.DataFrame:
    if is_pattern(path):
        return read_folder(path, sheet, header)
    if not os.path.exists(path):
        raise DataImportError(f"Dosya bulunamadı: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in EXCEL_EXT:
        return read_excel(path, sheet, header)
    if ext in CSV_EXT:
        return read_csv(path, header)
    raise DataImportError(f"Desteklenmeyen dosya türü: {ext}. Excel (.xlsx) veya CSV seçin.")


# Excel çıktısı ayrı modülde (grafik ve şablon desteğiyle). Eski adlar korunur.
from .excel_out import safe_sheet_name, write_excel  # noqa: E402,F401
