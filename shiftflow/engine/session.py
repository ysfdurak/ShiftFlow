"""Çalışma oturumu: iş akışı + yüklenmiş veriler + hesaplama + geri alma.

Arayüz yalnızca bu sınıfı kullanır; pandas veya işlem ayrıntılarını
bilmez. Böylece aynı motor ileride komut satırından, zamanlanmış
görevlerden veya RPA'dan da çalıştırılabilir.

Önemli kurallar:
- Kaynak veriler (`self.data`) hiçbir zaman yerinde değiştirilmez.
- Her değişiklik önce denenir; yeni bir hataya yol açarsa geri alınır.
- Sonuçlar imza (işlem + parametre + girdi imzaları) ile önbelleğe alınır.
  Geri al / yinele bu yüzden yeniden hesaplama gerektirmez.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from datetime import datetime

import pandas as pd

from . import variants
from . import io as sio
from . import expression, operations, periods, reports
from .errors import Cancelled, JoinConfirmationRequired, MissingColumnError, ShiftFlowError, WorkflowError
from .values import READING, exp_codes, first_reading, minus_cells, minus_text, to_number, type_kind, use_reading, watch_letters
from .workflow import Dataset, Origin, SourceSpec, Step, Workflow

CACHE_SIZE = 48
UNDO_LIMIT = 100


@dataclass
class StepStatus:
    label: str
    rows_before: int | None = None
    rows_after: int | None = None
    cols_after: int | None = None
    messages: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: ShiftFlowError | None = None
    variants: dict = field(default_factory=dict)  # {sütun: {en_sık: [yazılışlar]}}
    # "Bu adım için sorma" ile gizlenen yazım uyarıları: adım temiz (✓) sayılmasın, çıktıya da gitsin.
    ignored: list[str] = field(default_factory=list)
    # Eski okumalı akış: yeni harf kuralında başka çıkacak satır sayısı ve iki örnek yazım ("kit-3", "KIT-3"); fark yoksa None
    letters: tuple[int, str, str] | None = None


def total_row_warning(rows, inner: int = 0) -> str:
    if inner:
        return (f"Dosyada, başka satırların toplamı olan {len(rows)} satır var (ilki satır {rows[0] + 1}); veri gibi sayılırsa "
                "toplamlar iki katına çıkar. 'Toplam satırını çıkar' adımını ekleyin.")
    no = ", ".join(str(i + 1) for i in rows)
    return (f"Dosyanın dibinde toplam satırı var (satır {no}); veri gibi sayılırsa toplamlar iki katına çıkar. "
            "'Toplam satırını çıkar' adımını ekleyin.")


def merged_warning(cols: dict[str, int]) -> str:
    n = sio.count(sum(cols.values()))
    return (f"Dosyada birleştirilmiş hücre var ({', '.join(f"'{c}'" for c in cols)}): {n} hücre boş okundu; "
            "bu sütuna göre gruplanırsa toplamlar eksik çıkar. 'Aşağı doldur' adımını ekleyin.")


def formula_sums(formula: str, known: dict[str, bool] | None = None) -> bool | None:
    """Formülün sonucu toplanabilir mi? Bir sütuna bölünen değer orandır (Adet/Saat); sabite bölmek
    ([Süre (dk)] / 60) birim çevirmektir, toplanır. Toplanmayan bir sütuna dayanan sonuç da toplanmaz.
    Yalnız toplama, çıkarma ve sabitle çarpma kesin True döner; başka formülde None (ada göre karar)."""
    text = re.sub(r'"(?:[^"]|"")*"', "", formula)
    refs = re.findall(r"\[([^\]]+)\]", text)
    bare = re.sub(r"\[[^\]]+\]", "#", text)
    if any((known or {}).get(r) is False for r in refs) or re.search(r"\b(ORTALAMA|AVERAGE)\w*\s*\(", bare, re.I):
        return False
    for m in re.finditer(r"/\s*", bare):
        if not re.match(r"\(*\s*\d+([.,]\d+)?\s*\)*\s*(?![#\w(])", bare[m.end():]):
            return False
    if not refs:
        return None
    return True if re.fullmatch(r"[\s#\d.,;()+\-*/]*", re.sub(r"\b(YUVARLA|ROUND|TOPLA|SUM)\b", "", bare, flags=re.I)) \
        and not re.search(r"#\s*\)*\s*\*\s*\(*\s*#", bare) else None


def _value_sums(params: dict, known: dict[str, bool]) -> dict[str, bool]:
    """Grupla sonucundaki sütunlar: toplam ve satır sayısı toplanır; ortalama, en küçük, en büyük toplanmaz."""
    out = {}
    for v in params.get("values", []):
        func = v.get("func")
        out[operations._value_name(v)] = func == "count" or (func == "sum" and known.get(v.get("column"), True))
    return out


IGNORED_PREFIX = "Uyarı yok sayıldı ('Bu adım için sorma'): "


def _variant_status(df, op: str, params: dict):
    """(bulunan yazılışlar, uyarı satırları, yok sayılan uyarı satırları)."""
    found = variants.check(df, op, params)
    ignored = []
    if params.get("ignore_variants"):
        hidden = variants.check(df, op, {k: v for k, v in params.items() if k != "ignore_variants"})
        ignored = [IGNORED_PREFIX + x for x in variants.describe(hidden)]
    return found, variants.describe(found), ignored


def _run_op(op, inputs, params, label):
    """Adımı akışın okuma sürümüyle çalıştırır → (sonuç, StepStatus.letters). İkinci hesap yalnız harf kuralı gerçekten ayrıldıysa yapılır."""
    with watch_letters() as seen:
        res = op.run(inputs, params, label)
    if not seen:
        return res, None
    try:
        with watch_letters(new=True):
            other = op.run(inputs, params, label).df
    except ShiftFlowError:
        return res, (len(res.df), *seen[0])
    n = _changed_rows(res.df, other)
    return res, (n, *seen[0]) if n else None


def _changed_rows(a, b) -> int:
    if a.shape != b.shape:
        return abs(len(a) - len(b)) or len(a)
    diff = pd.Series(False, index=range(len(a)))
    for i in range(a.shape[1]):
        x, y = a.iloc[:, i].astype(object).reset_index(drop=True), b.iloc[:, i].astype(object).reset_index(drop=True)
        diff |= ~((x == y).fillna(False).astype(bool) | (x.isna() & y.isna()))
    return int(diff.sum())


def _expected(df: pd.DataFrame, reading: int) -> list[dict]:
    """Akışın beklediği sütunlar. "zero": baştaki sıfırı korunan sütun (Workflow.schema_version bakar)."""
    if reading < 2:
        df = first_reading(df)
        return [{"name": str(c), "type": type_kind(df[c])} for c in df.columns]
    old = first_reading(df)
    return [{"name": str(c), "type": type_kind(df[c]), **({"zero": True} if old is not df and old.iloc[:, i].dtype != df.iloc[:, i].dtype else {})}
            for i, c in enumerate(df.columns)]


def _changed_cells(a, b) -> int | None:
    """İki sonuç arasında farklı hücre sayısı; satır ya da sütun sayısı tutmuyorsa None."""
    if a is None or b is None or a.shape != b.shape or list(a.columns) != list(b.columns):
        return None
    n = 0
    for i in range(a.shape[1]):
        x, y = a.iloc[:, i].astype(object).to_numpy(), b.iloc[:, i].astype(object).to_numpy()
        blank = pd.isna(x) & pd.isna(y)
        n += int((~blank & pd.Series([p is q or (not pd.isna(p) and not pd.isna(q) and p == q) for p, q in zip(x, y)], dtype=bool).eq(False).to_numpy()).sum())
    return n


def _same_result(a, b) -> bool:
    if a is None or b is None or a.shape != b.shape or list(a.columns) != list(b.columns):
        return a is b
    return a is b or a.equals(b) or _changed_cells(a, b) == 0


# Sütunu olduğu gibi bırakan adımlar: "name" ya da "as" ile üzerine yazmıyorlarsa sütun sonuçta aynı durur
_KEEPS = {"filter", "sort", "dedupe", "select", "remove", "calc", "conditional", "lookup"}


# Eski okumalı akışın şeridi ve geçiş önizlemesi: masaüstü ile tarayıcı aynı cümleleri gösterir
READING_NOTE = "Bu akış baştaki sıfırları atarak okuyor."
READING_NOTE_EXP = "Bu akış 10E5 gibi kodları sayıya çevirerek okuyor."
READING_NOTE_MINUS = "Bu akış sonda ya da uzun çizgiyle yazılmış eksileri okumuyor."
READING_SWITCH = "Yeni okumaya geçir"


def reading_lines(preview: dict) -> list[str]:
    """Session.preview_reading() sonucunun satırları."""
    out = [f"{c['source']} › {c['column']}: {', '.join(c['old'])} → {', '.join(c['new'])}" for c in preview["columns"]]
    for d in preview["datasets"]:
        if d["error"]:
            out.append(f"'{d['name']}': geçişten sonra hata verir ({d['error']})")
        elif d["before"] is None:
            out.append(f"'{d['name']}': şimdi hata veriyor, geçişten sonra çalışır")
        elif d["before"] != d["after"]:
            out.append(f"'{d['name']}': {sio.count(d['before'])} satır yerine {sio.count(d['after'])} satır")
        elif d["changed"] is None:
            out.append(f"'{d['name']}': sütunları değişir")
        elif d["changed"]:
            out.append(f"'{d['name']}': {sio.count(d['changed'])} hücre değişir")
        else:
            out.append(f"'{d['name']}': sonuç aynı kalır")
    return out


class StepFailure(ShiftFlowError):
    """Belirli bir veri kümesinin belirli adımında oluşan hata."""

    def __init__(self, dataset: str, index: int, label: str, cause: ShiftFlowError):
        where = "başlangıç" if index < 0 else f"{index + 1}. adım"
        super().__init__(f"{dataset} › {where} ({label}): {cause.message}", detail=cause.detail)
        self.dataset, self.index, self.label, self.cause = dataset, index, label, cause


class UpstreamFailure(ShiftFlowError):
    pass


def data_period(df) -> tuple | None:
    """İlk tarih sütununun en küçük ve en büyük değeri: (min, max, '02.11.2026 07:06 – 03.11.2026 06:50')."""
    if df is None:
        return None
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_datetime64_any_dtype(s) and s.notna().any():
            lo, hi = s.min(), s.max()
            clock = bool((s.dropna().dt.floor("D") != s.dropna()).any())
            return lo, hi, f"{sio.screen_date(lo, time=clock)} – {sio.screen_date(hi, time=clock)}"
    return None


def _edit_error(exc: ShiftFlowError, target: str, focus: str | None) -> ShiftFlowError:
    """Düzenleme sırasında eksik sütun hatasını bağlamına göre anlatır (çok gözlü tarama M65).

    MissingColumnError "Rapor biçimi değişmiş olabilir…" der: yeni dosyayla çalışırken doğru, ama
    adım silme/taşıma ya da formül yazımı sırasında yeni dosya yoktur. Adım açıklaması da iki kez
    yazılıyordu (StepFailure öneki + hata içindeki etiket)."""
    cause = exc.cause if isinstance(exc, StepFailure) else exc
    if not isinstance(cause, MissingColumnError):
        if target != focus and focus:
            return ShiftFlowError(f"Bu değişiklik '{target}' veri kümesini bozuyor: {exc.message}", detail=exc.detail)
        return exc
    cols = ", ".join(f"'{c}'" for c in cause.columns)
    many = len(cause.columns) > 1
    hints = [f"'{x}'" for x in cause.suggestions.values() if x]
    ref, detail = "", cause.detail
    if isinstance(exc, StepFailure):
        ref = "özet" if exc.index < 0 else f"{exc.index + 1}. adım"
        detail = f"{target if exc.index < 0 else ref}: {exc.label}\n{cause.detail}"
    if target != focus and focus:
        msg = (f"Bu değişiklik '{target}' veri kümesini bozuyor: {ref or 'özet'} {cols} "
               f"{'sütunlarını' if many else 'sütununu'} kullanıyor; değişiklikten sonra "
               f"{'bu sütunlar' if many else 'bu sütun'} yok. Önce '{target}' veri kümesini değiştirin ya da silin.")
    elif hints:
        msg = f"Sütun bulunamadı{f' ({ref})' if ref else ''}: {cols}. Bunu mu demek istediniz: {', '.join(hints)}?"
    else:
        msg = (f"Sütun bulunamadı{f' ({ref})' if ref else ''}: {cols}. Bu noktada böyle bir sütun yok: sütunu "
               "üreten adım bundan sonra geliyor, silinmiş ya da kapalı olabilir.")
    err = ShiftFlowError(msg, detail=detail)
    err.cause = None
    return err


def _h(*parts) -> str:
    m = hashlib.sha1()
    for p in parts:
        m.update(json.dumps(p, sort_keys=True, ensure_ascii=False, default=str).encode())
        m.update(b"|")
    return m.hexdigest()


class Session:
    def __init__(self):
        self.workflow = Workflow()
        self.data: dict[str, pd.DataFrame] = {}
        self._switch_memo: tuple = (None, False)  # _switch_changes: (imza, yanıt)
        self._first: dict[str, pd.DataFrame] = {}  # eski okumalı akışta kaynağın sıfırsız hâli (read_frame)
        self._minus: dict[str, tuple] = {}  # skipped_minus sonucu, kaynağın verisiyle birlikte
        self._tokens: dict[str, int] = {}
        self._token_seq = 0
        self._cache: OrderedDict[str, tuple[pd.DataFrame, StepStatus]] = OrderedDict()
        self._undo: list[str] = []
        self._redo: list[str] = []
        self.dirty = False
        self.library = None  # ReportLibrary (isteğe bağlı): rapor tanımları ve geçmiş
        # Çalıştırma bağlamı: seçili dönem (tarih, vardiya, başlangıç/bitiş). Dönem
        # filtresi ve arşiv kaynakları bunu kullanır.
        self.context: dict | None = None
        self._ref_versions: dict[str, str] = {}
        self.archive = None  # Archive (isteğe bağlı): rapor arşivi
        self._arc_keys: dict[str, tuple] = {}
        self.archive_desc: dict[str, str] = {}
        # Uzun işlemler için (arayüz arka planda çalıştırırken ayarlar)
        # True iken "Raporu durdur" doğrulamaları hata verir (Rapor oluştur / Excel'e aktar sırasında)
        self.strict_validation = False
        self.cancel_event = None  # threading.Event: ayarlanınca bir sonraki adımda Cancelled
        self.progress = None  # callable(metin): hangi adımın hesaplandığını bildirir

    def _tick(self, text: str):
        ev = self.cancel_event
        if ev is not None and ev.is_set():
            raise Cancelled()
        if self.progress is not None:
            try:
                self.progress(text)
            except Exception:  # pragma: no cover - ilerleme bildirimi hesaplamayı bozmasın
                pass

    # ================================================================ kaynaklar
    def add_source(self, name: str, df: pd.DataFrame, kind="file", path="", sheet=None, header=True,
                   report_id: str | None = None, reference_id: str | None = None,
                   archive: dict | None = None) -> str:
        name = self.workflow.unique_name(name)
        spec = SourceSpec(
            name=name, kind=kind, path=path, sheet=sheet, header=header, report_id=report_id,
            reference_id=reference_id, archive=archive,
            expected_columns=_expected(df, self.workflow.reading),
        )

        def mut(wf: Workflow):
            wf.sources[name] = spec
            wf.datasets[name] = Dataset(name=name, origin=Origin(type="source", source=name))
        self._set_data(name, df)
        self._commit(mut, focus=name)
        return name

    def _aliased(self, name, df):
        spec = self.workflow.sources.get(name)
        return sio.alias_headers(df, [c.get("name") for c in spec.expected_columns]) if spec is not None and df is not None else df

    def _set_data(self, name, df):
        self.data[name] = self._aliased(name, df)
        self._first.pop(name, None)
        self._minus.pop(name, None)
        self._token_seq += 1
        self._tokens[name] = self._token_seq

    def check_source(self, name: str, df: pd.DataFrame, column_map: dict | None = None) -> dict:
        """Yeni gelen verinin iş akışının beklediği sütunlarla uyumunu kontrol eder."""
        spec = self.workflow.sources[name]
        cmap = dict(spec.column_map)
        if spec.report_id and self.library:
            d = self.library.get(spec.report_id)
            if d:
                cmap = {**d.column_map, **cmap}
        cmap.update(column_map or {})
        df = self._aliased(name, df)
        return reports.compare_columns(spec.expected_columns, df if self.workflow.reading >= 2 else first_reading(df), cmap)

    def bind_source(self, name: str, df: pd.DataFrame, path: str | None = None, sheet=None,
                    header: bool | None = None, column_map: dict | None = None):
        """Kaynağa yeni veri bağlar (yeni tarihli rapor). Geri alınamaz değil:
        iş akışı tanımı değişmez, yalnızca veri değişir."""
        if name not in self.workflow.sources:
            raise WorkflowError(f"'{name}' adlı kaynak yok.")
        spec = self.workflow.sources[name]
        before = (dict(spec.column_map), spec.path, spec.sheet, spec.header, spec.kind)
        if column_map:
            spec.column_map = {**spec.column_map, **column_map}
        if path is not None:
            spec.path = path
            spec.kind = "report" if spec.report_id else ("file" if path else "paste")
        if sheet is not None:
            spec.sheet = sheet
        if header is not None:
            spec.header = header
        self._set_data(name, df)
        # Yalnız veri yenilendiyse iş akışı değişmiş sayılmaz.
        if (spec.column_map, spec.path, spec.sheet, spec.header, spec.kind) != before:
            self.dirty = True

    def refresh_references(self):
        """Referans tablo kaynaklarını kütüphanedeki güncel içerikle yükler."""
        if not self.library:
            return
        for name, spec in self.workflow.sources.items():
            if not spec.reference_id:
                continue
            meta = self.library.reference_meta(spec.reference_id)
            if meta is None:
                continue
            if self._ref_versions.get(name) != meta["updated"] or name not in self.data:
                self._set_data(name, self.library.reference_df(spec.reference_id))
                self._ref_versions[name] = meta["updated"]

    # ---------------------------------------------------------------- dönem ve arşiv
    @property
    def shifts(self) -> list[dict]:
        if self.library:
            return self.library.get_setting("shifts", periods.DEFAULT_SHIFTS)
        return periods.DEFAULT_SHIFTS

    @property
    def grace_minutes(self) -> int:
        if self.library:
            return int(self.library.get_setting("shift_grace_minutes", periods.DEFAULT_GRACE_MINUTES))
        return periods.DEFAULT_GRACE_MINUTES

    def auto_period(self, now: datetime | None = None):
        mode = self.workflow.run_settings.get("period_mode", "shift")
        return periods.auto_period(now or datetime.now(), self.shifts, self.grace_minutes,
                                   "day" if mode == "day" else "shift")

    def set_period(self, period):
        """Çalıştırma dönemini ayarlar. Dönem filtresi ve arşiv kaynakları buna göre hesaplanır."""
        self.context = period.context() if period is not None else None

    @property
    def period(self):
        return periods.from_context(self.context)

    def _ensure_archive(self, name: str):
        spec = self.workflow.sources.get(name)
        if spec is None or not spec.archive or self.archive is None:
            return
        key = (json.dumps(spec.archive, sort_keys=True), (self.context or {}).get("key"), self.archive.version)
        if self._arc_keys.get(name) == key and name in self.data:
            return
        df, desc = self.archive.resolve(spec.archive, self.period, self.shifts)
        self._set_data(name, df)
        self._arc_keys[name] = key
        self.archive_desc[name] = desc

    def source_frame(self, name: str) -> pd.DataFrame:
        spec = self.workflow.sources.get(name)
        if spec is not None and spec.archive and self.archive is not None:
            self._ensure_archive(name)
        if name not in self.data and spec is not None and spec.reference_id and self.library:
            self.refresh_references()
        if name not in self.data:
            raise UpstreamFailure(f"'{name}' kaynağının verisi yüklenmedi. 'Kaynakları bağla' ile dosya seçin.")
        spec = self.workflow.sources[name]
        df = self.read_frame(name)
        cmap = {k: v for k, v in spec.column_map.items() if k in df.columns and k != v}
        return df.rename(columns=cmap) if cmap else df

    def read_frame(self, name: str) -> pd.DataFrame:
        """Kaynağın verisi, akışın okuma sürümüyle. self.data hep yeni okumadır; eski akışta sıfırsız hâli buradan türetilir."""
        df = self.data[name]
        if self.workflow.reading >= 2 or not df.attrs.get("zero_codes"):
            return df
        if name not in self._first:
            self._first[name] = first_reading(df)
        return self._first[name]

    # ---------------------------------------------------------------- okuma sürümü
    def dropped_zeros(self) -> dict[str, list[str]]:
        """Eski okumalı akışta baştaki sıfırı atılan sütunlar: {kaynak: [sütun]}. Yoksa boş: kullanıcıya söylenecek bir şey yok."""
        out = {}
        if self.workflow.reading < 2:
            for name in self.workflow.sources:
                if name in self.data:
                    old, new = self.read_frame(name), self.data[name]
                    cols = [str(c) for i, c in enumerate(new.columns) if old is not new and old.iloc[:, i].dtype != new.iloc[:, i].dtype]
                    if cols:
                        out[name] = cols
        return out

    def skipped_minus(self) -> dict[str, list[tuple[str, str]]]:
        """Eski okumalı akışta eksi yazımı okunmayan sayı sütunları: {kaynak: [(sütun, örnek)]}. Akış yeni okumadaysa boş."""
        out = {}
        if self.workflow.reading < 2:
            for name in self.workflow.sources:
                if name not in self.data:
                    continue
                df = self.data[name]
                if self._minus.get(name, (None,))[0] is not df:   # her ekran yenilemesinde yeniden taranmaz
                    self._minus[name] = (df, [(str(c), seen[0]) for i, c in enumerate(df.columns) if (seen := minus_cells(df.iloc[:, i]))])
                if self._minus[name][1]:
                    out[name] = self._minus[name][1]
        return out

    def old_matches(self) -> tuple[int, str, str] | None:
        """Eski okumalı akışta yeni harf kuralının başka eşleştireceği satır sayısı ve örnek iki yazım; fark yoksa None."""
        n, first = 0, None
        if self.workflow.reading < 2:
            for name in self.workflow.datasets:
                for st in self.step_statuses(name):
                    if st.letters:
                        n, first = n + st.letters[0], first or st.letters[1:]
        return (n, *first) if first else None

    def _keeps_dropped(self, dropped: dict[str, list[str]]) -> bool:
        """Baştaki sıfırı atılan sütunlardan biri bir veri kümesinin sonucunda olduğu gibi duruyor mu: iki okumanın sonucu kesin ayrıdır."""
        for name, ds in self.workflow.datasets.items():
            cols = set(dropped.get(ds.origin.source, ())) if ds.origin.type == "source" else set()
            cmap = self.workflow.sources[ds.origin.source].column_map if cols else {}
            cols = {cmap.get(c, c) for c in cols}
            for st in ds.steps if cols else ():
                if not st.enabled:
                    continue
                if st.op not in _KEEPS:
                    cols = set()
                    break
                cols -= {st.params.get("name"), *(c.get("as") or c["column"] for c in st.params.get("columns", []) if isinstance(c, dict))}
            try:
                if cols and any(c in (df := self.result(name)).columns and df[c].notna().any() for c in cols):
                    return True
            except ShiftFlowError:
                continue
        return False

    def _switch_changes(self) -> bool:
        """Yeni okumaya geçiş bir veri kümesinin sonucunu değiştirir mi: iki okuma da hesaplanır, yanıt veri ve akış değişene kadar saklanır."""
        key = _h([self._final_sig(n) for n in self.workflow.datasets])
        if self._switch_memo[0] != key:
            known = set(self._cache)
            try:
                same = all(_same_result(a, b) and bool(x) == bool(y) for _, a, b, x, y in self._both_readings())
            finally:
                for sig in set(self._cache) - known:   # denemenin ara sonuçları bellekte kalmasın
                    del self._cache[sig]
            self._switch_memo = (key, not same)
        return self._switch_memo[1]

    def _both_readings(self):
        """(veri kümesi, şimdiki sonuç, yeni okumadaki sonuç, şimdiki hata, yeni hata); hata veren sonuç None."""
        def run(n):
            try:
                return self.result(n), ""
            except ShiftFlowError as exc:
                return None, exc.message
        wf = self.workflow
        before, trial, out = {n: run(n) for n in wf.datasets}, wf.clone(), []
        self._switch_reading(trial)
        try:
            self.workflow = trial
            for n in wf.datasets:
                b, err = run(n)
                out.append((n, before[n][0], b, before[n][1], err))
        finally:
            self.workflow = wf
        return out

    def reading_note(self) -> str:
        """Eski okumalı akışın şeridi; yeni okumayla sonuç aynıysa (sütun sonradan kaldırılmış olabilir) boş."""
        dropped, diff, minus = self.dropped_zeros(), self.old_matches(), self.skipped_minus()
        if (dropped or diff or minus) and not self._keeps_dropped(dropped) and not self._switch_changes():
            return ""
        exp = {(n, c): exp_codes(self.data[n].iloc[:, list(map(str, self.data[n].columns)).index(c)]) for n, cols in dropped.items() for c in cols}
        out = [note for note, on in ((READING_NOTE, not all(exp.values())), (READING_NOTE_EXP, any(exp.values()))) if on]
        if diff:
            out.append(f"'{diff[1]}' ile '{diff[2]}' eşleşmiyor: {sio.count(diff[0])} satır.")
        if minus:
            out.append(READING_NOTE_MINUS)
        return " ".join(out)

    def _switch_reading(self, wf: Workflow):
        wf.reading = READING
        for name, spec in wf.sources.items():
            df = self.data.get(name)
            if df is not None:
                now = {c["name"]: c for c in _expected(df.rename(columns=spec.column_map), READING)}
                spec.expected_columns = [now[c["name"]] if c.get("type") == "number" and now.get(c["name"], {}).get("zero") else c
                                         for c in spec.expected_columns]

    def preview_reading(self) -> dict:
        """Yeni okumaya geçilirse ne değişir: {"columns": [{source, column, old, new}], "datasets": [{name, before, after, changed, error}]}."""
        cols = []
        for name, names in self.dropped_zeros().items():
            old, new = self.read_frame(name), self.data[name]
            for c in names:
                i = [str(x) for x in new.columns].index(c)
                at = [k for k, v in enumerate(new.iloc[:, i]) if isinstance(v, str)][:3]
                cols.append({"source": name, "column": c, "old": [str(old.iloc[k, i]) for k in at], "new": [new.iloc[k, i] for k in at]})
        for name, found in self.skipped_minus().items():
            cols += [{"source": name, "column": c, "old": [x], "new": [minus_text(x)]} for c, x in found]
        rows = [{"name": n, "before": None if a is None else len(a), "after": None if b is None else len(b), "changed": _changed_cells(a, b), "error": err}
                for n, a, b, _, err in self._both_readings() if a is not None or b is not None]   # ikisi de hata veriyorsa geçişten bağımsızdır
        return {"columns": cols, "datasets": rows}

    def update_reading(self):
        """Akışı yeni okumaya geçirir; geri alınabilir."""
        self._commit(self._switch_reading, check=[])

    def unbound_sources(self) -> list[str]:
        return [s for s in self.workflow.sources if s not in self.data]

    def source_paths(self) -> list[str]:
        return [s.path for s in self.workflow.sources.values() if s.path]

    # ================================================================ hesaplama
    def _origin_sig(self, ds: Dataset) -> str:
        o = ds.origin
        if o.type == "source":
            try:
                self._ensure_archive(o.source)
            except ShiftFlowError:
                pass  # hata, hesaplama sırasında kullanıcıya gösterilir
            return _h("src", o.source, self._tokens.get(o.source), self.workflow.sources[o.source].column_map, self.workflow.reading)
        return _h(o.type, o.params, [self._final_sig(i) for i in o.inputs])

    def _final_sig(self, name: str) -> str:
        """Veri kümesinin son hâlinin imzası; bağlı kümelerin önbellek anahtarına girer.

        `_compute` ile aynı parçaları içermeli: kapalı adım, parametreler ve katı doğrulama da
        sonucu değiştirir. Önceden kapalı adım burada sayılmıyordu; Eşleştir kapatılınca ona
        göre gruplayan özet önbellekteki eski sonucu gösteriyordu (çok gözlü tarama M38).
        """
        ds = self.workflow.dataset(name)
        sig = self._origin_sig(ds)
        for idx, s in enumerate(ds.steps):
            if not s.enabled:
                sig = _h(sig, "kapalı", idx)
                continue
            op = operations.REGISTRY.get(s.op)
            refs = op.refs(s.params) if op and op.refs else []
            ctx = self.context if op and op.uses_context else None
            wparams = self.parameters if op and op.uses_params else None
            strict = self.strict_validation if s.op == "validate" else None
            sig = _h(sig, s.op, s.params, [self._final_sig(r) for r in refs], ctx, wparams or None, strict)
        return sig

    def _cache_get(self, sig):
        if sig in self._cache:
            self._cache.move_to_end(sig)
            return self._cache[sig]
        return None

    def _cache_put(self, sig, val):
        self._cache[sig] = val
        self._cache.move_to_end(sig)
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)

    def _compute(self, name: str, upto: int | None, _stack=()) -> tuple[pd.DataFrame, list[StepStatus]]:
        with use_reading(self.workflow.reading):   # Sütunlara böl gibi tür tahmin eden adımlar da akışın okuma sürümüyle çalışır
            return self._compute_steps(name, upto, _stack)

    def _compute_steps(self, name: str, upto: int | None, _stack=()) -> tuple[pd.DataFrame, list[StepStatus]]:
        """Veri kümesini başlangıçtan `upto` adımına kadar hesaplar.
        upto=None tüm adımlar, -1 yalnızca başlangıç."""
        if name in _stack:
            raise WorkflowError("Döngüsel bağımlılık: " + " → ".join(_stack + (name,)))
        ds = self.workflow.dataset(name)
        statuses: list[StepStatus] = []
        o = ds.origin
        sig = self._origin_sig(ds)
        hit = self._cache_get(sig)
        if o.type == "source":
            label = f"Kaynak: {o.source}"
        else:
            label = operations.get(o.type).describe(o.params)
        if hit:
            df, st = hit
        else:
            self._tick(f"{name}: {label}")
            st = StepStatus(label=label)
            if o.type == "source":
                df = self.source_frame(o.source)
                st.messages.append(f"{sio.count(len(df))} satır × {df.shape[1]} sütun")
                # Okurken bulunanlar (atlanan başlık satırları, okunamayan tarih hücreleri) kaynakta görünsün.
                st.messages += list(df.attrs.get("read_messages", []))
                st.warnings += list(df.attrs.get("read_warnings", []))
            else:
                inputs = []
                for i in o.inputs:
                    try:
                        inputs.append(self._compute(i, None, _stack + (name,))[0])
                    except Cancelled:
                        raise
                    except ShiftFlowError as exc:
                        raise UpstreamFailure(f"Girdi veri kümesi '{i}' hatalı: {exc.message}") from exc
                op = operations.get(o.type)
                try:
                    res, letters = _run_op(op, inputs, o.params, label)
                except JoinConfirmationRequired:
                    raise  # arayüz kullanıcıdan onay ister
                except ShiftFlowError as exc:
                    raise StepFailure(name, -1, label, exc) from exc
                df = res.df
                st.rows_before = sum(len(x) for x in inputs) if o.type == "append" else len(inputs[0])
                st.messages, st.warnings, st.letters = res.messages, list(res.warnings), letters
                if inputs:
                    st.variants, vwarn, st.ignored = _variant_status(inputs[0], o.type, o.params)
                    st.warnings += vwarn
                    st.messages = list(st.messages) + st.ignored
            st.rows_after, st.cols_after = len(df), df.shape[1]
            self._cache_put(sig, (df, st))
        if o.type == "source" and self.has_total_rows(name):
            # Önbellekteki durum değişmez: 'Toplam satırını çıkar' eklenince uyarı kendiliğinden kalkar.
            st = replace(st, warnings=st.warnings + [total_row_warning(df.attrs["total_rows"], df.attrs.get("inner_totals", 0))])
        merged = self.merged_columns(name)
        if merged:
            st = replace(st, warnings=st.warnings + [merged_warning(merged)])
        statuses.append(st)
        last = len(ds.steps) - 1 if upto is None else upto
        for idx, step in enumerate(ds.steps[: last + 1]):
            op = operations.get(step.op)
            if not step.enabled:
                sig = _h(sig, "kapalı", idx)
                statuses.append(StepStatus(label="(kapalı) " + op.describe(step.params), rows_before=len(df),
                                           rows_after=len(df), cols_after=df.shape[1],
                                           messages=["Adım kapalı; veri değişmeden sonraki adıma geçer."]))
                continue
            refs = op.refs(step.params) if op.refs else []
            ctx = self.context if op.uses_context else None
            wparams = self.parameters if op.uses_params else None
            strict = self.strict_validation if step.op == "validate" else None
            sig = _h(sig, step.op, step.params, [self._final_sig(r) for r in refs], ctx, wparams or None, strict)
            hit = self._cache_get(sig)
            if hit:
                df, st = hit
            else:
                label = op.describe(step.params)
                self._tick(f"{name} › {idx + 1}. adım: {label}")
                extra = []
                for r in refs:
                    try:
                        extra.append(self._compute(r, None, _stack + (name,))[0])
                    except Cancelled:
                        raise
                    except ShiftFlowError as exc:
                        raise StepFailure(name, idx, label, ShiftFlowError(
                            f"Başvurulan '{r}' veri kümesi hatalı: {exc.message}")) from exc
                params = dict(step.params, __context__=ctx) if ctx is not None else step.params
                if wparams:
                    params = dict(params, __params__=wparams)
                if strict:
                    params = dict(params, __strict__=True)
                try:
                    res, letters = _run_op(op, [df] + extra, params, label)
                except ShiftFlowError as exc:
                    raise StepFailure(name, idx, label, exc) from exc
                found, vwarn, ignored = _variant_status(df, step.op, step.params)
                st = StepStatus(label=label, rows_before=len(df), rows_after=len(res.df),
                                cols_after=res.df.shape[1], messages=list(res.messages) + ignored,
                                warnings=list(res.warnings) + vwarn, variants=found, ignored=ignored, letters=letters)
                df = res.df
                self._cache_put(sig, (df, st))
            statuses.append(st)
        return df, statuses

    def result(self, name: str, upto: int | None = None) -> pd.DataFrame:
        return self._compute(name, upto)[0]

    def step_statuses(self, name: str) -> list[StepStatus]:
        """Başlangıç + her adımın durumu. Hatalı adım ve sonrası işaretlenir."""
        ds = self.workflow.dataset(name)
        labels = [self._origin_label(ds)] + [operations.get(s.op).describe(s.params) for s in ds.steps]
        try:
            return self._compute(name, None)[1]
        except StepFailure as f:
            try:
                ok = self._compute(name, f.index - 1)[1] if f.index >= 0 else []
            except ShiftFlowError:
                ok = []
            out = list(ok)
            out.append(StepStatus(label=labels[len(out)], error=f.cause))
            for lab in labels[len(out):]:
                out.append(StepStatus(label=lab, error=ShiftFlowError("Önceki adım hatalı olduğu için çalıştırılmadı.")))
            return out
        except ShiftFlowError as exc:
            return [StepStatus(label=lab, error=exc) for lab in labels]

    def _origin_label(self, ds):
        if ds.origin.type == "source":
            return f"Kaynak: {ds.origin.source}"
        return operations.get(ds.origin.type).describe(ds.origin.params)

    def run_all(self) -> dict[str, ShiftFlowError]:
        """Tüm veri kümelerini sırayla hesaplar. {veri kümesi: hata} döner."""
        errors = {}
        for name in self.workflow.topo_order():
            try:
                self._compute(name, None)
            except Cancelled:
                raise
            except ShiftFlowError as exc:
                errors[name] = exc
        return errors

    # ================================================================ değişiklikler
    def _snapshot(self) -> str:
        return self.workflow.to_json()

    def _commit(self, mutate, focus: str | None = None, check: list[str] | None = None):
        """Değişikliği uygular; yeni hata çıkarsa geri alır ve hatayı yükseltir."""
        before = self._snapshot()
        before_errors = set(self._errors_for(check or list(self.workflow.datasets)))
        trial = self.workflow.clone()
        mutate(trial)
        trial.validate()
        old = self.workflow
        self.workflow = trial
        targets = check if check is not None else ([focus] if focus else [])
        if focus and focus in trial.datasets:
            targets = list(dict.fromkeys(targets + [focus] + trial.dependents_of(focus)))
        for t in targets:
            if t not in trial.datasets or t in before_errors:
                continue
            try:
                self._compute(t, None)
            except Cancelled:
                self.workflow = old
                raise
            except ShiftFlowError as exc:
                self.workflow = old
                new = _edit_error(exc, t, focus)
                if new is exc:
                    raise
                raise new from exc
        if self.cancel_event is not None and self.cancel_event.is_set():
            self.workflow = old
            raise Cancelled()
        self._undo.append(before)
        self._undo = self._undo[-UNDO_LIMIT:]
        self._redo.clear()
        self.dirty = True

    def _errors_for(self, names):
        out = []
        for n in names:
            if n not in self.workflow.datasets:
                continue
            try:
                self._compute(n, None)
            except ShiftFlowError:
                out.append(n)
        return out

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    def undo(self):
        if not self._undo:
            return
        self._redo.append(self._snapshot())
        self.workflow = Workflow.from_json(self._undo.pop())
        self.dirty = True

    def redo(self):
        if not self._redo:
            return
        self._undo.append(self._snapshot())
        self.workflow = Workflow.from_json(self._redo.pop())
        self.dirty = True

    # ---------------------------------------------------------------- adımlar
    def add_step(self, dataset: str, op: str, params: dict, position: int | None = None) -> str:
        o = operations.get(op)
        if o.inputs != "1" or o.new_dataset:
            raise ShiftFlowError(f"'{o.label}' yeni veri kümesi oluşturur; adım olarak eklenemez.")
        step = Step(op=op, params=params)

        def mut(wf):
            steps = wf.dataset(dataset).steps
            steps.insert(len(steps) if position is None else position, step)
        self._commit(mut, focus=dataset)
        return step.id

    def edit_step(self, dataset: str, index: int, params: dict):
        def mut(wf):
            wf.dataset(dataset).steps[index].params = params
        self._commit(mut, focus=dataset)

    def delete_step(self, dataset: str, index: int):
        def mut(wf):
            del wf.dataset(dataset).steps[index]
        self._commit(mut, focus=dataset)

    def move_step(self, dataset: str, index: int, delta: int):
        steps = self.workflow.dataset(dataset).steps
        new = index + delta
        if not 0 <= new < len(steps):
            return index

        def mut(wf):
            st = wf.dataset(dataset).steps
            st.insert(new, st.pop(index))
        self._commit(mut, focus=dataset)
        return new

    def excel_formulas(self, dataset: str, df=None) -> dict:
        """Çıktıda Excel formülü olarak yazılacak sütunlar: {sütun: şablon}."""
        out = {}
        if dataset not in self.workflow.datasets:
            return out
        for st in self.workflow.dataset(dataset).steps:
            if st.op == "excel_formula" and st.enabled:
                out[st.params["name"]] = st.params["template"]
            elif st.op in ("rename",):
                m = st.params.get("mapping") or {}
                out = {m.get(k, k): v for k, v in out.items()}
        if df is not None:
            out = {k: v for k, v in out.items() if k in df.columns}
        return out

    def add_formula_steps(self, dataset: str, steps: list[dict]) -> int:
        """Excel'deki formüllü sütunları tek seferde 'Hesaplanan sütun' adımı olarak ekler.

        Bu sütunlar artık ShiftFlow'da hesaplandığı için kaynağın beklenen sütunlarından çıkarılır:
        ertesi günkü ham raporda bulunmamaları "sütun eksik" uyarısı vermez."""
        names = {p["name"] for p in steps}

        def mut(wf):
            ds = wf.dataset(dataset)
            if ds.origin.type == "source" and not any(
                    st.op == "drop_empty_rows" for st in ds.steps[:1]):
                # Excel'de formüller veri bittikten sonra da aşağı çekilmiş olabilir: o satırlar atılır,
                # formüller yalnız dolu satır sayısı kadar uygulanır.
                ds.steps.insert(0, Step(op="drop_empty_rows", params={"ignore": sorted(names)},
                                        note="Excel'de formülün aşağı çekildiği boş satırlar"))
            for p in steps:
                p = dict(p)
                op = p.pop("_op", "calc")
                note = "Excel formülünden alındı" if op == "calc" else "Excel'de hesaplanır (çıktıya formül yazılır)"
                ds.steps.append(Step(op=op, params=p, note=note))
            if ds.origin.type == "source":
                spec = wf.sources[ds.origin.source]
                spec.expected_columns = [c for c in spec.expected_columns if c.get("name") not in names]
        self._commit(mut, focus=dataset)
        return len(steps)

    def set_step_enabled(self, dataset: str, index: int, enabled: bool):
        def mut(wf):
            wf.dataset(dataset).steps[index].enabled = bool(enabled)
        self._commit(mut, focus=dataset)

    def set_step_note(self, dataset: str, index: int, note: str):
        def mut(wf):
            wf.dataset(dataset).steps[index].note = (note or "").strip()
        self._commit(mut, focus=dataset)

    def duplicate_step(self, dataset: str, index: int) -> int:
        """Adımın kopyasını hemen arkasına ekler; yeni adımın sırasını döndürür."""
        src = self.workflow.dataset(dataset).steps[index]
        params = json.loads(json.dumps(src.params))
        if src.op in ("calc", "conditional", "rules") and params.get("name") and not params.get("replace"):
            try:
                cols = set(map(str, self.result(dataset, index).columns))
            except ShiftFlowError:
                cols = set()
            base, k = f"{params['name']} (kopya)", 2
            name = base
            while name in cols:
                name, k = f"{base} {k}", k + 1
            params["name"] = name  # aynı adlı sütun çakışmasın

        def mut(wf):
            wf.dataset(dataset).steps.insert(index + 1, Step(op=src.op, params=params,
                                                              note=src.note, enabled=src.enabled))
        self._commit(mut, focus=dataset)
        return index + 1

    def variants_at(self, dataset: str, index: int) -> dict:
        """Adımın (index=-1: başlangıç) bulduğu farklı yazılışlar."""
        try:
            sts = self._compute(dataset, index)[1]
        except ShiftFlowError:
            return {}
        return sts[-1].variants if sts else {}

    def fix_variants(self, dataset: str, index: int, columns: list[str]):
        """Farklı yazılışları birleştiren adımı, sorunu bulan adımın önüne ekler.

        index=-1 (gruplama/pivot gibi başlangıç işlemi) için girdi veri kümesinin sonuna eklenir.
        Hemen önünde zaten bir "Yazımı birleştir" adımı varsa sütunlar ona eklenir."""
        ds = self.workflow.dataset(dataset)
        if index < 0:
            if not ds.origin.inputs:
                raise ShiftFlowError("Bu veri kümesinin girdisi yok.")
            target, pos = ds.origin.inputs[0], None
        else:
            target, pos = dataset, index
        tds = self.workflow.dataset(target)
        prev_i = (len(tds.steps) if pos is None else pos) - 1
        merged = prev_i >= 0 and tds.steps[prev_i].op == "unify"

        def mut(wf):
            steps = wf.dataset(target).steps
            if prev_i >= 0 and steps[prev_i].op == "unify":
                cols = list(steps[prev_i].params.get("columns", []))
                cols += [c for c in columns if c not in cols]
                steps[prev_i].params = dict(steps[prev_i].params, columns=cols)
            else:
                steps.insert(len(steps) if pos is None else pos, Step(op="unify", params={"columns": list(columns)}))
        self._commit(mut, focus=dataset)
        # Arayüz adımın nereye eklendiğini söyler (M71): kullanıcı Bölge özeti'ndeyken adım Vardiya verisi'ne gider.
        return {"dataset": target, "step": prev_i + 1 if merged else (len(tds.steps) + 1 if pos is None else pos + 1),
                "merged": merged}

    def ignore_variants(self, dataset: str, index: int):
        """Bu adım için farklı yazılış uyarısını kapatır."""
        def mut(wf):
            ds = wf.dataset(dataset)
            target = ds.origin if index < 0 else ds.steps[index]
            target.params = dict(target.params, ignore_variants=True)
        self._commit(mut, focus=dataset)

    # ---------------------------------------------------------------- veri kümeleri
    def add_derived(self, name: str, op: str, inputs: list[str], params: dict) -> str:
        """Birleştirme, alt alta ekleme, gruplama, pivot veya kopya ile yeni veri kümesi."""
        o = operations.get(op)
        if not o.new_dataset:
            raise ShiftFlowError(f"'{o.label}' yeni veri kümesi oluşturmaz.")
        for i in inputs:
            self.workflow.dataset(i)
        name = self.workflow.unique_name(name)

        def mut(wf):
            wf.datasets[name] = Dataset(name=name, origin=Origin(type=op, inputs=list(inputs), params=params))
        self._commit(mut, focus=name)
        return name

    def edit_origin(self, dataset: str, params: dict, inputs: list[str] | None = None):
        def mut(wf):
            ds = wf.dataset(dataset)
            if ds.origin.type == "source":
                raise ShiftFlowError("Kaynak başlangıcı düzenlenemez; 'Kaynakları bağla' ile yeni dosya seçin.")
            ds.origin.params = params
            if inputs is not None:
                if dataset in inputs or any(dataset in wf.inputs_of(i) for i in inputs):
                    pass  # validate() döngüyü yakalar
                ds.origin.inputs = list(inputs)
        self._commit(mut, focus=dataset)

    def rename_dataset(self, old: str, new: str):
        new = new.strip()
        if not new:
            raise ShiftFlowError("Ad boş olamaz.")
        if new == old:
            return
        if new in self.workflow.datasets:
            raise ShiftFlowError(f"'{new}' adı zaten kullanılıyor.")

        def mut(wf):
            items = list(wf.datasets.items())
            wf.datasets = {(new if k == old else k): v for k, v in items}
            wf.datasets[new].name = new
            for d in wf.datasets.values():
                d.origin.inputs = [new if i == old else i for i in d.origin.inputs]
                if d.origin.type == "append" and d.origin.params.get("labels"):
                    d.origin.params["labels"] = [new if x == old else x for x in d.origin.params["labels"]]
                if d.origin.type == "join" and d.origin.params.get("right_label") == old:
                    d.origin.params["right_label"] = new
                for st in d.steps:
                    if st.op == "lookup" and st.params.get("table") == old:
                        st.params["table"] = new
                    rn = lambda e: expression.rename_table(e, old, new) if isinstance(e, str) else e  # noqa: E731
                    for k in ("formula", "then", "else", "default"):
                        if k in st.params:
                            st.params[k] = rn(st.params[k])
                    for rule in st.params.get("rules", []) or []:
                        rule["value"] = rn(rule.get("value", ""))
            for o in wf.outputs:
                if o.get("dataset") == old:
                    o["dataset"] = new
        self._commit(mut, check=[])

    def delete_dataset(self, name: str):
        deps = self.workflow.dependents_of(name)
        if deps:
            raise ShiftFlowError(
                f"'{name}' silinemez; şu veri kümeleri onu kullanıyor: {', '.join(deps)}. Önce onları silin."
            )

        def mut(wf):
            ds = wf.datasets.pop(name)
            if ds.origin.type == "source":
                still = any(d.origin.source == ds.origin.source for d in wf.datasets.values())
                if not still:
                    wf.sources.pop(ds.origin.source, None)
            wf.outputs = [o for o in wf.outputs if o.get("dataset") != name]
        self._commit(mut, check=[])

    @property
    def parameters(self) -> dict:
        """İş akışı parametreleri: formülde {Ad} ile kullanılır (Excel'deki $H$1 gibi sabit hücreler)."""
        return dict(self.workflow.run_settings.get("parameters") or {})

    def set_parameters(self, params: dict):
        """{ad: değer}. Ad boş olamaz; '{', '}' içeremez. Sayı gibi yazılan değerler sayı olarak saklanır."""
        from .values import _parse_number_text
        clean = {}
        for k, v in (params or {}).items():
            k = str(k).strip()
            if not k:
                continue
            if "{" in k or "}" in k:
                raise ShiftFlowError(f"Parametre adında süslü parantez olamaz: {k}")
            if isinstance(v, str):
                num = _parse_number_text(v.strip()) if v.strip() else None
                v = num if num is not None else v
            clean[k] = v

        def mut(wf):
            rs = dict(wf.run_settings)
            if clean:
                rs["parameters"] = clean
            else:
                rs.pop("parameters", None)
            wf.run_settings = rs
        self._commit(mut, check=list(self.workflow.datasets))

    @property
    def parameter_cells(self) -> dict:
        """Excel'deki sabit hücre → parametre adı ({"H1": "Hedef Oran"}); çevirici bunları {Ad} yapar."""
        return dict(self.workflow.run_settings.get("parameter_cells") or {})

    def define_parameters_from_cells(self, cells: dict, values: dict):
        """cells: {"H1": "Hedef Oran"}, values: {"Hedef Oran": 0.95}. Var olan parametrelere eklenir."""
        params = self.parameters
        params.update(values)
        self.set_parameters(params)
        pc = self.parameter_cells
        pc.update({k.replace("$", "").upper(): v for k, v in cells.items()})

        def mut(wf):
            wf.run_settings = dict(wf.run_settings, parameter_cells=pc)
        self._commit(mut, check=[])

    def set_run_settings(self, settings: dict):
        def mut(wf):
            wf.run_settings = dict(settings)
        self._commit(mut, check=[])

    def set_outputs(self, outputs: list[dict]):
        def mut(wf):
            wf.outputs = [dict(o) for o in outputs]
        self._commit(mut, check=[])

    # ================================================================ kayıt / çıktı
    def link_report(self, source: str, report_id: str | None):
        """Kaynağı bir rapor tanımına bağlar (veya bağı kaldırır)."""
        def mut(wf):
            spec = wf.sources[source]
            spec.report_id = report_id
            if report_id and spec.kind == "paste":
                spec.kind = "report"
        self._commit(mut, check=[])

    def embed_reports(self):
        """Kullanılan rapor tanımlarını iş akışına kopyalar (taşınabilirlik)."""
        if not self.library:
            return
        used = {s.report_id for s in self.workflow.sources.values() if s.report_id}
        emb = {}
        for rid in used:
            d = self.library.get(rid)
            if d:
                emb[rid] = d.to_dict()
            elif rid in self.workflow.reports:
                emb[rid] = self.workflow.reports[rid]
        self.workflow.reports = emb

    def save_workflow(self, path: str):
        self.embed_reports()
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.workflow.to_json())
        self.dirty = False

    def load_workflow(self, path: str) -> Workflow:
        try:
            with open(path, encoding="utf-8") as fh:
                wf = Workflow.from_json(fh.read())
        except OSError as exc:
            raise WorkflowError("İş akışı dosyası açılamadı.", detail=str(exc)) from exc
        # Göreli kaynak yolları iş akışı dosyasının klasörüne göre çözülür
        # (iş akışı ve raporlar birlikte taşınabilsin diye).
        base = os.path.dirname(os.path.abspath(path))
        for spec in wf.sources.values():
            if spec.path and not os.path.isabs(spec.path):
                spec.path = os.path.normpath(os.path.join(base, spec.path))
        if self.library:
            for d in wf.reports.values():
                self.library.merge(reports.ReportDefinition.from_dict(d))
        self.workflow = wf
        self.data.clear()
        self._cache.clear()
        self._undo.clear()
        self._redo.clear()
        self.dirty = False
        return wf

    def load_source_file(self, name: str) -> pd.DataFrame:
        spec = self.workflow.sources[name]
        return sio.read_source(spec.path, spec.sheet, spec.header, spec.incoming_columns())

    def export(self, path: str, items: list | None = None, context: dict | None = None,
               warnings: list | None = None, lang: str = "tr", translate=None) -> list[str]:
        """items: [(veri kümesi, sayfa adı)] veya [(veri kümesi, sayfa adı, seçenekler)].
        Verilmezse kayıtlı çıktı listesi (grafik ve şablon ayarlarıyla) kullanılır.
        lang="en": sistem etiketleri (Toplam, Uyarılar, Rapor bilgisi) İngilizce; tarayıcı demosuyla aynı.
        translate: uyarı ve adım metinlerini çeviren işlev (arayüz sözlüğü); verilmezse metin Türkçe kalır."""
        if items is None:
            items = [(o["dataset"], o.get("sheet") or o["dataset"], o) for o in self.workflow.outputs]
        if not items:
            items = [(n, n) for n in self.workflow.datasets]
        with self.strict():
            return self._export(path, items, context, warnings, lang, translate)

    def strict(self):
        """Bu blok içinde 'Raporu durdur' doğrulamaları çıktıyı engeller."""
        from contextlib import contextmanager

        @contextmanager
        def cm():
            old = self.strict_validation
            self.strict_validation = True
            try:
                yield
            finally:
                self.strict_validation = old
        return cm()

    def _export(self, path, items, context, warnings, lang="tr", translate=None):
        sheets = []
        for it in items:
            ds, sheet = it[0], it[1]
            opts = it[2] if len(it) > 2 else {}
            try:
                df = self.result(ds)
                opts = dict(opts, sums=self.column_sums(ds))
                f = self.excel_formulas(ds, df)
                if f:
                    opts = dict(opts, formulas=f)
                vr = self.validation_rules(ds, df)
                if vr:  # aralık dışı hücreler kırmızı (M15)
                    opts = dict(opts, rules=list(opts.get("rules") or []) + vr)
                if opts.get("rules"):  # kural değeri parametre olabilir: {Hedef Oran}
                    pr = {k.lower(): v for k, v in self.parameters.items()}
                    opts = dict(opts, rules=[dict(r, value=pr.get(str(r.get("value", "")).strip()[1:-1].lower(),
                                                                  r.get("value")))
                                             if str(r.get("value", "")).strip().startswith("{") else r
                                             for r in opts["rules"]])
                sheets.append((sheet, df, opts))
            except ShiftFlowError as exc:
                raise ShiftFlowError(f"'{ds}' hesaplanamadığı için dışa aktarılamadı: {exc.message}") from exc
        rs = self.workflow.run_settings
        protected = self.source_paths() + ([rs["template"]["path"]] if rs.get("template", {}).get("path") else [])
        names = [it[0] for it in items]
        # Masaüstü ve tarayıcı demosu aynı kitabı üretir (kullanıcı kararı, 15 Aralık 2026): bütün adım
        # uyarıları "Uyarılar" sayfasına, oluşturma bilgisi "Rapor bilgisi" sayfasına. Şablon kullanan kurum
        # ikisini birlikte Rapor ayarları'ndan kapatabilir; şablon seçiliyse ayar yapılmadıkça kapalıdır
        # (kurum şablonunun sayfa listesi habersiz değişmesin).
        extra = rs.get("notes_sheet", not (rs.get("template") or {}).get("path"))  # şablonda varsayılan kapalı
        notes = self.export_notes(names, all_warnings=True) if extra else None
        info = self.export_info(names) if extra else None
        en = lang == "en"
        from . import excel_en
        return sio.write_excel(path, sheets, protected_paths=protected, template=rs.get("template"),
                               context=context, warnings=warnings,
                               notes=excel_en.notes_en(notes, translate) if en and notes else notes,
                               info=excel_en.info_en(info, translate) if en and info else info,
                               labels=excel_en.LABELS_EN if en else None,
                               period=self.data_period_text())

    def column_sums(self, name: str, _stack: tuple = ()) -> dict[str, bool]:
        """Sütunun toplamı anlamlı mı? Formülü ya da hesaplaması bilinen sütunlar için {ad: True/False}.

        Oran (Adet/Saat) adındaki "/" işaretinden değil formülünden anlaşılır: "Giriş/Çıkış Adet" = [Giriş] +
        [Çıkış] toplanır (kullanıcı kararı, 15 Aralık 2026). Kaynaktan gelen sütunlarda ad kuralı sürer."""
        ds = self.workflow.datasets.get(name)
        if ds is None or name in _stack:
            return {}
        known: dict[str, bool] = {}
        for i in (ds.origin.inputs or []) if ds.origin.type != "source" else []:
            for k, v in self.column_sums(i, _stack + (name,)).items():
                known[k] = known.get(k, True) and v
        if ds.origin.type in ("group", "pivot"):
            known = _value_sums(ds.origin.params, known) if ds.origin.type == "group" else {}
        for st in ds.steps:
            if not st.enabled:
                continue
            p = st.params
            if st.op == "calc" and p.get("name"):
                r = formula_sums(str(p.get("formula", "")), known)
                if r is None:
                    known.pop(str(p["name"]), None)
                else:
                    known[str(p["name"])] = r
            elif st.op == "rename":
                for a, b in (p.get("mapping") or {}).items():
                    if a in known:
                        known[b] = known.pop(a)
        return known

    def drop_totals(self, dataset: str):
        """Tek tık: 'Toplam satırını çıkar' adımını akışın başına ekler (ertesi günün dosyasında da çalışır)."""
        self.add_step(dataset, "drop_totals", {}, position=0)

    def has_total_rows(self, dataset: str) -> bool:
        ds = self.workflow.datasets.get(dataset)
        if ds is None or ds.origin.type != "source" or any(s.op == "drop_totals" and s.enabled for s in ds.steps):
            return False
        df = self.data.get(ds.origin.source)
        return df is not None and bool(df.attrs.get("total_rows"))

    def merged_columns(self, dataset: str) -> dict[str, int]:
        """Birleştirilmiş hücre yüzünden boş gelen, henüz 'Aşağı doldur' uygulanmamış sütunlar → boş hücre sayısı."""
        ds = self.workflow.datasets.get(dataset)
        if ds is None or ds.origin.type != "source":
            return {}
        df, spec = self.data.get(ds.origin.source), self.workflow.sources.get(ds.origin.source)
        if df is None or not df.attrs.get("merged_cols"):
            return {}
        cmap = spec.column_map if spec else {}
        done = {c for s in ds.steps if s.op == "fill_down" and s.enabled for c in s.params.get("columns", [])}
        cols = {cmap.get(c, c): n for c, n in df.attrs["merged_cols"].items()}
        return {c: n for c, n in cols.items() if c not in done}

    def fill_merged(self, dataset: str):
        """Tek tık: birleştirilmiş sütunlar için 'Aşağı doldur' adımını ekler. Toplam satırı çıkarılıyorsa ondan
        sonra gelir: önce doldurulursa 'TOPLAM' satırı tanınmaz."""
        cols = list(self.merged_columns(dataset))
        if cols:
            steps = self.workflow.dataset(dataset).steps
            pos = 1 if steps and steps[0].op == "drop_totals" else 0
            self.add_step(dataset, "fill_down", {"columns": cols, "direction": "down"}, position=pos)

    def data_period_text(self) -> str | None:
        """Kaynakların veri dönemi (ilk tarih sütunu): '02.11.2026 07:06 – 03.11.2026 06:50'."""
        for name in self.workflow.sources:
            per = data_period(self.data.get(name))
            if per:
                return per[2]
        return None

    def with_inputs(self, datasets: list[str]) -> list[str]:
        """Çıktı sayfaları ve onları besleyen veri kümeleri, hesap sırasıyla (önce girdi, sonra sonuç).

        Çıktıya yalnız özet seçildiğinde özetin girdisindeki uyarı ("14 satırda sıfıra bölme oluştu") ve
        adımlar kitapta görünmüyordu (Windows denemesi, 15 Aralık 2026)."""
        out: list[str] = []

        def add(name, stack=()):
            if name in out or name in stack or name not in self.workflow.datasets:
                return
            for i in self.workflow.deps(name):
                add(i, stack + (name,))
            out.append(name)

        for ds in datasets:
            add(ds)
        return out

    def export_notes(self, datasets: list[str], all_warnings: bool = False) -> list[tuple[str, str, str]]:
        """Çıktıya taşınacak uyarılar: (veri kümesi, adım, uyarı).

        Ekranda "Aynı değerin farklı yazılışları var" denen tablo Excel'de notsuz çıkıyordu;
        "Bu adım için sorma" ile gizlenen uyarı da burada "yok sayıldı" diye yazılır (M13, M14).
        all_warnings: adımların bütün uyarıları (eşleşmeyen anahtar, doğrulama…) da yazılır (M15). Dışa
        aktarma (masaüstü ve demo) bunu kullanır; False yalnız yazım uyarılarını verir."""
        out = []
        for ds in self.with_inputs(datasets):
            try:
                sts = self._compute(ds, None)[1]
            except ShiftFlowError:
                continue
            for i, st in enumerate(sts):
                where = "başlangıç" if i == 0 else f"{i}. adım"
                extra = list(st.warnings) if all_warnings else []
                for w in dict.fromkeys(extra + variants.describe(st.variants) + list(st.ignored)):
                    out.append((ds, where, w))
        return out

    def validation_rules(self, dataset: str, df: pd.DataFrame) -> list[dict]:
        """Doğrula adımlarının aralık kontrolleri Excel'de koşullu biçim olur: aralık dışı hücre kırmızı (M15).

        Excel'in kendi kuralı olduğu için dosyada değer değişince renk de değişir."""
        rules = []
        ds = self.workflow.datasets.get(dataset)
        for st in (ds.steps if ds else []):
            if st.op != "validate" or not st.enabled:
                continue
            for c in st.params.get("checks", []):
                if c.get("check") != "range" or c.get("column") not in df.columns:
                    continue
                for op, k in (("<", "min"), (">", "max")):
                    if str(c.get(k) if c.get(k) is not None else "").strip():
                        rules.append({"column": c["column"], "op": op, "value": str(c[k]).strip(), "color": "red"})
        return rules

    def export_info(self, datasets: list[str]) -> list[tuple[str, str, str]]:
        """'Rapor bilgisi' sayfası: (bölüm, öğe, değer). Oluşturma anı, kaynak dosyalar, veri dönemi,
        adımlar ve durumları, aralık dışı satırların Excel satır numaraları (M15, M16, M70).

        Önceden dışa aktarılan kitapta yalnız veri vardı: hangi dosyadan, hangi dönem, hangi adımlarla
        üretildiği ve hangi satırların kuralı sağlamadığı yazmıyordu."""
        rows = [("Rapor", "Oluşturuldu", sio.screen_date(datetime.now(), time=True))]
        for name, spec in self.workflow.sources.items():
            rows.append(("Kaynak", name, os.path.basename(spec.path) if spec.path else "yapıştırılan / örnek veri"))
            per = data_period(self.data.get(name))
            if per:
                rows.append(("Veri dönemi", name, per[2]))
        for ds in self.with_inputs(datasets):
            try:
                df, sts = self._compute(ds, None)
            except ShiftFlowError:
                continue
            steps = self.workflow.datasets[ds].steps
            for i, st in enumerate(sts):
                where = "başlangıç" if i == 0 else f"{i}. adım"
                if i and not steps[i - 1].enabled:
                    state = "kapalı"
                else:
                    state = f"{len(st.warnings)} uyarı" if st.warnings else "tamam"
                rows.append(("Adım", f"{ds} › {where}", f"{st.label} ({state})"))
            for st in steps:
                if st.op != "validate" or not st.enabled:
                    continue
                for c in st.params.get("checks", []):
                    if c.get("check") != "range" or c.get("column") not in df.columns:
                        continue
                    with use_reading(self.workflow.reading):
                        x, _ = to_number(df[c["column"]], minus=[])
                    bad = pd.Series(False, index=df.index)
                    try:
                        lo, hi = (operations._bound(c.get(k), self.parameters) for k in ("min", "max"))
                    except ShiftFlowError:
                        continue
                    if lo is not None:
                        bad |= x < lo
                    if hi is not None:
                        bad |= x > hi
                    if bad.any():
                        excel = [str(i + 2) for i, b in enumerate(bad.tolist()) if b]  # 1. satır başlık
                        rows.append(("Doğrulama", ds, f"'{c['column']}' aralık dışında (kırmızı): Excel satırı "
                                     + ", ".join(excel[:30]) + ("…" if len(excel) > 30 else "")))
        return rows
