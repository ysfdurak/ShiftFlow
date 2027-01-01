"""Değer dönüştürme yardımcıları (Türkçe sayı biçimi, metin, tip tespiti)."""

from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar

import numpy as np
import pandas as pd

_DATE_RE = r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}(\s+\d{1,2}:\d{2}(:\d{2})?)?$"
_NUM_RE = re.compile(r"^[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$")
# Yıl başta (ISO 2026-11-02, 2026/11/02): her zaman yıl-ay-gün okunur.
_YEAR_FIRST_RE = r"^\d{4}[./-]\d{1,2}[./-]\d{1,2}(?:[ T]|$)"


_DAY_MONTH_RE = r"^(\d{1,2})([./-])(\d{1,2})[./-]\d{2,4}(?:\s+(.*))?$"


def date_votes(values) -> tuple[int, int]:
    """(gün başta, ay başta) olduğu kesin olan değer sayısı: 25/1/2024 ve 1/25/2024."""
    p = pd.Series(values, dtype="object").astype("string").str.strip().str.extract(_DAY_MONTH_RE)
    a, b = pd.to_numeric(p[0], errors="coerce"), pd.to_numeric(p[2], errors="coerce")
    return int(((a > 12) & (b <= 12)).sum()), int(((b > 12) & (a <= 12)).sum())


def date_order(values, hint: str | None = None) -> str:
    """Sütunun gün-ay sırası: 'dmy' ya da 'mdy'. Karar sütun için bir kez verilir; değer değer çözülünce
    "1/25/2024" 25 Ocak, hemen altındaki "1/2/2024" 1 Şubat oluyordu (ABD dosyaları, 22 Aralık 2026).

    Sıra: 12'den büyük parça gündür; nokta varsa gün başta; hep aynı kalan parça gündür (1/1, 2/1 … 12/1 ABD'de
    aylık liste); AM/PM varsa ay başta; sonra ``hint`` (dosyanın öbür tarih sütunları); yoksa gün başta."""
    p = pd.Series(values, dtype="object").dropna().astype("string").str.strip().str.extract(_DAY_MONTH_RE).dropna(subset=[0])
    if p.empty:
        return "dmy"
    a, b = pd.to_numeric(p[0]), pd.to_numeric(p[2])
    dmy, mdy = int(((a > 12) & (b <= 12)).sum()), int(((b > 12) & (a <= 12)).sum())
    if dmy != mdy:
        return "mdy" if mdy > dmy else "dmy"
    if p[1].eq(".").any():
        return "dmy"
    if a.nunique() >= 3 and b.nunique() == 1:
        return "mdy"
    if b.nunique() >= 3 and a.nunique() == 1:
        return "dmy"
    if p[3].str.contains(r"\b[ap]\.?m\b", case=False, regex=True).fillna(False).any():
        return "mdy"
    return hint or "dmy"


def _order_unknown(values) -> bool:
    """Bütün günler 12 ve altında, işaret eğik çizgi ve iki parça da değişken ya da ikisi de sabit: sıra değerden anlaşılmıyor."""
    p = pd.Series(values, dtype="object").astype("string").str.strip().str.extract(_DAY_MONTH_RE).dropna(subset=[0])
    if p.empty or not p[1].eq("/").all() or p[0].eq(p[2]).all():
        return False
    return date_order(values, "mdy") != date_order(values, "dmy")


def parse_dates(values, order: str | None = None):
    """Tarih metnini tarihe çevirir: gg.aa.yyyy gün başta, yyyy-aa-gg (ISO) yıl başta.
    Sütunda sıra ``date_order`` ile bir kez belirlenir (ABD dosyasında ay başta).

    pandas'ın ``dayfirst=True`` seçeneği ISO metne de uygulanır ve
    "2026-11-02"yi 11 Şubat okur; bu yüzden yıl başta olan değerler ayrıca
    ``dayfirst=False`` ile çözülür. Tek değer verilirse tek Timestamp (ya da NaT) döner.
    Çevrilemeyen değer NaT olur.
    """
    scalar = not isinstance(values, pd.Series)
    s = pd.Series([values]) if scalar else values
    if pd.api.types.is_datetime64_any_dtype(s):
        return s.iloc[0] if scalar else s
    txt = s.astype("string").str.strip()
    txt = txt.mask(txt.eq(""))
    ymd = txt.str.match(_YEAR_FIRST_RE).fillna(False).astype(bool)
    first = (order or date_order(txt.mask(ymd))) == "dmy"
    out = pd.to_datetime(txt.mask(ymd), dayfirst=first, errors="coerce", format="mixed")
    if ymd.any():
        iso = pd.to_datetime(txt[ymd], dayfirst=False, yearfirst=True, errors="coerce", format="mixed")
        out[ymd] = iso
    out.index = s.index
    return out.iloc[0] if scalar else out


_GROUPED = {",": re.compile(r"[1-9]\d{0,2}(,\d{3})+"), ".": re.compile(r"[1-9]\d{0,2}(\.\d{3})+")}


def number_votes(values) -> list[int]:
    """Sütundaki sayı yazımının kanıtı: [Türkçe (1.234,56), İngilizce (1,234.56), belirsiz virgül (1,234), belirsiz nokta (1.234)]."""
    tr = en = amb_c = amb_d = 0
    for v in values:
        if not isinstance(v, str):
            continue
        t = re.sub(r"[\s ₺$€£%+()-]|TL", "", v)
        c, d = t.count(","), t.count(".")
        if not (c or d) or not t.replace(",", "").replace(".", "").isdigit():
            continue
        if c and d:
            if t.rfind(",") > t.rfind("."):
                tr += 1
            else:
                en += 1
        elif c:
            if not _GROUPED[","].fullmatch(t):
                tr += c == 1
            elif c > 1:
                en += 1
            else:
                amb_c += 1
        elif not _GROUPED["."].fullmatch(t):
            en += d == 1
        elif d > 1:
            tr += 1
        else:
            amb_d += 1
    return [tr, en, amb_c, amb_d]


def number_style(values, hint: str | None = None) -> str:
    """Sütunun sayı yazımı: 'tr' ya da 'en'. Karar sütun için bir kez verilir: "1.5" ile aynı sütundaki "1.234"
    binlik sayılıp 1234 oluyordu; İngilizce dosyada "1,234" de 1,234 okunuyordu (22 Aralık 2026)."""
    tr, en, _, _ = number_votes(values)
    if tr != en:
        return "en" if en > tr else "tr"
    return hint or "tr"


def _parse_number_text(text: str, style: str = "tr"):
    """'1.234,56' / '1234.56' / '1,5' / '%12' gibi metinleri sayıya çevirir.

    Başarısız olursa None döner. Türk yerel ayarı esas alınır:
    hem nokta hem virgül varsa sondaki ayırıcı ondalıktır; yalnız virgül
    varsa virgül ondalıktır; yalnız nokta ve tam üç haneli gruplar varsa
    ("1.234.567") nokta binlik ayırıcıdır.
    """
    t = text.strip().replace(" ", "").replace(" ", "")
    if not t:
        return None
    for sym in ("₺", "TL", "$", "€"):
        t = t.replace(sym, "")
    neg = len(t) > 2 and t[0] == "(" and t[-1] == ")"  # muhasebe yazımı: (1.250,00) eksi demektir
    if neg:
        inner = _parse_number_text(t[1:-1], style) if t[1:2].isdigit() or t[1:2] in "%.," else None
        return None if inner is None else -inner
    percent = t.endswith("%") or t.startswith("%")
    t = t.strip("%")
    if style == "en":
        # İngilizce yazım: virgül binlik, nokta ondalık. Kendi biçimi açıkça Türkçe olan değer (1.234,56) aşağıdaki kuralla okunur.
        if _GROUPED[","].fullmatch(t.lstrip("+-").split(".")[0]):
            t = t.replace(",", "") if t.count(".") <= 1 else t
        if t.count(".") == 1 and "," not in t:
            if not _NUM_RE.match(t):
                return None
            return float(t) / 100 if percent else float(t)
    if "," in t and "." in t:
        # Ondalık ayırıcı sondaki işarettir; önündeki kısım ya düz rakam ya da
        # düzgün üçlü gruplar olmalı ("1.2.34,56" gibi bozuk gruplama sayı sayılmaz).
        dec, grp = (",", ".") if t.rfind(",") > t.rfind(".") else (".", ",")
        whole, _, frac = t.rpartition(dec)
        if dec in whole or not re.fullmatch(r"[+-]?\d{1,3}(" + re.escape(grp) + r"\d{3})+", whole) or (frac and not frac.isdigit()):
            return None
        t = whole.replace(grp, "") + "." + frac
    elif "," in t:
        if t.count(",") > 1:
            if not re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+", t):
                return None
            t = t.replace(",", "")
        else:
            t = t.replace(",", ".")
    elif t.count(".") > 1 or re.fullmatch(r"[+-]?\d{1,3}(\.\d{3})+", t):
        # 1.234.567 veya 12.345 -> binlik ayırıcı
        # (12.345 belirsizdir; Türk raporlarında binlik kabul edilir).
        # 01.11.2026 gibi tarihler 3'lü gruplara uymadığı için sayı sayılmaz.
        if not re.fullmatch(r"[+-]?\d{1,3}(\.\d{3})+", t):
            return None
        t = t.replace(".", "")
    if not _NUM_RE.match(t):
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return v / 100 if percent else v


# İngilizce yazımda binlik ayırıcılı sayı: 1,000 / 12,500 / 1,000.5 (baştaki sıfır olamaz).
_EN_THOUSANDS = re.compile(r"[+-]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?")


def en_number(value):
    """İngilizce arayüzde yazılan '1,000'i '1000' yapar; başka değeri olduğu gibi döner.

    Motor ve kayıtlı akış dilden bağımsızdır (Türkçe: virgül ondalık); arayüz değeri motora vermeden
    önce çevirir. Tarayıcı demosu ve masaüstü aynı kuralı kullanır (çok gözlü tarama M22)."""
    if isinstance(value, str) and _EN_THOUSANDS.fullmatch(value.strip()):
        return value.strip().replace(",", "")
    return value


RELATIVE_DAYS = {"bugün": 0, "bugun": 0, "today": 0, "dün": -1, "dun": -1, "yesterday": -1}


def relative_date(text, now=None):
    """Filtrede 'bugün' / 'dün' (today / yesterday): çalıştırıldığı güne göre tarih; değilse None."""
    k = RELATIVE_DAYS.get(tr_lower(str(text).strip()), RELATIVE_DAYS.get(str(text).strip().lower()))
    if k is None:
        return None
    return pd.Timestamp(now if now is not None else pd.Timestamp.now()).normalize() + pd.Timedelta(days=k)


# Dosyanın dibindeki toplam satırı: WMS ve Excel çıktılarında veri gibi okunur, toplamlar iki katına çıkar.
_TOTAL_CELL = re.compile(r"(genel |ara |alt )?toplam(lar)?|(grand |sub ?)?totals?")


def is_total_cell(v) -> bool:
    if not isinstance(v, str):
        return False
    t = " ".join(v.split()).strip(" :.")
    return bool(_TOTAL_CELL.fullmatch(tr_lower(t)) or _TOTAL_CELL.fullmatch(t.lower()))


def total_rows(df: pd.DataFrame, tail: int = 3) -> list[int]:
    """Son dolu satırlardaki toplam satırlarının sırası (0'dan). Yalnız tablonun dibine bakılır:
    ortadaki 'Toplam' adlı bir ürün ya da bölge veri sayılır."""
    out = []
    for i in range(len(df) - 1, max(len(df) - 1 - tail, 0), -1):
        if not any(is_total_cell(v) for v in df.iloc[i].tolist()):
            break
        out.append(i)
    return sorted(out)


_WEAK_TOTAL = re.compile(r"^(sub ?total|total|toplam|ara toplam|alt toplam)\b.+|.+\s(toplamı?|total)$")


def _cell_number(v, style: str = "tr"):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float, np.integer, np.floating)):
        return None if v != v else float(v)
    return _parse_number_text(v, style) if isinstance(v, str) and v.strip() else None


def sum_rows(df: pd.DataFrame, styles: dict | None = None) -> tuple[list[int], list[int]]:
    """Tablonun içindeki toplam satırları: (adında toplam yazanlar, bölge gibi üst satırlar).

    Yalnız ada bakılmaz ('Toplam' adlı bir ürün olabilir): satırdaki sayılar, üstündeki bölümün toplamına eşit
    olmalı. Üst satır ('Batı Marmara' ve altındaki iller) adından anlaşılmaz; hemen altındaki en az iki satırın
    toplamına bütün sayı sütunlarında eşitse ve satırların en az %60'ı böyle grupların içindeyse sayılır
    (22 Aralık 2026, gerçek dosya denemesi; Otopano ve Kıyas ile aynı kural)."""
    n = len(df)
    if n < 4 or n > 20000:
        return [], []
    rows = df.to_numpy(dtype=object).tolist()
    labels = []
    for r in rows:
        kind = 0
        for v in r:
            if isinstance(v, str) and v.strip() and _parse_number_text(v) is None:
                t = tr_lower(" ".join(v.split()).strip(" :."))
                kind = 1 if is_total_cell(v) else 2 if _WEAK_TOTAL.match(t) else kind
                if kind:
                    break
            elif _cell_number(v) is not None:
                break  # toplam sözcüğü ilk sayıdan önce durur; sağdaki not ("total of June") sayılmaz
        labels.append(kind)
    named = any(labels)
    cols = []
    for c in range(df.shape[1]):
        vals = [_cell_number(r[c], (styles or {}).get(c, "tr")) for r in rows]
        text = sum(1 for r, x, k in zip(rows, vals, labels) if x is None and not k and isinstance(r[c], str) and r[c].strip() not in ("", "-"))
        got = sum(x is not None for x in vals)
        if got and text <= 0.15 * got:
            cols.append((vals, text == 0 and got >= 0.6 * n))

    def eq(a, b):
        return abs(a - b) <= max(0.05, abs(b) * 1e-6)

    # üst satırlar
    use = [vals for vals, full in cols if full][:8]
    skip = {i for i, k in enumerate(labels) if k == 1}
    parents: set[int] = set()
    if use and n >= 5 and any(abs(x or 0) > 1 for x in use[0]):
        neg = any((x or 0) < 0 for x in use[0])
        kids = 0
        for turn in range(3):
            seq = [i for i in range(n) if i not in skip and i not in parents]
            found, a = 0, 0
            while a < len(seq):
                v = [u[seq[a]] or 0.0 for u in use]
                end = -1
                if abs(v[0]) >= (2 if len(use) > 1 else 20):
                    s = [0.0] * len(use)
                    for k, j in enumerate(seq[a + 1:a + 151], 1):
                        s = [x + (u[j] or 0.0) for x, u in zip(s, use)]
                        if k >= 2 and all(abs(x - y) <= 0.05 + min(k * 0.5, abs(y) * 0.002) for x, y in zip(s, v)):
                            end = a + k
                            break
                        if not neg and s[0] > v[0] * 1.002 + 0.05:
                            break
                if end > 0:
                    parents.add(seq[a])
                    found += 1
                    if not turn:
                        kids += end - a
                        a = end
                a += 1
            if not found:
                break
            if not turn and (found < 2 or (kids + found) / max(1, len(seq)) < 0.6):
                parents = set()
                break
    totals: list[int] = []
    if named and cols:
        body, sect, seen = [0.0] * len(cols), [0.0] * len(cols), 0
        for i in range(n):
            if i in parents:
                continue  # üst satır zaten altındakilerin toplamı; genel toplam yalnız altındakilerle tutar
            vals = [c[0][i] for c in cols]
            if labels[i] and seen:
                hit = sum(1 for q, v in enumerate(vals) if v and (eq(v, body[q]) or eq(v, sect[q])))
                miss = sum(1 for v in vals if v) - hit
                if hit and hit >= miss:
                    totals.append(i)
                    sect = [0.0] * len(cols)
                    continue
            seen += 1
            for q, v in enumerate(vals):
                if v:
                    body[q] += v
                    sect[q] += v
    return totals, sorted(parents)


_MINUS = "-\u2010\u2011\u2212\ufe63\uff0d"
_MINUS_STARTS = tuple(_MINUS[1:] + "\u2012\u2013($€₺Tt")
_MINUS_ENDS = tuple(_MINUS + "\u2012\u2013Ll$€₺)")
_CUR = r"(?:₺|TL|TRY|\$|€|USD|EUR)"
_MINUS_FORMS = re.compile(rf"(\()?\s*{_CUR}?\s*([{_MINUS}]|[\u2012\u2013](?=\S))?\s*{_CUR}?\s*(%?(?:\d[\d.,]*(?:e[-+]?\d+)?|[.,]\d+)%?)\s*{_CUR}?"
                          rf"(\s*[{_MINUS}]|(?<!\s)[\u2012\u2013])?\s*{_CUR}?\s*(\))?", re.I)


# Boş yerine tek başına yazılan tire (muhasebe biçiminde sıfır ya da boş: "-", "₺ -"): boş sayılır, uyarı çıkmaz
BLANK_DASH = re.compile(rf"\s*{_CUR}?\s*[-\u2010-\u2015\u2212]\s*{_CUR}?\s*", re.I)


def minus_text(text: str) -> str | None:
    """Eksi yazımları (ortak kural K3 eki): '−250' (U+2212), '–250', '250-', '(-250)', '1.250,50- TL' -> '-250' ailesi.

    Hücrenin tamamı sayı değilse ('10-20', '250-A', '0212-250', '-250-') None."""
    m = _MINUS_FORMS.fullmatch(text.strip())
    if not m:
        return None
    opened, lead, digits, trail, closed = m.groups()
    if bool(opened) != bool(closed) or (trail and (lead or opened)) or not (opened or lead or trail):
        return None
    return "-" + digits


def to_number(series: pd.Series, style: str | None = None, minus: list | None = None) -> tuple[pd.Series, int]:
    """Seriyi sayıya çevirir. (sonuç, çevrilemeyen dolu hücre sayısı) döner. Yazım (1.234,56 / 1,234.56) sütundan belirlenir.

    `minus` verilirse '250-', '−250', '(-250)' da eksi okunur ve bu hücreler listeye eklenir; çağıran sayısını ekranda söyler.
    Eski okumalı akışta (READING 1) bu yazımlar eskisi gibi okunmaz: kayıtlı akışın sonucu değişmez. Tür belirlenirken verilmez."""
    if pd.api.types.is_bool_dtype(series):
        return series.astype(float), 0
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float), 0
    out = np.full(len(series), np.nan)
    bad = 0
    arr = series.to_numpy(dtype=object)
    style = style or number_style(arr)
    for i, v in enumerate(arr):
        if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA:
            continue
        if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
            out[i] = float(v)
            continue
        s = str(v)
        if not s.strip():
            continue
        p = _parse_number_text(s, style)
        if p is None and minus is not None and _reading.get() >= 2 and (t := minus_text(s)):
            p = _parse_number_text(t, style)
            if p is not None:
                minus.append(s.strip())
        if p is None and minus is not None and BLANK_DASH.fullmatch(s):
            continue
        if p is None:
            bad += 1
        else:
            out[i] = p
    return pd.Series(out, index=series.index, name=series.name), bad


def near15(x, y) -> np.ndarray:
    """Farklı saklandığı hâlde 15 anlamlı hanede aynı olan sayı çiftleri (Excel'in karşılaştırma kuralı).

    4116,48 + 270,54 kayan noktada 4387,0199999999995 eder; hücredeki 4387,02 ile aynı tutardır. Yalnız çok yakın çiftler hane hane
    yazılıp bakılır. İki yanı da tam sayı olan çift olduğu gibi kalır: 16 haneli iki barkod birbirine eşit sayılmaz."""
    x, y = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    with np.errstate(invalid="ignore", over="ignore"):
        d = np.abs(x - y)
        near = (d > 0) & (d <= 1e-14 * np.maximum(np.abs(x), np.abs(y))) & ~((x == np.floor(x)) & (y == np.floor(y)))
    out = np.zeros(x.shape, dtype=bool)
    for i in np.flatnonzero(near):
        out[i] = f"{x[i]:.14e}" == f"{y[i]:.14e}"
    return out


def compare15(x: pd.Series, y, op: str) -> pd.Series:
    """Sayı sütununu sayıyla ya da sütunla karşılaştırır: = <> < > <= >=, 15 anlamlı haneyle. Boş hücre yalnız "<>" koşulunu sağlar."""
    a, b = x.to_numpy(dtype=float), y.to_numpy(dtype=float) if isinstance(y, pd.Series) else float(y)
    same = (a == b) | near15(a, b)
    res = {"=": lambda: same, "<>": lambda: ~same, "<": lambda: (a < b) & ~same, ">": lambda: (a > b) & ~same,
           "<=": lambda: (a < b) | same, ">=": lambda: (a > b) | same}[op]()
    return pd.Series(res, index=x.index, dtype=bool)


def minus_cells(series: pd.Series) -> list[str]:
    """Sayı yazılı metin sütununda eksi olduğu eski okumada anlaşılmayan hücreler ('250-', '−250'). Dolu hücrelerin çoğu sayı değilse
    (kod, not, telefon) boş liste. Eski akışın şeridi ve süzgecin notu bununla karar verir."""
    if not (series.dtype == object or pd.api.types.is_string_dtype(series)):
        return []
    text = [v for v in series.dropna().unique().tolist() if isinstance(v, str)]
    found = [v for v in text if v[-1:] in _MINUS_ENDS or v.strip()[:1] in _MINUS_STARTS or v.strip()[-1:] in _MINUS_ENDS]
    found = [v for v in found if (t := minus_text(v)) and _parse_number_text(v) is None and _parse_number_text(t) is not None]
    if not found:
        return []
    filled = series[~is_empty(series)]
    filled = filled[~filled.map(lambda v: isinstance(v, str) and BLANK_DASH.fullmatch(v) is not None).astype(bool)]
    with use_reading(READING):
        _, bad = to_number(filled, minus=[])
    if bad * 2 > len(filled):
        return []
    hit = set(found)
    return [v.strip() for v in filled.tolist() if v in hit]


def is_empty(series: pd.Series) -> pd.Series:
    """Boş hücre maskesi: NaN/None veya yalnız boşluktan oluşan metin."""
    mask = series.isna()
    if series.dtype == object or pd.api.types.is_string_dtype(series):
        s = series.astype("string")
        mask = mask | s.str.strip().eq("").fillna(False).astype(bool)
    return mask.astype(bool)


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def plain_lower(s: str) -> str:
    """Düz küçültme (I → i); İ olduğu gibi kalır, metnin boyu değişmez. İ de i yapılırsa KIL ile KİL birleşir."""
    return "İ".join(p.lower() for p in s.split("İ"))


# Harf kuralı: okuma sürümü 1'de (3.16.0 ve öncesi) yalnız Türkçe küçültme eşitlik sayılır ("kit-3" ile "KIT-3" ayrıdır). Eski akışın sonucu
# değişmesin diye kural akışla birlikte seçilir; yeni kural başka sonuç verecekse farklı çıkan yazım _letters'a düşer, Session söyler.
_new_letters: ContextVar[bool] = ContextVar("new_letters", default=False)
_letters: ContextVar[list | None] = ContextVar("letters", default=None)


@contextmanager
def watch_letters(new: bool = False):
    """Blok içinde eski ile yeni harf kuralının ayrıldığı yazımları toplar. new: hesap yeni harf kuralıyla yapılır (karşılaştırma için)."""
    seen: list = []
    a, b = _new_letters.set(new), _letters.set(None if new else seen)
    try:
        yield seen
    finally:
        _new_letters.reset(a)
        _letters.reset(b)


def old_letters() -> bool:
    return _reading.get() < 2 and not _new_letters.get()


def note_letters(a: str, b: str) -> None:
    seen = _letters.get()
    if seen is not None and len(seen) < 3:
        seen.append((a.strip(), b.strip()))


def fold_pair(s: str) -> tuple[str, str]:
    """Harf farkı gözetmeyen karşılaştırmanın iki okuması: (Türkçe, düz)."""
    return tr_lower(s), plain_lower(s)


def fold_pairs(texts: list[str]) -> list[tuple[str, str]]:
    """Metin listesinin fold_pair'leri. Metinler birleştirilip bir kez çevrilir: 100.000 kodda tek tek çevirmenin onda biri sürer."""
    joined = "\x00".join(texts)
    if "\ue003" not in joined:
        tr = tr_lower(joined).split("\x00")
        pl = joined.replace("İ", "\ue003").lower().replace("\ue003", "İ").split("\x00")
        if len(tr) == len(pl) == len(texts):
            return list(zip(tr, pl))
    return [fold_pair(t) for t in texts]


def _each(texts: list[str], fold) -> list[str]:
    """`fold`'u metin listesine tek seferde uygular (birleştir, çevir, ayır)."""
    out = fold("\x00".join(texts)).split("\x00")
    return out if len(out) == len(texts) else [fold(t) for t in texts]


def lower_all(texts: list[str]) -> list[str]:
    return _each(texts, tr_lower)


def skeletons(texts: list[str]) -> list[str]:
    """I, İ, ı, i farkı ve büyüklük silinmiş hâl: iki metin herhangi bir okumada eşitse iskeletleri de eşittir."""
    return _each(texts, lambda s: s.replace("I", "i").replace("İ", "i").replace("ı", "i").lower())


def _same_skeleton(texts: list[str], value: str) -> list[str]:
    """`value` ile herhangi bir okumada eşit olabilecek metinler: I, İ, ı, i farkı ve büyüklük silinince aynı kalanlar."""
    texts = [t for t in texts if len(t) == len(value)]
    v = skeletons([value])[0]
    return [t for t, k in zip(texts, skeletons(texts)) if k == v]


class FoldKeys:
    """Büyük/küçük harf duyarsız eşitlik (ortak kural K3 "Harf"): iki yazım Türkçe küçültmeyle YA DA düz küçültmeyle eşitse aynıdır.
    IST-01 = ist-01, ISI = ısı; KIL ile KİL ayrıdır. Harfler tek harfe indirilmez: indirilince 40 farklı kod çifti birleşmişti
    (27 Aralık 2026, ikinci tur).

    "kil" iki okumaya da uyar (KİL Türkçe, KIL düz). Sütunda ikisi de varsa Türkçe okuma geçerlidir, düz okuma eklenmez."""

    def __init__(self, texts):
        self.tr: dict[str, list] = {}
        self.pl: dict[str, list] = {}
        texts = [t for t in dict.fromkeys(texts) if isinstance(t, str)]
        self.exact = set(texts)
        self.simple = set()   # içinde I, İ, ı, i olmayanlar: iki okuma aynıdır, başka yazımla karışmaz
        for k in fold_pairs(texts):
            if "i" not in k[0] and "ı" not in k[0]:
                self.simple.add(k[0])
            elif k[1] not in self.tr.setdefault(k[0], []):
                self.tr[k[0]].append(k[1])
                self.pl.setdefault(k[1], []).append(k[0])

    def _turkish(self, k) -> bool:
        """Sütunda bu değerin yalnız Türkçe okumayla eşit olduğu başka bir yazım var mı (KIL için kıl)?"""
        return any(p != k[1] for p in self.tr.get(k[0], ()))

    def certain(self, pair: tuple) -> bool | None:
        """Hızlı yol: True yalnız kendi yazımı var, False hiç eşi yok, None ayrıntılı bakılmalı."""
        if "i" not in pair[0] and "ı" not in pair[0]:
            return pair[0] in self.simple
        tr, pl = self.tr.get(pair[0]), self.pl.get(pair[1])
        if tr is None and pl is None:
            return False
        return True if tr == [pair[1]] and pl == [pair[0]] else None

    def matches(self, text: str, pair: tuple | None = None) -> tuple[list, list]:
        """(eşit yazımlar, belirsiz kaldığı için eşlenmeyenler); öğeler fold_pair, önce Türkçe okuma. pair: hesaplanmış fold_pair."""
        k = pair or fold_pair(text)
        if "i" not in k[0] and "ı" not in k[0]:
            return ([k] if k[0] in self.simple else []), []
        same, plain = [(k[0], p) for p in self.tr.get(k[0], ())], [(t, k[1]) for t in self.pl.get(k[1], ()) if t != k[0]]
        if self._turkish(k):
            return same, plain
        ok = [x for x in plain if not self._turkish(x)]
        if old_letters():
            if ok:
                note_letters(text, next(t for t in self.exact if fold_pair(t) == ok[0]))
            return same, []
        return same + ok, [x for x in plain if x not in ok]


def fold_equal(texts: pd.Series, value: str) -> pd.Series:
    """Metin serisinde `value` ile harf farkı gözetmeden eşit olanlar."""
    near = list(dict.fromkeys(_same_skeleton([t for t in texts.tolist() if isinstance(t, str)], value)))
    hit = set(FoldKeys(near).matches(value)[0])
    ok = {t for t in near if fold_pair(t) in hit}
    return texts.isin(ok).astype(bool)


def fold_test(texts: pd.Series, value: str, test) -> pd.Series:
    """`test(metin, aranan)` (içerir, ile başlar, joker) iki okumanın birinde doğruysa doğru. Türkçe okuma düz okumanın
    göremediği bir değeri buluyorsa ("sinir" → SİNİR) sütun Türkçe yazılmıştır; düz okuma (SINIR) eklenmez."""
    v, old = fold_pair(value), old_letters()
    tr, pl = set(), set()
    seen = texts.unique().tolist()
    for t, x in zip(seen, fold_pairs(seen)):
        if test(x[0], v[0]):
            tr.add(t)
        if test(x[1], v[1]):
            pl.add(t)
    if tr - pl:
        return texts.isin(tr).astype(bool)
    keys = FoldKeys(texts) if pl - tr else None   # "istanbul" sütunda İSTANBUL olarak da yazılmışsa "IS*" onu bulmaz
    extra = {t for t in pl - tr if not keys._turkish(fold_pair(t))}
    if old:
        if extra:
            note_letters(value, min(extra))
        extra = set()
    return texts.isin(tr | extra).astype(bool)


def tr_title(s: str) -> str:
    return " ".join(tr_upper(w[:1]) + tr_lower(w[1:]) for w in s.split(" "))


# Sayı gibi görünen kod: telefon ("0532 676 39 86"), barkod, stok kodu ("00123"), ülke kodlu telefon. Sayıya çevrilirse baştaki sıfır ya da
# "+" sessizce gider; böyle tek değer varsa sütun metindir (ortak kural K3). "0", "0,5", "0.75" ve "+15" sayıdır.
ZERO_CODE = re.compile(r"0[\d\s]*\d|\+(?:\s*\d){11,}")


# Okuma sürümü (akış dosyasındaki "reading"). 1: boşluklu ya da "+"lı numara sayıya çevrilir, baştaki sıfır gider (3.16.0 ve öncesi).
# 2: metin kalır; hesaplar, ölçütler, süzgeç ve "Türü değiştir" 250-, −250, (-250) yazımlarını eksi okur (to_number minus). Eski akış 1 ile koşar: SOLDAN, UZUNLUK, "ile başlar" gibi adımların anlamı sessizce değişmesin.
READING = 2
_reading: ContextVar[int] = ContextVar("reading", default=READING)


@contextmanager
def use_reading(version: int):
    token = _reading.set(version)
    try:
        yield
    finally:
        _reading.reset(token)


def reading_version() -> int:
    return _reading.get()


def _first_reading(txt: pd.Series) -> bool:
    """Sütun birinci okumada sayı olur muydu: bitişik yazılmış sıfırlı ya da 16+ haneli kod yok (sayıya çevrilebildiğine çağıran bakar)."""
    return not any(re.fullmatch(r"0\d+|[+-]?\d{16,}", v) for v in txt.tolist())


_DIGIT_LINES = re.compile(r"\+?[0-9]+(?:\n\+?[0-9]+)*")


def _plain_codes(s: pd.Series, empty: pd.Series) -> pd.Series | None:
    """Dolu hücrelerinin hepsi yalnız rakam, boşluk ve baştaki "+" olan sütunun birinci okuması (_first_reading + to_number + _whole ile aynı
    sonuç, telefon sütununda yirmide bir süre). Başka yazım, bitişik sıfırlı ya da 15 haneden uzun kod varsa None: ayrıntılı yol karar verir."""
    text = s[~empty].tolist()
    if not text or not all(type(v) is str for v in text):
        return None
    raw = "\n".join(text)
    bare = raw.replace(" ", "").replace("\xa0", "")
    if raw.count("\n") != len(text) - 1 or not _DIGIT_LINES.fullmatch(bare):
        return None
    nums = bare.replace("+", "").split("\n")
    if max(map(len, nums)) > 15 or any(v[0] == "0" and v.isdigit() and len(v) > 1 for v in map(str.strip, text)):
        return None
    out = np.full(len(s), np.nan)
    out[~empty.to_numpy()] = np.array(list(map(int, nums)), dtype="float64")
    return _whole(pd.Series(out, index=s.index, name=s.name))


def first_reading(df: pd.DataFrame) -> pd.DataFrame:
    """İkinci okumayla okunmuş kaynağın birinci okumadaki hâli; değişen sütun yoksa df'nin kendisi. attrs["zero_codes"]: [(ilk satır,
    son satır, {sütun sırası: (sütun adı, sayı yazımı ipucu)})], klasör kaynağında dosya başına bir parça."""
    blocks, new = df.attrs.get("zero_codes") or [], {}
    # attrs tabloyla birlikte kopyalanır: satırı ya da sütunu değişmiş bir tabloda bilgi geçersizdir
    names = {p: n for _, _, cols in blocks for p, (n, _) in cols.items()}
    if not blocks or blocks[-1][1] != len(df) or any(p >= df.shape[1] or (str(df.columns[p]) != n and not n.startswith(("Sütun ", "Column ")))
                                                     for p, n in names.items()):
        return df
    for pos in {p for _, _, cols in blocks for p in cols}:
        col, parts, changed = df.iloc[:, pos], [], False
        for a, b, cols in blocks:
            s = col.iloc[a:b]
            empty = is_empty(s)
            if pos in cols and (fast := _plain_codes(s, empty)) is not None:
                parts.append(fast)
                changed = True
                continue
            filled = s[~empty]
            if pos in cols and _first_reading(filled.astype(str).str.strip()):
                style = number_style(filled.to_numpy(dtype=object), cols[pos][1])
                if to_number(filled, style)[1] == 0:
                    s, changed = _whole(to_number(s, style)[0]), True
            elif len(blocks) > 1:
                s = s.infer_objects()
            parts.append(s)
        if changed:
            new[pos] = parts[0] if len(parts) == 1 else pd.concat(parts)
    if not new:
        return df
    out = pd.concat([new.get(i, df.iloc[:, i]) for i in range(df.shape[1])], axis=1)
    out.columns = df.columns
    out.attrs = {k: v for k, v in df.attrs.items() if k != "zero_codes"}
    return out


def _whole(full: pd.Series) -> pd.Series:
    if (full.dropna() % 1 == 0).all() and full.notna().any():
        return full.astype("Int64") if full.isna().any() else full.astype("int64")
    return full


def _has_zero_code(txt: pd.Series) -> bool:
    # Python re: pandas'ın hızlı eşleyicisi (pyarrow) \s ile bölünmez boşluğu tanımıyor, masaüstü ile tarayıcı ayrışırdı
    return any(v[:1] in ("0", "+") and ZERO_CODE.fullmatch(v) for v in txt.tolist())


_EXP_CODE = re.compile(r"\d+[eE]\d+")


def _has_exp_code(txt: pd.Series) -> bool:
    """10E5, 2E3 gibi raf ya da ürün kodları: 10E4 ile 1E5 sayıya dönünce aynı koda iniyordu. Sütun yalnız rakam ve rakam+E+rakamsa koddur;
    ondalıklı ya da işaretli tek değer ("1.5E5", "1E+05", "-3") ölçüm sütunudur, sayı okunur (programlar üslü sayıyı böyle yazar)."""
    vals = txt.tolist()
    return any("E" in v or "e" in v for v in vals) and all(v.isdigit() or _EXP_CODE.fullmatch(v) for v in vals)


def exp_codes(series: pd.Series) -> bool:
    return _has_exp_code(series.dropna().astype(str).str.strip().loc[lambda t: t != ""])


def was_number(series: pd.Series) -> bool:
    """Metin okunan sütun eskiden sayı mı okunuyordu: bütün dolu değerleri sayı yazımında, içlerinde boşluklu ya da "+"lı kod var."""
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return False
    vals = [v.strip() for v in series.dropna().unique() if isinstance(v, str) and v.strip()]
    return any(ZERO_CODE.fullmatch(v) and not v.isdigit() for v in vals) and not any(re.fullmatch(r"0\d+", v) for v in vals) \
        and all(_parse_number_text(v) is not None for v in vals)


# Türkiye telefonu: "0532 519 94 87", "+90 (532) 519-94-87", "5325199487" aynı numaradır. Yazım farkı yalnız başlığı telefon diyen ve
# değerleri telefon olan sütunda gözetilmez. "0322-408-1623" ile "322-408-1623" cari kodunda iki ayrı kayıttır: başlık telefon demiyorsa
# birleştirilmez, söylenir (phone_note).
_PHONE_SEP = re.compile(r"[\s().\-]")
_PHONE = re.compile(r"(?:\+90|0090|90|0)?([2-58][0-9]{9})")
_PHONE_EXT = re.compile(r"\s*(?:/|\b(?:dahili|dah|ext|extension)\b\.?)\s*:?\s*([0-9]{1,6})\s*$", re.I)
_PHONE_NAME = re.compile(r"\b(?:tel|telefon\w*|telephone\w*|gsm\w*|cep|(?:cell|mobile)?phones?|cell|mobile|faks\w*|fax)(?:\b|(?=[0-9]))")
# Telefon da e-posta da taşıyabilen başlık: dolu hücrelerin (yalnız rakamlıların değil) en az %90'ı telefon olmalı
_CONTACT_NAME = re.compile(r"\b(?:iletişim|irtibat|contact)")
_CODE_NAME = re.compile(r"kod|code|ürün|product|\b(?:stok|stock|cari|sicil)")


def phone_key(text: str) -> str | None:
    """Telefonun alan koduyla on hanesi ("5325199487"), dahilisi varsa ekiyle ("2125729096/189"); telefon değilse None."""
    ext = _PHONE_EXT.search(text)
    m = _PHONE.fullmatch(_PHONE_SEP.sub("", text[:ext.start()] if ext else text))
    return m and (m.group(1) + "/" + ext.group(1) if ext else m.group(1))


def _header(series: pd.Series) -> str:
    name = str(series.name if series.name is not None else "").replace("_", " ")
    return tr_lower(re.sub(r"(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])", " ", name)).replace("ı", "i")   # "MOBILE", "TelNo"


def _phone_values(series: pd.Series) -> dict[str, str] | None:
    """{yazım: phone_key}; rakam taşıyan yazımların en az %90'ı telefon değilse None."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series) or pd.api.types.is_float_dtype(series):
        return None
    seen = [v if type(v) is str else str(v) for v in series.dropna().unique().tolist()]
    out: dict[str, str] = {}
    for part in (seen[:50], seen[50:]):   # çoğu sütun ilk elli yazımda elenir
        with_digits = [v for v in part if any(c.isdigit() for c in v)]
        found = {v: k for v in with_digits if (k := phone_key(v))}
        if len(found) * 10 < len(with_digits) * 9:
            return None
        out.update(found)
    return out or None


def phone_keys(series: pd.Series) -> dict[str, str] | None:
    """Sütun telefonsa {yazım: phone_key}, değilse None: başlık telefon demeli, kod dememeli ("Tel Kodu") ve değerler telefon olmalı.
    Eski okumalı akışta hep None: kayıtlı akışın sonucu değişmez."""
    if _reading.get() < 2 or _CODE_NAME.search(h := _header(series)):
        return None
    if _PHONE_NAME.search(h):
        return _phone_values(series)
    phones = _phone_values(series) if _CONTACT_NAME.search(h) else None
    return phones if phones and series.astype(str).isin(phones).sum() * 10 >= (~is_empty(series)).sum() * 9 else None


def phone_pair(left: pd.Series, right: pd.Series) -> tuple[dict, dict] | None:
    """Eşleştirmenin iki sütunu da telefonsa yazımları. Birinin başlığı telefon diyorsa ötekinin ("No") değerlerinin telefon olması ve
    başlığının kod dememesi yeter."""
    a, b = phone_keys(left), phone_keys(right)
    if not a and not b or any(_CODE_NAME.search(_header(s)) for s in (left, right)):
        return None
    a, b = a or _phone_values(left), b or _phone_values(right)
    return (a, b) if a and b else None


def equal_text(series: pd.Series, texts: pd.Series, value: str) -> pd.Series:
    """`series`'in metin hâli `texts` içinde `value`'ya eşit olanlar: harf farkı (fold_equal), telefon sütununda yazım farkı da gözetilmez."""
    m, key = fold_equal(texts, value), phone_key(value)
    phones = phone_keys(series) if key else None
    return m | texts.isin([v.strip() for v, k in phones.items() if k == key] + [v for v, k in phones.items() if k == key]) if phones else m


def phone_part(series: pd.Series, texts: pd.Series, value: str, op: str) -> pd.Series | None:
    """Telefon sütununda "içerir", "ile başlar", "ile biter": boşluk ve baştaki sıfır gözetilmeden. Telefon değilse None."""
    q = _PHONE_SEP.sub("", value)
    q = "0" + q[3:] if q.startswith("+90") else q
    phones = phone_keys(series) if len(q) >= 3 and q.isdigit() else None
    if not phones:
        return None
    test = {"startswith": lambda k: k.startswith(q) or ("0" + k).startswith(q), "endswith": lambda k: ("0" + k).endswith(q)}.get(op, lambda k: q in "0" + k[:10])
    return texts.isin([v for v, k in phones.items() if test(k)])


def phone_note(series: pd.Series, wanted) -> str | None:
    """Telefon sayılmayan sütunda `wanted` numaraları başka yazımla da geçiyorsa o satırların sayısı ve bir örneği; yoksa None."""
    if _reading.get() < 2 or pd.api.types.is_float_dtype(series) or pd.api.types.is_datetime64_any_dtype(series) or phone_keys(series):
        return None
    asked: dict[str, set] = {}
    for v in wanted:
        if isinstance(v, str) and (k := phone_key(v)):
            asked.setdefault(k, set()).add(v.strip())
    if not asked:
        return None
    other = {v for v in series.dropna().unique().tolist() if (k := phone_key(str(v))) in asked and str(v).strip() not in asked[k]}
    if not other:
        return None
    hit = series[series.isin(other)]
    return f"{len(hit)} satırda aynı numara başka yazılmış: {str(hit.iloc[0]).strip()}"


def match_note(left: pd.Series, right: pd.Series) -> str | None:
    """Eşleşmeyen sol anahtarlardan (match_keys çıktısı) numarası sağda başka yazımla bulunanların sayısı ve bir örneği; yoksa None."""
    if _reading.get() < 2:
        return None
    known = set(right.dropna().unique())
    lost = {v: k for v in left.dropna().unique() if v not in known and (k := phone_key(v))}
    same = {k for v in known if (k := phone_key(v))} if lost else set()
    hit = left[left.isin([v for v, k in lost.items() if k in same])]
    return f"{len(hit)} satırda aynı numara başka yazılmış: {hit.iloc[0]}" if len(hit) else None


def space_note(left: pd.Series, right: pd.Series) -> str | None:
    """Telefon demeyen iki metin sütununda yalnız boşluğu farklı yazıldığı hâlde eşleşen baştan sıfırlı kodların sayısı ve bir örneği; yoksa None."""
    if _reading.get() < 2 or any(pd.api.types.is_numeric_dtype(s) for s in (left, right)):
        return None
    a, b = normalize_key(left), normalize_key(right)
    known = set(b.dropna().unique())
    bare = {v: re.sub(r"\s", "", v) for v in a.dropna().unique() if v not in known and v[:1] in "0+" and ZERO_CODE.fullmatch(v)}
    if not bare or phone_pair(left, right):
        return None
    there = {re.sub(r"\s", "", v) for v in known if v[:1] in "0+" and ZERO_CODE.fullmatch(v)}
    hit = a[a.isin([v for v, c in bare.items() if c in there])]
    return f"{len(hit)} satırda aynı numara başka yazılmış: {hit.iloc[0]}" if len(hit) else None


def text_codes(series) -> bool:
    """Metin sütununda baştan sıfırlı, "+"lı ya da 10E5 gibi kod var mı: "0322 408 16 23" ile "322 408 16 23" sayı gibi karşılaştırılmaz."""
    if _reading.get() < 2 or pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return False
    vals = pd.Series([v.strip() for v in series.dropna().unique() if isinstance(v, str) and v.strip()], dtype=object)
    return _has_zero_code(vals) or _has_exp_code(vals)


MOSTLY_DATES = 0.8  # dolu hücrelerin en az bu kadarı tarihse sütun tarih kalır, kalanlar bildirilir


def table_hints(df: pd.DataFrame, delimiter: str | None = None) -> tuple[str | None, str | None]:
    """Dosya genelinin (sayı yazımı, tarih sırası): kendi başına belirsiz sütun ("1,234", "3/4/2024") buna göre okunur.
    Virgülle ayrılmış dosyada ondalık virgül olmaz; kanıt yoksa ayırıcı da işarettir."""
    tr = en = dmy = mdy = 0
    for i in range(df.shape[1]):
        s = df.iloc[:, i]
        if s.dtype != object and not pd.api.types.is_string_dtype(s):
            continue
        vals = [v for v in s.head(2000).to_numpy(dtype=object) if isinstance(v, str)]
        if not vals:
            continue
        a, b, _, _ = number_votes(vals)
        tr, en = tr + (a > b), en + (b > a)
        g, m = date_votes(vals)
        dmy, mdy = dmy + (g > m), mdy + (m > g)
    num = "en" if en > tr else "tr" if tr > en else {",": "en", ";": "tr"}.get(delimiter)
    return num, "mdy" if mdy > dmy else "dmy" if dmy > mdy else None


def _mostly_dates(s: pd.Series, col, warnings: list[str], hint=None):
    """Sütunun çoğu tarihse tarihe çevrilmiş seriyi döner; okunamayan hücreler boş kalır ve
    `warnings`'e satır numarasıyla yazılır. Tek bir metin hücre bütün sütunu metne çevirmesin
    (çok gözlü tarama M8: '03.11.2026 08:00' yazılmış ya da bozuk bir hücre). Uymuyorsa None."""
    filled = s[~is_empty(s)]
    if len(filled) < 2:
        return None
    txt = filled.astype(str).str.strip()
    like = txt.str.match(_DATE_RE)
    if like.mean() < MOSTLY_DATES:
        return None
    parsed = parse_dates(s, date_order(s, hint))
    bad = filled.index[parsed[filled.index].isna().to_numpy()]
    if len(bad) == 0 or (len(filled) - len(bad)) < MOSTLY_DATES * len(filled):
        return None
    pos = {k: i for i, k in enumerate(s.index)}
    shown = bad[:5]
    rows = ", ".join(str(pos[i] + 1) for i in shown) + (" …" if len(bad) > 5 else "")
    vals = ", ".join("'" + str(filled[i]).strip().replace("'", "’")[:20] + "'" for i in shown)
    warnings.append(f"'{col}' sütununda {len(bad)} hücre tarih olarak okunamadı ve boş bırakıldı: "
                    f"satır {rows} ({vals}). Sütun tarih olarak kaldı.")
    return parsed


def infer_types(df: pd.DataFrame, min_ratio: float = 1.0, mostly_dates: bool = False, delimiter: str | None = None) -> pd.DataFrame:
    """Metin olarak okunan sütunlarda sayı ve tarih tipini tahmin eder.

    Bir sütun yalnızca dolu hücrelerinin tamamı sayıya çevrilebiliyorsa
    sayı yapılır. Başında sıfır olan kodlar ("00123") metin kalır, çünkü
    bunlar genellikle ürün/lokasyon kodudur.

    ``mostly_dates`` açıksa (kaynak okuma) dolu hücrelerinin çoğu tarih olan sütun tarih
    kalır; okunamayan hücreler boş bırakılır ve ``out.attrs["read_warnings"]``e yazılır.
    """
    out = df.copy()
    read_warnings: list[str] = []
    num_hint, date_hint = table_hints(df, delimiter)
    zero, keep_zero = {}, _reading.get() >= 2
    for pos, col in enumerate(out.columns):
        s = out[col]
        if s.dtype != object and not pd.api.types.is_string_dtype(s):
            continue
        filled = s[~is_empty(s)]
        if filled.empty:
            continue
        sample = filled.head(2000)
        stxt = sample.astype(str).str.strip()
        if stxt.str.match(_DATE_RE).all():
            parsed = parse_dates(s, date_order(s, date_hint))
            if parsed[~is_empty(s)].notna().all():
                out[col] = parsed
                if num_hint == "en" and date_hint is None and _order_unknown(filled):
                    read_warnings.append(f"'{col}' sütununda gün ile ay ayırt edilemedi; tarihler gün/ay/yıl sırasıyla okundu. "
                                         "Dosya ay/gün/yıl yazıyorsa tarihi yıl-ay-gün biçiminde kaydedin.")
                continue
        if mostly_dates:
            parsed = _mostly_dates(s, col, read_warnings, date_hint)
            if parsed is not None:
                out[col] = parsed
                continue
        if _has_zero_code(stxt) if keep_zero else stxt.str.match(r"^0\d+$").any():
            zero[pos] = (str(col), num_hint)
            continue
        # 16+ haneli tam sayılar (barkod, seri no, IBAN parçası) sayıya çevrilince
        # son haneleri yuvarlanır ve farklı kodlar aynı değere düşer: metin kalır.
        if filled.astype(str).str.strip().str.match(r"^[+-]?\d{16,}$").any():
            continue
        style = number_style(filled.to_numpy(dtype=object), num_hint)
        _, bad_sample = to_number(sample, style)
        if bad_sample and not sample.astype(str).str.strip().str.match(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}").all():
            continue  # açıkça metin sütunu; tamamını taramaya gerek yok
        txt = filled.astype(str).str.strip()
        if keep_zero and _has_exp_code(txt):
            zero[pos] = (str(col), num_hint)
            continue
        if _has_zero_code(txt) if keep_zero else txt.str.match(r"^0\d+$").any():
            zero[pos] = (str(col), num_hint)
            continue
        num, bad = to_number(filled, style) if not bad_sample else (None, 1)
        if bad == 0:
            full, _ = to_number(s, style)
            out[col] = _whole(full)
            continue
        if txt.str.match(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}").all():
            parsed = parse_dates(txt, date_order(txt, date_hint))
            if parsed.notna().all():
                out[col] = parse_dates(s, date_order(txt, date_hint))
    if read_warnings:
        out.attrs["read_warnings"] = read_warnings
    out.attrs.pop("zero_codes", None)
    if zero and keep_zero:
        out.attrs["zero_codes"] = [(0, len(out), zero)]
    return out


def type_label(series: pd.Series) -> str:
    """Kullanıcıya gösterilecek sade tip adı."""
    if pd.api.types.is_bool_dtype(series):
        return "Evet/Hayır"
    if pd.api.types.is_integer_dtype(series):
        return "Tam sayı"
    if pd.api.types.is_numeric_dtype(series):
        return "Sayı"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "Tarih"
    return "Metin"


def type_kind(series: pd.Series) -> str:
    """İş akışında saklanan kaba tip: number / date / text."""
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    return "text"


def normalize_key(series: pd.Series) -> pd.Series:
    """Birleştirme anahtarını karşılaştırılabilir metne çevirir.

    1, 1.0 ve "1" aynı anahtar sayılır; baştaki/sondaki boşluk atılır.
    Boş anahtarlar None kalır (çağıran taraf eşleşmemelerini sağlar).
    """
    vals = series.to_numpy(dtype=object).tolist()
    if pd.api.types.is_integer_dtype(series) and not series.hasnans:
        return pd.Series(list(map(str, vals)), index=series.index, dtype=object)
    out = []
    for v in vals:
        if type(v) is str:
            out.append(v.strip() or None)
        elif v is None or v is pd.NA or (isinstance(v, float) and np.isnan(v)):
            out.append(None)
        elif isinstance(v, (float, np.floating)) and float(v).is_integer():
            out.append(str(int(v)))
        elif isinstance(v, pd.Timestamp):
            out.append(v.isoformat())
        else:
            s = str(v).strip()
            out.append(s if s else None)
    return pd.Series(out, index=series.index, dtype=object)


def match_keys(left: pd.Series, right: pd.Series) -> tuple[pd.Series, pd.Series, bool]:
    """İki tablonun anahtar sütunları, birbiriyle karşılaştırılacak hâlde: (sol, sağ, baştaki sıfır gözetilmedi mi).

    Telefon sütunlarında (phone_pair) "0532 676 39 86" = "0532 6763986" = "5326763986". Öteki sütunlarda baştan sıfırlı kodun yalnız
    boşluğu gözetilmez, sıfırı kalır ("0532 676 39 86" = "05326763986"); bu da söylenir (space_note). Öteki sütun sayıysa
    (baştaki sıfır orada zaten yok) boşluklu ya da "+"lı kod sıfırsız karşılaştırılır; çağıran bunu kullanıcıya söyler."""
    if _reading.get() < 2:
        return normalize_key(left), normalize_key(right), False
    out, zero = [], False
    pair = phone_pair(left, right)
    for s, other in ((left, right), (right, left)):
        k = normalize_key(s)
        if pair and not pd.api.types.is_numeric_dtype(s):
            tel = {v.strip(): t for v, t in pair[len(out)].items()}
            zero = zero or pd.api.types.is_numeric_dtype(other) and any(v != t for v, t in tel.items())
            k = pd.Series([tel.get(v, v) for v in k], index=k.index, dtype=object)
        elif not pd.api.types.is_numeric_dtype(s):
            codes = {v: re.sub(r"\s", "", v) for v in k.dropna().unique() if v[:1] in "0+" and not v.isdigit() and ZERO_CODE.fullmatch(v)}
            if codes and pd.api.types.is_numeric_dtype(other):
                codes, zero = {v: str(int(c)) for v, c in codes.items()}, True
            if codes:
                k = pd.Series([codes.get(v, v) for v in k], index=k.index, dtype=object)
        out.append(k)
    return out[0], out[1], zero
