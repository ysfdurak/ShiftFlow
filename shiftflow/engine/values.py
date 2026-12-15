"""Değer dönüştürme yardımcıları (Türkçe sayı biçimi, metin, tip tespiti)."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

_DATE_RE = r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}(\s+\d{1,2}:\d{2}(:\d{2})?)?$"
_NUM_RE = re.compile(r"^[+-]?(\d+([.,]\d*)?|[.,]\d+)([eE][+-]?\d+)?$")
# Yıl başta (ISO 2026-11-02, 2026/11/02): her zaman yıl-ay-gün okunur.
_YEAR_FIRST_RE = r"^\d{4}[./-]\d{1,2}[./-]\d{1,2}(?:[ T]|$)"


def parse_dates(values):
    """Tarih metnini tarihe çevirir: gg.aa.yyyy gün başta, yyyy-aa-gg (ISO) yıl başta.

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
    out = pd.to_datetime(txt.mask(ymd), dayfirst=True, errors="coerce", format="mixed")
    if ymd.any():
        iso = pd.to_datetime(txt[ymd], dayfirst=False, yearfirst=True, errors="coerce", format="mixed")
        out[ymd] = iso
    out.index = s.index
    return out.iloc[0] if scalar else out


def _parse_number_text(text: str):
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
    percent = t.endswith("%") or t.startswith("%")
    t = t.strip("%")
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


def to_number(series: pd.Series) -> tuple[pd.Series, int]:
    """Seriyi sayıya çevirir. (sonuç, çevrilemeyen dolu hücre sayısı) döner."""
    if pd.api.types.is_bool_dtype(series):
        return series.astype(float), 0
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float), 0
    out = np.full(len(series), np.nan)
    bad = 0
    for i, v in enumerate(series.to_numpy(dtype=object)):
        if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA:
            continue
        if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
            out[i] = float(v)
            continue
        s = str(v)
        if not s.strip():
            continue
        p = _parse_number_text(s)
        if p is None:
            bad += 1
        else:
            out[i] = p
    return pd.Series(out, index=series.index, name=series.name), bad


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


def tr_title(s: str) -> str:
    return " ".join(tr_upper(w[:1]) + tr_lower(w[1:]) for w in s.split(" "))


MOSTLY_DATES = 0.8  # dolu hücrelerin en az bu kadarı tarihse sütun tarih kalır, kalanlar bildirilir


def _mostly_dates(s: pd.Series, col, warnings: list[str]):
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
    parsed = parse_dates(s)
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


def infer_types(df: pd.DataFrame, min_ratio: float = 1.0, mostly_dates: bool = False) -> pd.DataFrame:
    """Metin olarak okunan sütunlarda sayı ve tarih tipini tahmin eder.

    Bir sütun yalnızca dolu hücrelerinin tamamı sayıya çevrilebiliyorsa
    sayı yapılır. Başında sıfır olan kodlar ("00123") metin kalır, çünkü
    bunlar genellikle ürün/lokasyon kodudur.

    ``mostly_dates`` açıksa (kaynak okuma) dolu hücrelerinin çoğu tarih olan sütun tarih
    kalır; okunamayan hücreler boş bırakılır ve ``out.attrs["read_warnings"]``e yazılır.
    """
    out = df.copy()
    read_warnings: list[str] = []
    for col in out.columns:
        s = out[col]
        if s.dtype != object and not pd.api.types.is_string_dtype(s):
            continue
        filled = s[~is_empty(s)]
        if filled.empty:
            continue
        sample = filled.head(2000)
        stxt = sample.astype(str).str.strip()
        if stxt.str.match(_DATE_RE).all():
            parsed = parse_dates(s)
            if parsed[~is_empty(s)].notna().all():
                out[col] = parsed
                continue
        if mostly_dates:
            parsed = _mostly_dates(s, col, read_warnings)
            if parsed is not None:
                out[col] = parsed
                continue
        if sample.astype(str).str.strip().str.match(r"^0\d+$").any():
            continue
        # 16+ haneli tam sayılar (barkod, seri no, IBAN parçası) sayıya çevrilince
        # son haneleri yuvarlanır ve farklı kodlar aynı değere düşer: metin kalır.
        if filled.astype(str).str.strip().str.match(r"^[+-]?\d{16,}$").any():
            continue
        _, bad_sample = to_number(sample)
        if bad_sample and not sample.astype(str).str.strip().str.match(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}").all():
            continue  # açıkça metin sütunu; tamamını taramaya gerek yok
        txt = filled.astype(str).str.strip()
        if txt.str.match(r"^0\d+$").any():
            continue
        num, bad = to_number(filled) if not bad_sample else (None, 1)
        if bad == 0:
            full, _ = to_number(s)
            if (full.dropna() % 1 == 0).all() and full.notna().any():
                full = full.astype("Int64") if full.isna().any() else full.astype("int64")
            out[col] = full
            continue
        if txt.str.match(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}").all():
            parsed = parse_dates(txt)
            if parsed.notna().all():
                out[col] = parse_dates(s)
    if read_warnings:
        out.attrs["read_warnings"] = read_warnings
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
    vals = series.to_numpy(dtype=object)
    out = []
    for v in vals:
        if v is None or v is pd.NA or (isinstance(v, float) and np.isnan(v)):
            out.append(None)
        elif isinstance(v, (float, np.floating)) and float(v).is_integer():
            out.append(str(int(v)))
        elif isinstance(v, pd.Timestamp):
            out.append(v.isoformat())
        else:
            s = str(v).strip()
            out.append(s if s else None)
    return pd.Series(out, index=series.index, dtype=object)
