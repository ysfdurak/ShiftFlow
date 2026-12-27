"""Hazır özet önerisi (SHI-05): kendi dosyasını getiren kişi ilk raporuna iki işlemde varır. İki arayüz de burayı kullanır.

Sütunlara bakılıp tek özet önerilir; hiçbir şey kendiliğinden eklenmez, kullanıcı düğmeye basar. Emin olunamayan dosyada
(kategori yoksa ya da satır çok azsa) öneri çıkmaz.
"""

from __future__ import annotations

import re

from . import excel_out, operations
from .errors import ShiftFlowError
from .values import type_kind
from .workflow import Dataset, Origin, Step

NAME_MAX = 60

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


def find(session, name: str) -> dict | None:
    """Öneri: {"by", "value" (yoksa satır sayılır), "dup", "ids", "totals", "merged"} ya da None."""
    ds = session.workflow.datasets.get(name)
    if (ds is None or ds.origin.type != "source" or ds.steps
            or any(name in d.origin.inputs for d in session.workflow.datasets.values())):
        return None
    df = session.read_frame(ds.origin.source) if ds.origin.source in session.data else None
    if df is None or len(df) < 4:
        return None
    totals, merged = session.has_total_rows(name), list(session.merged_columns(name))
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


def apply(session, name: str, lang: str = "tr") -> tuple[str, bool]:
    """Öneriyi tek değişiklik olarak kurar (tek 'geri al' hepsini alır): temizlik adımları ve ayrı bir özet veri kümesi.

    Döner: (özetin adı, sorulsun mu). Yazım farkı uyarısı varsa özet eksik gruplanmış olabilir: arayüz Excel'i
    kendiliğinden yazmaz."""
    en = lang == "en"
    p = find(session, name)
    if p is None:
        raise ShiftFlowError("Bu veri kümesi için hazır özet önerilemiyor.")
    merged = list(session.merged_columns(name))
    if p["value"]:
        value = {"column": p["value"], "func": "sum", "name": f"Total {p['value']}" if en else f"Toplam {p['value']}"}
    else:
        value = {"column": p["by"], "func": "count", "name": "Rows" if en else "Satır sayısı"}
    title = session.workflow.unique_name((f"By {p['by']}" if en else f"{p['by']} özeti")[:NAME_MAX])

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
    session._commit(mut, focus=name)
    ask = any(any((st.variants or {}).values()) for d in (name, title) for st in session.step_statuses(d))
    return title, ask
