"""ShiftFlow tarayıcı demosu için köprü.

Tarayıcıdaki JavaScript arayüzü yalnızca `dispatch(ad, json_argümanlar)`
fonksiyonunu çağırır ve JSON metin geri alır. Motor (shiftflow.engine)
masaüstü uygulamasıyla AYNI koddur; burada yalnızca:

- örnek (sentetik) veri üretilir,
- oturumun durumu arayüzün çizebileceği sade bir sözlüğe çevrilir,
- hatalar {"ok": false, "error": ...} olarak döndürülür.

Bu dosya Pyodide (tarayıcıda Python) içinde çalışır; testlerde ve yerel
geliştirme sunucusunda (dev_server.py) normal Python ile de çalışır.
Ağ bağlantısı kurmaz; dosyalar tarayıcının sanal diskindeki /tmp altındadır.
"""

from __future__ import annotations

import json
import math
import os
import random
import re
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import shiftflow
from shiftflow.engine import Session, ShiftFlowError, operations, variants
from shiftflow.engine import excel_en, excel_out
from shiftflow.ui import dil
from shiftflow.engine import io as sio
from shiftflow.engine.io import screen_date
from shiftflow.engine.session import data_period
from shiftflow.engine.values import en_number, type_kind

WORK_DIR = os.environ.get("SFWEB_DIR", "/tmp/sfweb")
PREVIEW_ROWS = 200
MAX_UPLOAD_ROWS = 200_000

_session = Session()
_day = 0  # örnek verinin kaçıncı günü (Yeni günün verisi düğmesi artırır)
_sample_bound: set[str] = set()  # örnek veriyle dolu kaynaklar (kişinin dosyası bağlanınca çıkar: M34)


# ================================================================ örnek veri
_NAMES = ["Ayşe Kaya", "Mehmet Demir", "Elif Şahin", "Burak Yıldız", "Zeynep Arslan", "Emre Koç",
          "Selin Aydın", "Can Öztürk", "Deniz Çelik", "Hakan Polat", "Merve Kurt", "Okan Aksoy",
          "Gizem Erdem", "Serkan Tekin", "Ece Güneş", "Tolga Kaplan", "Buse Yalçın", "Kerem Şen"]
_TEAMS = ["Toplama 1", "Toplama 2", "Paketleme"]
_ZONES = ["A Blok", "B Blok", "Soğuk Oda", "Yüksek Raf"]
_SHIFTS = [("Sabah", 7), ("Akşam", 15), ("Gece", 23)]


# İngilizce arayüzde örnek de İngilizcedir: sütun, bölge, vardiya, ekip ve özet adları (23 Aralık 2026'ya kadar İngilizce
# demo "Pivot: rows [Bölge]" gösteriyordu). Sayılar ve bilerek konan sorunlar iki dilde aynıdır.
_EN = {
    "Vardiya verisi": "Shift data", "Personel listesi": "Staff list", "Bölge özeti": "Zone summary",
    "Personel performansı": "Staff performance", "Tarih": "Date", "Vardiya": "Shift", "Personel ID": "Staff ID", "Bölge": "Zone",
    "Sipariş No": "Order No", "Toplanan Adet": "Units Picked", "Hatalı Adet": "Units Wrong", "Süre (dk)": "Time (min)",
    "Ad Soyad": "Name", "Ekip": "Team", "Adet/Saat": "Units/Hour", "Hata %": "Error %", "Durum": "Status",
    "Hedefte": "On target", "Hedef altı": "Below target", "Listede yok": "Not on the list", "Toplam Adet": "Total Units",
    "Toplam Süre (dk)": "Total Time (min)", "Hatalı": "Wrong", "Sabah": "Morning", "Akşam": "Evening", "Gece": "Night",
    "A Blok": "Block A", "A Blok ": "Block A ", "a blok": "block a", "B Blok": "Block B", "Soğuk Oda": "Cold Room",
    "Yüksek Raf": "High Rack", "Toplama 1": "Picking 1", "Toplama 2": "Picking 2", "Paketleme": "Packing",
    **dict(zip(_NAMES, ["Alice Reed", "Martin Shaw", "Ella Frost", "Ben Foster", "Zoe Palmer", "Eric Lane", "Sara Quinn", "Carl Booth",
                        "Dana Hughes", "Henry Cole", "Mary Kent", "Owen Price", "Gina Marsh", "Sam Turner", "Ivy Dawson",
                        "Tom Barker", "Beth Curtis", "Kevin Doyle"])),
}


def _o(text: str) -> str:
    """Örnekteki adın arayüz dilindeki karşılığı."""
    return _EN.get(text, text) if dil.LANG == "en" else text


def _sample(day: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """sample_frames'in arayüz dilindeki hâli."""
    frames = sample_frames(day)
    if dil.LANG != "en":
        return frames
    return tuple(df.rename(columns=_EN).apply(lambda c: c if pd.api.types.is_numeric_dtype(c) or str(c.dtype).startswith("datetime")
                                              else c.map(lambda v: _EN.get(v, v))) for df in frames)


def sample_frames(day: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sentetik vardiya verisi + personel listesi. Gerçek kişi/şirket verisi değildir.

    Bilerek konan sorunlar (demoda uygulamanın yakaladığını göstermek için):
    - 'A Blok' bazı satırlarda 'A Blok ' (sonda boşluk) ve 'a blok' yazılmış,
    - iki personel (P019, P020) personel listesinde yok,
    - birkaç satırda Toplanan Adet 0.
    """
    rng = random.Random(1000 + day)
    base = datetime(2026, 11, 2) + timedelta(days=day)
    rows = []
    order = 50000 + day * 1000
    for shift, start in _SHIFTS:
        people = rng.sample(range(1, 21), 14)
        for pid in people:
            for _ in range(rng.randint(3, 6)):
                order += 1
                zone = rng.choice(_ZONES)
                if zone == "A Blok":
                    r = rng.random()
                    zone = "A Blok " if r < 0.12 else ("a blok" if r < 0.2 else zone)
                qty = rng.randint(20, 160)
                if rng.random() < 0.02:
                    qty = 0
                minutes = max(5, int(qty / rng.uniform(1.2, 2.6)))
                errors = rng.choices([0, 0, 0, 1, 2, 3], k=1)[0] if qty else 0
                t = base + timedelta(hours=start, minutes=rng.randint(0, 470))
                rows.append({
                    "Tarih": t.replace(second=0),
                    "Vardiya": shift,
                    "Personel ID": f"P{pid:03d}",
                    "Bölge": zone,
                    "Sipariş No": f"SP-{order}",
                    "Toplanan Adet": qty,
                    "Hatalı Adet": errors,
                    "Süre (dk)": minutes,
                })
    data = pd.DataFrame(rows).sort_values("Tarih", kind="mergesort").reset_index(drop=True)
    staff = pd.DataFrame([
        {"Personel ID": f"P{i + 1:03d}", "Ad Soyad": _NAMES[i], "Ekip": _TEAMS[i % 3]}
        for i in range(len(_NAMES))
    ])
    return data, staff


# ================================================================ dönüştürme yardımcıları
def _cell(v):
    if v is None or v is pd.NA or v is pd.NaT:
        return None
    if isinstance(v, (pd.Timestamp, datetime)):
        if pd.isna(v):
            return None
        return screen_date(v)
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer, int)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return int(f) if f.is_integer() and abs(f) < 1e15 else round(f, 6)
    return str(v)


def _date_has_time(series) -> bool:
    v = series.dropna()
    return bool(len(v)) and bool((v.dt.floor("D") != v).any())


def _col_cell(series):
    """Sütun başına hücre çevirici: tarih-saat sütununda gece yarısı da saatiyle yazılır.

    Önceden her hücre ayrı biçimleniyordu; 00:00'daki değer '03.11.2026' görünüyor, komşuları
    '02.11.2026 23:00' gibi saatliydi (çok gözlü tarama M76)."""
    if pd.api.types.is_datetime64_any_dtype(series) and _date_has_time(series):
        def f(v):
            if v is None or v is pd.NaT or (isinstance(v, (pd.Timestamp, datetime)) and pd.isna(v)):
                return None
            return screen_date(v, time=True) if isinstance(v, (pd.Timestamp, datetime)) else _cell(v)
        return f
    return _cell


_YEAR_FORMULA = re.compile(r"^\s*=?\s*(YIL|YEAR)\s*\(", re.IGNORECASE)


def _year_columns(dataset, df) -> set:
    """YIL()/YEAR() ile üretilen ya da adı 'Yıl' olan sütunlar binlik ayırıcısız gösterilir (M44)."""
    ds = _session.workflow.datasets.get(dataset)
    made = {str(st.params.get("name")) for st in (ds.steps if ds else [])
            if st.op == "calc" and _YEAR_FORMULA.match(str(st.params.get("formula", "")))}
    return excel_out.year_columns(df, made)


def _err(exc: Exception) -> dict:
    if isinstance(exc, ShiftFlowError):
        cause = getattr(exc, "cause", None)
        if isinstance(cause, ShiftFlowError):
            return {"ok": False, "error": cause.message, "detail": cause.detail}
        return {"ok": False, "error": exc.message, "detail": exc.detail}
    return {"ok": False, "error": f"Beklenmeyen hata: {type(exc).__name__}: {exc}", "detail": ""}


def _status(st, index: int) -> dict:
    found = {c: v for c, v in (st.variants or {}).items() if v}
    return {
        "index": index,
        "label": st.label,
        "rows_before": st.rows_before,
        "rows_after": st.rows_after,
        "cols_after": st.cols_after,
        "messages": list(st.messages or []),
        "warnings": list(st.warnings or []),
        "error": None if st.error is None else (st.error.message if isinstance(st.error, ShiftFlowError) else str(st.error)),
        "variants": {c: [{"keep": k, "forms": forms} for k, forms in g.items()] for c, g in found.items()},
        "ignored": list(getattr(st, "ignored", []) or []),
    }


# ================================================================ komutlar
def meta(a=None):
    if (a or {}).get("lang"):
        dil.set_language(a["lang"])  # başlıksız sütun adı ve Excel'deki uyarılar dile göre
    return {
        "version": shiftflow.__version__,
        "conditions": operations.CONDITION_OPS,
        "no_value": sorted(operations.NO_VALUE_OPS),
        "aggs": operations.AGG_FUNCS,
        "cases": operations.TEXT_CASES,
        "checks": operations.CHECKS,
        "date_groups": operations.DATE_GROUPS,
        "labels": {k: o.label for k, o in operations.REGISTRY.items()},
        # Masaüstü diyaloglarıyla aynı seçenekler (demo = masaüstü, 15 Aralık 2026).
        "type_targets": operations.TYPE_TARGETS,
        "join_types": operations.JOIN_TYPES,
        "shifts": [x["name"] for x in _session.shifts],
    }


def reset(_=None):
    global _session, _day
    _session = Session()
    _day = 0
    _sample_bound.clear()
    return {}


def load_sample(_=None):
    reset()
    data, staff = _sample(0)
    names = [_o(n) for n in _SAMPLE_SOURCES]
    _session.add_source(names[0], data, kind="paste")
    _session.add_source(names[1], staff, kind="paste")
    _sample_bound.update(names)
    return {"focus": names[0]}


def _check_rows(n):
    if n > MAX_UPLOAD_ROWS:
        raise ShiftFlowError(f"Demo en fazla {MAX_UPLOAD_ROWS:,} satır kabul eder; dosyada {n:,} satır var."
                             .replace(",", "."))


def _text_row_count(path):
    """Metin dosyasının veri satırı sayısı, tabloya çevirmeden. Emin olunamayan yerde az sayar (fazla saymaz):
    böylece sınırın altındaki dosya yanlışlıkla reddedilmez, kararsız kalanı çözümleme sonrası denetim yakalar."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):   # UTF-16: bayt sayımı güvenilir değil
        return 0
    data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    if data.count(b"\n") <= MAX_UPLOAD_ROWS:
        return 0
    data = b"".join(data.split(b'"')[::2])       # tırnak içindeki satır sonu yeni satır değildir
    return sum(1 for line in data.split(b"\n") if line.strip()) - 1   # başlık


def _read_upload(path, sheet):
    """Yüklenen dosyayı okur. Excel'de üstteki rapor başlığı satırları atlanır (M7)."""
    if os.path.splitext(path)[1].lower() in sio.EXCEL_EXT:
        n = sio.excel_row_count(path, sheet) - 1     # başlık
        if n > MAX_UPLOAD_ROWS + 50:                 # üstteki rapor başlığı satırları (M7) da sayılır; sınıra yakını aşağıdaki denetim bilir
            _check_rows(n)
        df = sio.read_source(path, sheet)     # masaüstüyle aynı yol: başlık satırı kendiliğinden bulunur
    else:
        # Sınır çözümlemeden ÖNCE: 25 MB'lık CSV reddedilene kadar sayfayı 10-13 sn donduruyordu (22 Aralık 2026)
        _check_rows(_text_row_count(path))
        df = sio.read_source(path, sheet)
    if len(df) == 0:
        # Yalnız başlık satırı olan dosya sessizce "0 satır ✓" yükleniyordu (M5): kaynak adımı uyarır.
        df.attrs["read_warnings"] = list(df.attrs.get("read_warnings", [])) + [
            "Dosyada başlık satırından başka satır yok: 0 veri satırı okundu."]
    _check_rows(len(df))
    return df


def _read_notes(df):
    return list(df.attrs.get("read_messages", [])) + list(df.attrs.get("read_warnings", []))


def load_file(a):
    path, name = a["path"], a.get("name") or os.path.splitext(os.path.basename(a["path"]))[0]
    df = _read_upload(path, a.get("sheet"))
    name = _session.add_source(name, df, kind="file", path="")
    return {"focus": name, "notes": _read_notes(df)}


def load_workflow(a):
    """'Akışı indir' ile alınan JSON'u geri yükler (M6). Kaynakların verisi dosyada yoktur:
    arayüz eksik kaynakları listeler, kullanıcı her biri için dosya (ya da örnek veri) bağlar."""
    global _day
    from shiftflow.engine.workflow import Workflow
    wf = Workflow.from_json(a["json"])
    wf.validate()
    reset()
    _session.workflow = wf
    _day = 0
    names = list(wf.datasets)
    return {"focus": names[0] if names else None, "unbound": _session.unbound_sources()}


def _sample_main() -> str:
    """Yüklü örneğin ana tablosu (örnek yüklendikten sonra dil değişse de bulunur)."""
    return next((n for n in ("Vardiya verisi", "Shift data") if n in _sample_bound), "Vardiya verisi")


_SAMPLE_SOURCES = ("Vardiya verisi", "Personel listesi")


def bind_file(a):
    """Yüklenen akıştaki bir kaynağa dosya bağlar."""
    df = _read_upload(a["path"], a.get("sheet"))
    _session.bind_source(a["source"], df)
    _sample_bound.discard(a["source"])
    return {"notes": _read_notes(df)}


def bind_sample(_=None):
    """Yüklenen akışın örnek kaynaklarına (Vardiya verisi, Personel listesi) örnek veriyi bağlar."""
    data, staff = _sample(_day)
    done = []
    for name, df in zip([_o(n) for n in _SAMPLE_SOURCES], (data, staff)):
        if name in _session.workflow.sources:
            _session.bind_source(name, df)
            _sample_bound.add(name)
            done.append(name)
    if not done:
        raise ShiftFlowError("Bu akışta örnek veri kaynağı yok; kaynaklar için dosya seçin.")
    return {"bound": done}


def sheets(a):
    return {"sheets": sio.list_sheets(a["path"])}


def build_demo_flow(a=None):
    """Tek tıkla örnek iş akışı: eşleştir, hesapla, doğrula, pivot.

    İngilizce arayüzde formüller İngilizce Excel adlarıyla (ROUND) kurulur; motor iki adı da tanır.
    Önceden İngilizce demoda adımlar "YUVARLA(…)" gösteriyor, yardım ise ROUND diyordu (M49)."""
    dil.set_language((a or {}).get("lang") or "tr")
    rnd = "ROUND" if dil.LANG == "en" else "YUVARLA"
    o = _o
    load_sample()
    s, d = _session, o("Vardiya verisi")
    s.add_step(d, "filter", {"conditions": [{"column": o("Toplanan Adet"), "op": "gt", "value": "0"}], "mode": "and"})
    s.add_step(d, "lookup", {"table": o("Personel listesi"), "keys": [[o("Personel ID"), o("Personel ID")]],
                             "columns": [{"column": o("Ad Soyad"), "as": o("Ad Soyad")}, {"column": o("Ekip"), "as": o("Ekip")}],
                             "if_missing": o("Listede yok"), "on_duplicate": "first"})
    s.add_step(d, "calc", {"name": o("Adet/Saat"), "formula": f"{rnd}([{o('Toplanan Adet')}] / [{o('Süre (dk)')}] * 60; 1)"})
    s.add_step(d, "calc", {"name": o("Hata %"), "formula": f"{rnd}([{o('Hatalı Adet')}] / [{o('Toplanan Adet')}] * 100; 2)"})
    s.add_step(d, "conditional", {"name": o("Durum"), "conditions": [{"column": o("Adet/Saat"), "op": "ge", "value": "90"}],
                                  "mode": "and", "then": f'"{o("Hedefte")}"', "else": f'"{o("Hedef altı")}"'})
    s.add_step(d, "validate", {"checks": [{"check": "not_empty", "column": o("Personel ID"), "on_fail": "stop"},
                                          {"check": "range", "column": o("Hata %"), "min": "0", "max": "10",
                                           "on_fail": "warn"}]})
    p = s.add_derived(o("Bölge özeti"), "pivot", [d], {
        "rows": [o("Bölge")], "columns": [o("Vardiya")],
        "values": [{"column": o("Toplanan Adet"), "func": "sum"}], "totals": True})
    # Kimlik anahtarda: listede olmayan kişiler aynı "Listede yok" adı altında birleşmesin.
    s.add_derived(o("Personel performansı"), "group", [d], {
        "by": [o("Personel ID"), o("Ad Soyad"), o("Ekip")],
        "values": [{"column": o("Toplanan Adet"), "func": "sum", "name": o("Toplam Adet")},
                   {"column": o("Süre (dk)"), "func": "sum", "name": o("Toplam Süre (dk)")},
                   {"column": o("Hatalı Adet"), "func": "sum", "name": o("Hatalı")}]})
    # Ağırlıklı oran: toplam adet ÷ toplam saat. Satır oranlarının düz ortalaması kısa işleri şişiriyordu
    # (Ayşe 121,76 yerine 110,77): çok gözlü tarama M9, kullanıcı kararı 15 Aralık 2026.
    s.add_step(o("Personel performansı"), "calc", {
        "name": o("Adet/Saat"), "formula": f"{rnd}([{o('Toplam Adet')}] / [{o('Toplam Süre (dk)')}] * 60; 2)"})
    s.workflow.outputs = []
    return {"focus": p}


def _day_label(day: int) -> str:
    return (datetime(2026, 11, 2) + timedelta(days=day)).strftime("%d.%m.%Y")


def next_day(a=None):
    """Aynı akışı ertesi (delta=-1: önceki) günün örnek verisiyle tekrar çalıştırır.

    Yalnız örnek veriyle dolu kaynakları değiştirir; kişinin kendi dosyası değişmez (M34). Örnek
    veri vardiya günüdür: 07:00'de başlar, gece vardiyası ertesi gün 07:00'ye kadar sürer (M53)."""
    global _day
    main = _sample_main()
    people = _EN["Personel listesi"] if main == _EN["Vardiya verisi"] else "Personel listesi"
    if main not in _sample_bound:
        raise ShiftFlowError("Bu düğme örnek veriyle çalışır; 'Vardiya verisi' örnek verisi yüklü değil. Kendi "
                             "kaynağınızı yenilemek için kaynağı seçip 'Seçili kaynağı yeni dosyayla değiştir'i kullanın.")
    delta = int((a or {}).get("delta", 1))
    if _day + delta < 0:
        raise ShiftFlowError(f"Örnek veri {_day_label(0)} vardiya gününden başlar; daha önceki gün yok.")
    _day += delta
    data, staff = _sample(_day)
    _session.bind_source(main, data)
    changed = [main]
    if people in _sample_bound:
        _session.bind_source(people, staff)
        changed.append(people)
    return {"day": _day, "date": _day_label(_day), "changed": changed}


def state(a):
    s = _session
    names = list(s.workflow.datasets)
    out = {"datasets": [], "undo": s.can_undo(), "redo": s.can_redo(), "focus": None,
           "unbound": s.unbound_sources(),
           # Örnek verinin vardiya günü baştan yazılır (önceden ilk tıklamaya kadar boştu: M52).
           "sample_day": _day_label(_day) if _sample_main() in _sample_bound else None,
           "sample_sources": [n for n in _SAMPLE_SOURCES if n in s.workflow.sources],
           "period": s.period.label if s.period is not None else None,
           "period_ctx": s.context}
    for n in names:
        ds = s.workflow.datasets[n]
        out["datasets"].append({"name": n, "origin": ds.origin.type, "inputs": list(ds.origin.inputs),
                                "steps": len(ds.steps)})
    focus = (a or {}).get("dataset")
    if focus not in names:
        focus = names[0] if names else None
    out["focus"] = focus
    if not focus:
        return out
    ds = s.workflow.datasets[focus]
    out["total_rows"] = s.has_total_rows(focus)
    out["merged"] = s.merged_columns(focus)
    sts = s.step_statuses(focus)
    steps = []
    for i, st in enumerate(sts):
        d = _status(st, i - 1)
        if i > 0:
            step = ds.steps[i - 1]
            d.update(op=step.op, enabled=step.enabled)
        else:
            d.update(op=ds.origin.type, enabled=True)
        steps.append(d)
    out["steps"] = steps
    upto = (a or {}).get("upto")
    if upto is None or upto >= len(ds.steps):
        upto = len(ds.steps) - 1
    out["upto"] = upto
    try:
        df = s.result(focus, upto)
        conv = [_col_cell(df[c]) for c in df.columns]
        years = _year_columns(focus, df)
        out["preview"] = {
            "columns": [{"name": str(c), "type": type_kind(df[c]), **({"plain": True} if str(c) in years else {}),
                         # Ondalık: veride kaç basamak varsa (YUVARLA(…;3) 0,409 kalır; önceden 0,41: M77)
                         **({"decimals": excel_out.decimals(df[c])} if type_kind(df[c]) == "number" else {})}
                        for c in df.columns],
            "rows": [[f(v) for f, v in zip(conv, row)]
                     for row in df.head(PREVIEW_ROWS).itertuples(index=False, name=None)],
            "total": len(df),
        }
    except ShiftFlowError as exc:
        out["preview"] = None
        out["preview_error"] = _err(exc)["error"]
    return out


def columns(a):
    """Bir veri kümesinin belirli bir adımdaki sütunları (formlar için)."""
    ds = a["dataset"]
    upto = a.get("upto")
    df = _session.result(ds, upto)
    return {"columns": [{"name": str(c), "type": type_kind(df[c])} for c in df.columns]}


_COMPARE_OPS = {"eq", "ne", "gt", "ge", "lt", "le"}


def _en_numbers(params):
    """İngilizce arayüzde yazılan karşılaştırma değerlerinde virgülü binlik sayar.

    Motor ve kayıtlı akış dilden bağımsızdır (Türkçe: virgül ondalık). İngilizce
    kullanıcının yazdığı "1,000" motora gitmeden "1000" yapılır; yoksa 1,0 okunur
    ve filtre uyarısız bütün satırları geçirirdi. Yalnız koşul değeri (sayı
    karşılaştırması) ve aralık sınırları (min/max) değişir; formül ve metin değil.
    """
    fix = en_number  # masaüstüyle ortak kural (shiftflow/engine/values.py)

    def walk(x):
        if isinstance(x, list):
            return [walk(v) for v in x]
        if not isinstance(x, dict):
            return x
        out = {k: walk(v) for k, v in x.items()}
        if out.get("op") in _COMPARE_OPS and "value" in out:
            out["value"] = fix(out["value"])
        for k in ("min", "max"):
            if k in out:
                out[k] = fix(out[k])
        return out
    return walk(params)


def _params(a):
    return _en_numbers(a["params"]) if a.get("lang") == "en" else a["params"]


def add_step(a):
    pos = a.get("position")
    _session.add_step(a["dataset"], a["op"], _params(a), position=pos)
    return {}


def edit_step(a):
    _session.edit_step(a["dataset"], a["index"], _params(a))
    return {}


def excel_template(a):
    """Excel formülünü (=B2*C2) çıktıya yazılacak şablona çevirir: masaüstündeki 'Excel'de hesaplanacak sütun'.

    Harfler, adımın girdisindeki tablonun Excel'deki düzenine göre okunur (A = 1. sütun); başlık 1. satır,
    veri 2. satırdan başlar. Çıktı yazılırken başvurular sütunun yeni yerine taşınır."""
    from shiftflow.engine import excel_formula as xf
    df = _session.result(a["dataset"], a.get("upto"))
    current = xf.letter_map(df.columns)
    tpl, warns = xf.to_template(a.get("formula") or "", current, 2)
    return {"template": tpl, "warnings": warns}


def set_period(a):
    """Dönem filtresinin kullandığı dönem (masaüstünde araç çubuğundaki tarih/vardiya seçimi)."""
    from datetime import date as _date
    from shiftflow.engine import periods
    d = _date.fromisoformat(a["date"])
    _session.set_period(periods.make_period(d, a.get("shift") or None, _session.shifts))
    return {"period": _session.period.label}


NAME_MAX = 60  # veri kümesi adı (app.js NAME_MAX); 200 karakterlik ad sayfayı yana kaydırıyordu (M62)


def add_derived(a):
    name = str(a.get("name") or "").strip()
    if len(name) > NAME_MAX:
        raise ShiftFlowError(f"Veri kümesinin adı en fazla {NAME_MAX} karakter olabilir.")
    # Aynı ad (harf ve baştaki/sondaki boşluk farkıyla da) sessizce "Bölge özeti 2" ya da ayrı bir
    # "bölge özeti " oluyordu (M67): kullanıcı adı kendisi seçer.
    fold = " ".join(operations.tr_lower(name).split())
    for n in _session.workflow.datasets:
        if " ".join(operations.tr_lower(n).split()) == fold:
            raise ShiftFlowError(f"'{n}' adlı bir veri kümesi zaten var. Başka bir ad yazın.")
    a = dict(a, name=name)
    name = _session.add_derived(a["name"], a["op"], a["inputs"], _params(a))
    return {"focus": name}


def delete_step(a):
    _session.delete_step(a["dataset"], a["index"])
    return {}


def move_step(a):
    _session.move_step(a["dataset"], a["index"], a["delta"])
    return {}


def toggle_step(a):
    ds = _session.workflow.dataset(a["dataset"])
    _session.set_step_enabled(a["dataset"], a["index"], not ds.steps[a["index"]].enabled)
    return {}


def delete_dataset(a):
    _session.delete_dataset(a["dataset"])
    return {}


def fix_variants(a):
    return _session.fix_variants(a["dataset"], a["index"], a["columns"]) or {}


def fill_merged(a):
    _session.fill_merged(a["dataset"])
    return {}


def drop_totals(a):
    """'Toplam satırını çıkar' tek tıkla: adım akışın başına eklenir, ertesi dosyada da çalışır."""
    _session.drop_totals(a["dataset"])
    return {}


# ================================================================ hazır özet önerisi (SHI-05)
# Kendi dosyasını yükleyen kişi ilk raporuna en az beş işlemle varıyordu. Sütunlara bakılıp tek özet önerilir; hiçbir şey
# kendiliğinden eklenmez, kullanıcı düğmeye basar. Emin olunamayan dosyada (tek kategori ya da sayı yoksa) öneri çıkmaz.
_BY_WORDS = ("depo", "bölge", "şube", "mağaza", "lokasyon", "blok", "şehir", "il ", "ülke", "müşteri", "tedarikçi", "kategori", "grup",
             "departman", "bölüm", "ekip", "kanal", "vardiya", "ürün", "personel", "warehouse", "region", "branch", "store", "location",
             "zone", "city", "country", "customer", "supplier", "vendor", "category", "department", "team", "channel", "shift",
             "product", "segment", "group", "staff", "employee")
_VALUE_WORDS = ("tutar", "ciro", "satış", "gelir", "maliyet", "gider", "adet", "miktar", "palet", "koli", "süre", "amount", "revenue", "sales",
                "cost", "total", "qty", "quantity", "units", "pieces", "hours", "minutes")
_NOT_SUM = ("fiyat", "price", "yaş", "age", "puan", "score", "yıl", "year", "ay", "month", "hafta", "week", "sıra", "telefon", "phone",
            "enlem", "boylam", "latitude", "longitude", "kur")


def _rank(name, words):
    low = f"{operations.tr_lower(str(name))} "
    return next((i for i, w in enumerate(words) if w in low), len(words))


def _is_id(name):
    low = str(name).strip().lower()
    return any(low == x.strip() or low.endswith(x) for x in (*excel_out._ID_SUFFIX, " number", " code"))


def _suggestion(name):
    """Öneri: {"by", "value" (yoksa satır sayılır), "dup", "ids", "totals", "merged"} ya da None."""
    s = _session
    ds = s.workflow.datasets.get(name)
    if (ds is None or ds.origin.type != "source" or ds.steps or name in _sample_bound
            or any(name in d.origin.inputs for d in s.workflow.datasets.values())):
        return None
    df = s.data.get(ds.origin.source)
    if df is None or len(df) < 4:
        return None
    totals, merged = s.has_total_rows(name), list(s.merged_columns(name))
    texts, numbers, ids = [], [], []
    for i, c in enumerate(df.columns):
        kind, col = type_kind(df[c]), df[c].dropna()
        words = re.findall(r"[^\W\d_]+", operations.tr_lower(str(c)))
        if kind == "number":
            if (len(col) >= len(df) / 2 and excel_out._summable(c) and not any(w in words for w in _NOT_SUM)
                    and not (len(col) > 10 and col.is_unique and bool((col.diff().dropna() == 1).all()))):   # sıra numarası
                numbers.append((_rank(c, _VALUE_WORDS), i, c))
            elif _is_id(c):
                ids.append(c)
        elif kind == "text":
            n = col.astype(str).str.strip().nunique()
            if _is_id(c) or n == len(df):
                ids.append(c)
            elif 2 <= n <= min(50, len(df) / 2) and (c in merged or len(col) >= len(df) * 0.8):
                texts.append((_rank(c, _BY_WORDS), i, c))
    if not texts:
        return None
    by = min(texts)[2]
    return {"by": str(by), "value": str(min(numbers)[2]) if numbers else None, "dup": int(df.duplicated().sum()),
            "ids": bool(ids), "totals": totals, "merged": bool(merged)}


def suggest(a):
    return {"suggestion": _suggestion(a["dataset"])}


def apply_suggestion(a):
    """Öneriyi tek değişiklik olarak kurar (tek 'geri al' hepsini alır): temizlik adımları ve ayrı bir özet veri kümesi."""
    from shiftflow.engine.workflow import Dataset, Origin, Step
    s, name, en = _session, a["dataset"], a.get("lang") == "en"
    p = _suggestion(name)
    if p is None:
        raise ShiftFlowError("Bu veri kümesi için hazır özet önerilemiyor.")
    merged = list(s.merged_columns(name))
    if p["value"]:
        value = {"column": p["value"], "func": "sum", "name": f"Total {p['value']}" if en else f"Toplam {p['value']}"}
    else:
        value = {"column": p["by"], "func": "count", "name": "Rows" if en else "Satır sayısı"}
    title = s.workflow.unique_name((f"By {p['by']}" if en else f"{p['by']} özeti")[:NAME_MAX])

    def mut(wf):
        steps = wf.dataset(name).steps
        if p["totals"]:
            steps.append(Step("drop_totals", {}))
        if merged:
            steps.append(Step("fill_down", {"columns": merged, "direction": "down"}))
        # Birebir aynı satır, kayıt numarası yoksa gerçek iki işlem olabilir: o zaman atılmaz, yalnız söylenir.
        if p["dup"] and p["ids"]:
            steps.append(Step("dedupe", {"columns": [], "keep": "first"}))
        wf.datasets[title] = Dataset(name=title, origin=Origin(type="group", inputs=[name], params={
            "by": [p["by"]], "values": [value], "sort_by_value": True}))
    s._commit(mut, focus=name)
    st = s.step_statuses(title)
    # Yazım farkı uyarısı varsa özet eksik gruplanmış olabilir: arayüz Excel'i kendiliğinden indirmez.
    ask = any(_status(x, i - 1).get("variants") for d in (name, title) for i, x in enumerate(s.step_statuses(d))) if st else False
    return {"focus": title, "ask": bool(ask)}


def ignore_variants(a):
    _session.ignore_variants(a["dataset"], a["index"])
    return {}


def undo(_=None):
    _session.undo()
    return {}


def redo(_=None):
    _session.redo()
    return {}


def step_params(a):
    ds = _session.workflow.dataset(a["dataset"])
    st = ds.steps[a["index"]]
    return {"op": st.op, "params": st.params}


# İngilizce Excel etiketleri motorda (shiftflow/engine/excel_en.py): masaüstü de aynısını kullanır.
LABELS_EN = excel_en.LABELS_EN
_notes_en = excel_en.notes_en
_info_en = excel_en.info_en


def _report_date() -> str:
    """Dosya adındaki tarih: verinin (ilk kaynağın ilk tarih sütununun) başladığı gün; örnek veride vardiya günü.
    Her dışa aktarma 'ShiftFlow_rapor.xlsx' adını alıyor, günlük dosyalar birbirini eziyordu (M16)."""
    if _sample_main() in _sample_bound:
        return (datetime(2026, 11, 2) + timedelta(days=_day)).strftime("%Y-%m-%d")
    for name in _session.workflow.sources:
        per = data_period(_session.data.get(name))
        if per:
            return per[0].strftime("%Y-%m-%d")
    return ""


def export(a):
    """Seçili veri kümelerini biçimli bir Excel dosyasına yazar (doğrulamalar katı modda).

    İngilizce arayüzde (lang=en) sistem etiketleri (Toplam, Genel Toplam, Uyarılar) ve dosya adı
    İngilizce yazılır (M31); veri ve sütun adları kullanıcınındır, değişmez."""
    a = a or {}
    en = a.get("lang") == "en"
    names = a.get("datasets") or list(_session.workflow.datasets)
    os.makedirs(WORK_DIR, exist_ok=True)
    day = _report_date()
    fname = f"ShiftFlow_{'report' if en else 'rapor'}{'_' + day if day else ''}.xlsx"
    path = os.path.join(WORK_DIR, fname)
    _session.strict_validation = True
    try:
        sheets_ = []
        for n in names:
            df = _session.result(n)
            rules = [r for r in _session.validation_rules(n, df) if not r["value"].startswith("{")]
            opts = {"totals": _session.workflow.datasets[n].origin.type == "source",
                    "year_columns": _year_columns(n, df), "rules": rules, "sums": _session.column_sums(n)}
            formulas = _session.excel_formulas(n, df)  # 'Excel'de hesaplanacak sütun' (masaüstüyle aynı)
            if formulas:
                opts["formulas"] = formulas
            sheets_.append((n, df, opts))
        warnings: list[str] = []
        # Masaüstüyle aynı kural (session._export): ayar kapalıysa iki sayfa da yazılmaz.
        extra = _session.workflow.run_settings.get("notes_sheet", True)
        notes = _session.export_notes(names, all_warnings=True) if extra else []
        info = _session.export_info(names) if extra else []
        if extra and _sample_main() in _sample_bound:
            info.insert(1, ("Rapor", "Vardiya günü", f"{_day_label(_day)} 07:00 → ertesi gün 07:00 (örnek veri)"))
            if en:
                info[1] = ("Rapor", "Vardiya günü", f"{_day_label(_day)} 07:00 → next day 07:00 (sample data)")
        excel_out.write_excel(path, sheets_, warnings=warnings, notes=_notes_en(notes, dil.T) if en else notes,
                              labels=LABELS_EN if en else None, info=_info_en(info, dil.T) if en else info,
                              period=_session.data_period_text())
    finally:
        _session.strict_validation = False
    return {"path": path, "file": fname, "warnings": warnings}


_DEFAULT_FLOW_NAME = "Yeni iş akışı"


def workflow_json(a=None):
    """Akışı JSON olarak verir. İngilizcede varsayılan ad ve dosya adı İngilizce (M31)."""
    text = _session.workflow.to_json()
    if (a or {}).get("lang") == "en":
        if _session.workflow.name == _DEFAULT_FLOW_NAME:
            d = json.loads(text)
            d["name"] = "New workflow"
            text = json.dumps(d, ensure_ascii=False, indent=2)
        return {"json": text, "file": "ShiftFlow_flow.json"}
    return {"json": text, "file": "ShiftFlow_akis.json"}


COMMANDS = {f.__name__: f for f in (
    meta, reset, load_sample, load_file, load_workflow, bind_file, bind_sample, sheets, build_demo_flow, next_day,
    state, columns, add_step,
    edit_step, excel_template, set_period, add_derived, delete_step, move_step, toggle_step, delete_dataset, fix_variants,
    ignore_variants, drop_totals, fill_merged, suggest, apply_suggestion, undo, redo, step_params, export, workflow_json)}


def dispatch(name: str, args_json: str = "null") -> str:
    """Arayüzün tek giriş noktası. Her zaman JSON metin döner."""
    try:
        fn = COMMANDS.get(name)
        if fn is None:
            raise ShiftFlowError(f"Bilinmeyen komut: {name}")
        args = json.loads(args_json) if args_json else None
        res = fn(args)
        return json.dumps({"ok": True, **(res or {})}, ensure_ascii=False)
    except Exception as exc:  # noqa: BLE001 - arayüze her hata açıklamayla dönmeli
        return json.dumps(_err(exc), ensure_ascii=False)
