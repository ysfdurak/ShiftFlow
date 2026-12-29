// ShiftFlow tarayıcı demosu — arayüz.
// Hesaplamanın tamamı Python motorunda (sfweb.py → shiftflow.engine) yapılır.
// Bu dosya yalnızca ekranı çizer ve motora komut gönderir.
//
// İki arka uç vardır:
//   PyodideBackend : yayındaki sürüm; Python tarayıcının içinde çalışır, ağ yok.
//   DevBackend     : yalnız geliştirme/test (?dev=1); aynı sfweb.py yerel test sunucusunda çalışır.

import { sayiAlaniKoru } from "./ortak-arayuz.js";
import { yerelGun } from "./ortak-zaman.js";

sayiAlaniKoru();   // sayfayı kaydırmak odaktaki sayı alanını değiştirmesin

const $ = (s, el = document) => el.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const nextFrame = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));

// Dil: i18n.js ekrandaki metni çevirir. Değeri metninden okunan öğeler (sütun ve veri kümesi seçenekleri,
// sütun kutuları) ve kullanıcı verisi translate="no" ile işaretlidir; çevrilirse seçilen değer bozulur.

// ================================================================ arka uçlar
class PyodideBackend {
  async init(progress) {
    const manifest = await (await fetch("manifest.json", { cache: "no-cache" })).json();
    // Pyodide ve paketleri bu sitenin pyodide/ klasöründen gelir; dış adrese istek yok.
    const indexURL = new URL("pyodide/", location.href).href;
    progress("Python (Pyodide) yükleniyor…");
    await new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = indexURL + "pyodide.js";
      s.onload = resolve;
      s.onerror = () => reject(new Error("Pyodide yüklenemedi. Sayfayı yenileyin; sorun sürerse bağlantınızı kontrol edin."));
      document.head.appendChild(s);
    });
    // İndirme yarıda kesilirse Pyodide hatayı içinde yutar ve hiç dönmez: "yükleniyor" penceresi açık kalıyordu
    // (hoyrat testi, 22 Aralık 2026). Kesilen ilk motor dosyası yüklemenin hatası sayılır.
    const indir = globalThis.fetch;
    let koptu;
    const kopus = new Promise((_, reject) => { koptu = reject; });
    globalThis.fetch = (adres, ...a) => indir.call(globalThis, adres, ...a).catch((e) => {
      if (!String(adres?.url || adres).startsWith(indexURL)) throw e;
      koptu(new Error("Pyodide yüklenemedi. Sayfayı yenileyin; sorun sürerse bağlantınızı kontrol edin."));
      return new Promise(() => {});
    });
    try {
      this.py = await Promise.race([globalThis.loadPyodide({ indexURL }), kopus]);
    } finally {
      globalThis.fetch = indir;
    }
    progress("pandas ve numpy yükleniyor…");
    await this.py.loadPackage(manifest.packages, { checkIntegrity: true });
    progress("Excel kitaplığı (openpyxl) yükleniyor…");
    const wheels = manifest.wheels.map((w) => new URL(w, location.href).href);
    await this.py.loadPackage(wheels);
    progress("ShiftFlow motoru yükleniyor…");
    const zip = await (await fetch(manifest.engine)).arrayBuffer();
    this.py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/sf" });
    this.py.runPython("import sys; sys.path.insert(0, '/home/pyodide/sf'); import os; os.environ['SFWEB_DIR'] = '/tmp/sfweb'");
    this.api = this.py.pyimport("sfweb");
  }
  async call(name, args) {
    return JSON.parse(this.api.dispatch(name, JSON.stringify(args ?? null)));
  }
  async putFile(name, bytes) {
    this.py.FS.mkdirTree("/tmp/upload");
    const path = "/tmp/upload/" + name.replace(/[\\/]/g, "_");
    this.py.FS.writeFile(path, bytes);
    return path;
  }
  async getFile(path) {
    return this.py.FS.readFile(path);
  }
}

class DevBackend {
  async init(progress) {
    progress("Geliştirme sunucusuna bağlanılıyor…");
  }
  async call(name, args) {
    const r = await fetch("/api", { method: "POST", body: JSON.stringify({ name, args: args ?? null }) });
    return r.json();
  }
  async putFile(name, bytes) {
    const r = await fetch("/put?name=" + encodeURIComponent(name), { method: "POST", body: bytes });
    return (await r.json()).path;
  }
  async getFile(path) {
    const r = await fetch("/get?path=" + encodeURIComponent(path));
    return new Uint8Array(await r.arrayBuffer());
  }
}

const backend = new URLSearchParams(location.search).get("dev") === "1" ? new DevBackend() : new PyodideBackend();

// ================================================================ durum
const ui = { meta: null, focus: null, upto: null, st: null, busy: 0 };

async function cmd(name, args, { quiet = false } = {}) {
  try { await startEngine(); } catch (e) { return { ok: false, error: e.message }; }
  ui.busy++;
  const t = setTimeout(() => ($("#busy").hidden = false), 250);
  await nextFrame();
  try {
    const res = await backend.call(name, args);
    if (!res.ok && !quiet) showError(res.error, res.detail);
    return res;
  } catch (e) {
    showError("Arayüz hatası: " + e.message);
    return { ok: false, error: e.message };
  } finally {
    clearTimeout(t);
    if (--ui.busy === 0) $("#busy").hidden = true;
  }
}

let toastTimer;
// Bildirim altta durur, diyalog açılınca kapanır (önceden diyaloğun üstünde kalıyordu: M64).
function toast(text, ms = 4000) {
  const el = $("#toast");
  // Birden çok ileti ayrı satırda: her biri ayrı metin düğümü olarak çevrilir (i18n.js).
  el.replaceChildren(...[].concat(text).map((t) => Object.assign(document.createElement("div"), { textContent: t })));
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), ms);
}

let pendingError = null;
function showError(msg, detail, title = "Değişiklik uygulanmadı.") {
  pendingError = { msg, detail, title };
  renderNotice();
}

// ================================================================ sayfadan çıkış
// Akış ve yüklenen veri yalnız bu sekmenin belleğinde yaşar: yenileme, kapatma ya da dil
// değiştirme (tam sayfa gezinmesi) hepsini siler. Veri varken tarayıcı önce sorar.
function hasWork() { return !!(ui.st && ui.st.datasets && ui.st.datasets.length); }
window.SF_HAS_WORK = hasWork;
window.addEventListener("beforeunload", (e) => {
  if (!hasWork() || window.SF_LEAVE_OK) return;
  e.preventDefault();
  e.returnValue = "";
});

// ================================================================ çizim
const KIND = { source: "Kaynak", pivot: "Pivot", group: "Grupla", join: "Birleştir", append: "Alt alta", copy: "Kopya" };
const START_TITLE = { pivot: "pivot sonucu", group: "gruplama sonucu", join: "birleştirme sonucu", append: "alt alta ekleme sonucu" };

// Yeniden çizimde klavye odağı kaybolmasın: seçilen veri kümesi/adım düğmesine geri konur.
function focusKey() {
  const a = document.activeElement;
  if (a && a.classList.contains("ds-pick")) return ["ds", a.closest("li").querySelector(".ds-name").textContent];
  if (a && a.classList.contains("step-pick")) return ["step", a.dataset.i];
  return null;
}
function restoreFocus(k) {
  if (!k) return;
  const el = k[0] === "ds"
    ? [...document.querySelectorAll("#ds-list .ds-pick")].find((b) => b.querySelector(".ds-name").textContent === k[1])
    : document.querySelector(`#step-list .step-pick[data-i="${k[1]}"]`);
  if (el) el.focus();
}

async function refresh(extra = {}) {
  const fk = focusKey();
  if (extra.focus !== undefined) { ui.focus = extra.focus; ui.upto = null; }
  if (extra.upto !== undefined) ui.upto = extra.upto;
  const st = await cmd("state", { dataset: ui.focus, upto: ui.upto });
  if (!st.ok) return;
  ui.st = st;
  ui.reading = null;   // adım değişince okuma önizlemesi bayatlar
  ui.focus = st.focus;
  ui.upto = st.upto;
  const has = st.datasets.length > 0;
  $("#work").hidden = !has;
  $("#welcome").classList.toggle("compact", has);
  renderDatasets();
  renderSteps();
  renderPreview();
  renderNotice();
  restoreFocus(fk);
  saveFlow();
}

// ================================================================ akışın saklanması
// Yalnız akış (adımlar, formüller, sütun adları) bu tarayıcıda saklanır; yüklenen veri hiçbir zaman yazılmaz
// (M30, kullanıcı kararı 15 Aralık 2026). Depolama kapalıysa sessizce vazgeçilir.
const FLOW_KEY = "shiftflow.akis";
function readFlow() { try { const v = JSON.parse(localStorage.getItem(FLOW_KEY)); return v && v.json ? v : null; } catch { return null; } }
function dropFlow() { try { localStorage.removeItem(FLOW_KEY); } catch { /* depolama kapalı */ } }
async function saveFlow() {
  if (!ui.st || !ui.st.datasets.some((d) => d.steps || d.origin !== "source")) return;
  const r = await backend.call("workflow_json", {}).catch(() => ({ ok: false }));   // arkada kayıt: bağlantı koparsa sonraki değişiklikte yeniden denenir
  if (!r.ok) return;
  try { localStorage.setItem(FLOW_KEY, JSON.stringify({ json: r.json, at: new Date().toISOString(), names: ui.st.datasets.map((d) => d.name) })); } catch { /* dolu ya da kapalı */ }
}
function renderResume() {
  const box = $("#resume"), f = readFlow();
  box.hidden = !f;
  if (!f) return;
  box.innerHTML = `<strong>Son akışınız bu tarayıcıda duruyor.</strong> <span translate="no">${esc(f.names.join(", "))}</span>
    <div class="muted small">Yalnız adımlar saklandı; verinizi yeniden seçmeniz gerekir.</div>
    <div class="actions"><button class="btn small primary" data-x="go">Kaldığım yerden devam et</button><button class="btn small" data-x="del">Sil</button></div>`;
  box.querySelector("[data-x=del]").onclick = () => { dropFlow(); renderResume(); };
  box.querySelector("[data-x=go]").onclick = async () => {
    const r = await cmd("load_workflow", { json: f.json }, { quiet: true });
    if (!r.ok) { dropFlow(); renderResume(); return showErrorTop(r.error, r.detail, "Akış yüklenmedi."); }
    pendingError = null;
    await refresh({ focus: r.focus });
    // Örnek akışta veri sentetiktir: kaynakları sormadan bağlanır.
    if (r.unbound.length && r.unbound.every((n) => ui.st.sample_sources.includes(n))) {
      const b = await cmd("bind_sample");
      if (b.ok) return refresh({});
    }
    toast("Akış yüklendi. Kaynaklar için önizlemedeki uyarıdan dosya seçin.", 6000);
  };
}

function renderDatasets() {
  const ul = $("#ds-list");
  ul.innerHTML = "";
  // Her satır bir <button>: Tab sıradakine geçer, Enter/Boşluk seçer. (Önceden li.onkeydown bir ok fonksiyonuyla
  // `e.key === "Enter" && …` döndürüyordu; Tab'da dönen false olayı iptal ediyor, odak satırda kilitleniyordu: M1.)
  for (const d of ui.st.datasets) {
    const li = document.createElement("li");
    const on = d.name === ui.focus;
    li.className = on ? "active" : "";
    li.innerHTML = `<button type="button" class="ds-pick"${on ? ' aria-current="true"' : ""}>
      <span class="ds-name" translate="no" title="${esc(d.name)}">${esc(d.name)}</span>
      <span class="ds-kind">${esc(KIND[d.origin] || d.origin)}${d.steps ? ` · ${d.steps} adım` : ""}</span></button>
      ${d.origin !== "source" ? `<button class="link-btn del-ds" data-del="${esc(d.name)}" title="Veri kümesini sil" aria-label="'${esc(d.name)}' veri kümesini sil">✕</button>` : ""}`;
    li.querySelector(".ds-pick").onclick = () => {
      pendingError = null;
      refresh({ focus: d.name });
    };
    ul.appendChild(li);
  }
  ul.querySelectorAll("[data-del]").forEach((b) => (b.onclick = async () => {
    if (!confirm(`'${b.dataset.del}' silinsin mi?`)) return;
    const r = await cmd("delete_dataset", { dataset: b.dataset.del });
    if (r.ok) refresh({ focus: null });
  }));
  $("[data-act=undo]").disabled = !ui.st.undo;
  $("[data-act=redo]").disabled = !ui.st.redo;
  // Örnek verinin günü baştan yazılır (M52) ve vardiya günü olarak (gece vardiyası ertesi sabaha uzanır: M53).
  const day = ui.st.sample_day;
  $("#day-info").textContent = day ? `Şu an: ${day} vardiya günü (07:00 → ertesi gün 07:00), örnek veri` : "";
  $("[data-act=nextday]").disabled = !day || dayBusy;
  $("[data-act=prevday]").disabled = !day || dayBusy || day === FIRST_DAY;
  const cur = ui.st.datasets.find((d) => d.name === ui.focus);
  $("[data-act=rebind]").disabled = !(cur && cur.origin === "source");
}
const FIRST_DAY = "02.11.2026";
let dayBusy = false;

// Üçüncü öğe ekran okuyucu metni: simge aria-hidden, durum yalnız renkte/işarette kalmasın (M59).
function stepIcon(s) {
  if (s.error) return ["st-err", "✕", "Hata"];
  if (!s.enabled) return ["st-off", "–", "Kapalı"];
  if (s.warnings.length) return ["st-warn", "!", "Uyarı"];
  // "Bu adım için sorma" uyarıyı gizler ama sorun yerinde durur: adım temiz (✓) görünmez (M14).
  if ((s.ignored || []).length) return ["st-ignored", "!", "Uyarı yok sayıldı"];
  return ["st-ok", "✓", "Tamam"];
}

function rowsText(s) {
  if (s.rows_after == null) return "";
  const n = (x) => x.toLocaleString(window.SF_LOCALE || "tr-TR");
  if (s.rows_before != null && s.rows_before !== s.rows_after) return `${n(s.rows_before)} → ${n(s.rows_after)} satır`;
  return `${n(s.rows_after)} satır · ${s.cols_after} sütun`;
}

function renderSteps() {
  const ol = $("#step-list");
  ol.innerHTML = "";
  $("#steps-title").textContent = `Adımlar — ${ui.focus}`;
  const steps = ui.st.steps || [];
  const last = steps.length - 2;
  for (const s of steps) {
    const li = document.createElement("li");
    li.className = "step" + (s.index === ui.upto ? " active" : "") + (s.enabled ? "" : " off");
    const [cls, ic, sr] = stepIcon(s);
    const num = s.index < 0 ? "" : `<span class="step-num">${s.index + 1}.</span>`;
    const msgs = [];
    if (s.error) msgs.push(`<div class="step-msg err">${esc(s.error)}</div>`);
    else for (const w of s.warnings.slice(0, 2)) msgs.push(`<div class="step-msg warn">${esc(w)}</div>`);
    if (!s.error && !s.warnings.length) for (const w of (s.ignored || []).slice(0, 2)) msgs.push(`<div class="step-msg ignored">${esc(w)}</div>`);
    // Adım seçimi bir düğme: klavyeyle Tab ile gelinir, Enter/Boşluk ile önizlenir (M36).
    li.innerHTML = `<button type="button" class="step-pick" data-i="${s.index}"${s.index === ui.upto ? ' aria-current="step"' : ""}>
        <span class="step-row"><span class="step-icon ${cls}" aria-hidden="true">${ic}</span><span class="sr-only">${sr}: </span>
        <span class="step-label">${num}${esc(s.label)}</span></span>
        <span class="step-meta">${esc(rowsText(s))}</span></button>${msgs.join("")}
      ${s.index >= 0 ? `<div class="step-tools">
        ${OPS.some((o) => o.op === s.op && o.load) ? '<button class="link-btn" data-t="edit" title="Adımı düzenle (çift tıklama da açar)">Düzenle</button>' : ""}
        <button class="link-btn" data-t="toggle" title="Adımı silmeden kapat/aç">${s.enabled ? "Kapat" : "Aç"}</button>
        <button class="link-btn" data-t="up" ${s.index === 0 ? "disabled" : ""} title="Yukarı taşı">↑</button>
        <button class="link-btn" data-t="down" ${s.index === last ? "disabled" : ""} title="Aşağı taşı">↓</button>
        <button class="link-btn" data-t="del" title="Adımı sil">Sil</button></div>` : ""}`;
    li.onclick = (e) => {
      const t = e.target.dataset.t;
      if (t) return stepTool(t, s.index, e.target);
      pendingError = null;
      refresh({ upto: s.index });
    };
    if (s.index >= 0) li.ondblclick = (e) => { if (!e.target.dataset.t) editStep(s.index, li.querySelector(".step-pick")); };
    ol.appendChild(li);
  }
}

// Seçili adım listenin görünen kısmında olsun: eklenen 7. adım kaydırılan listenin altında kalıyordu (M66).
// Yalnız liste kendi içinde kayar; sayfa kaydırılmaz.
function revealActiveStep() {
  const ol = $("#step-list");
  const li = ol.querySelector(".step.active");
  if (!li || ol.scrollHeight <= ol.clientHeight) return;
  const top = li.getBoundingClientRect().top - ol.getBoundingClientRect().top + ol.scrollTop;
  const bottom = top + li.offsetHeight;
  if (top < ol.scrollTop) ol.scrollTop = top;
  else if (bottom > ol.scrollTop + ol.clientHeight) ol.scrollTop = bottom - ol.clientHeight;
}

// Var olan adımı formunda açar (M32). Demo formunun gösteremediği adım (birden çok koşul/kontrol) açıklanır.
async function editStep(index, opener) {
  const r = await cmd("step_params", { dataset: ui.focus, index });
  if (!r.ok) return;
  const def = OPS.find((o) => o.op === r.op && o.load);
  const values = def && def.load(r.params || {});
  if (!values) {
    showError("Bu adım demoda düzenlenemiyor (birden çok koşul ya da kontrol içeriyor). Silip yeniden ekleyebilirsiniz; masaüstü uygulamasında düzenlenebilir.", "", "Düzenlenemedi.");
    return;
  }
  openForm(def, opener, { index, values });
}

async function stepTool(t, index, el) {
  const ds = ui.focus;
  let r;
  if (t === "edit") return editStep(index, el);
  if (t === "toggle") r = await cmd("toggle_step", { dataset: ds, index });
  if (t === "up") r = await cmd("move_step", { dataset: ds, index, delta: -1 });
  if (t === "down") r = await cmd("move_step", { dataset: ds, index, delta: 1 });
  if (t === "del") r = await cmd("delete_step", { dataset: ds, index });
  if (r && r.ok) { pendingError = null; refresh({ upto: null }); }
}

// Sayılar arayüz dilinin yazımıyla: İngilizcede 1,035 ve 122.7 (önceden her dilde 1.035 ve 122,7: M47).
// Yıl sütunu (YIL/YEAR ya da adı Yıl) binlik ayırıcısız: 2026, '2.026' değil (M44).
function fmt(v, type, col = {}) {
  if (v === null || v === undefined || v === "") return null;
  if (typeof v === "number" && col.plain) return String(v);
  if (typeof v === "number") return v.toLocaleString(window.SF_LOCALE || "tr-TR", { maximumFractionDigits: col.decimals ?? 2 });
  if (typeof v === "boolean") return v ? "DOĞRU" : "YANLIŞ";
  return String(v);
}

// Baştaki/sondaki ve çift boşluklar görünür yapılır ('A Blok ' ile 'A Blok' ayırt edilsin).
function showSpaces(t) {
  const m = /^(\s*)(.*?)(\s*)$/s.exec(t);
  const mark = (w) => w ? `<span class="ws" title="${w.length} boşluk">${"·".repeat(w.length)}</span>` : "";
  return mark(m[1]) + esc(m[2]).replace(/ {2,}/g, (w) => mark(w)) + mark(m[3]);
}

const TYPE_LABEL = { number: "123", date: "tarih", text: "abc" };
// Ekran okuyucu için tip adı: başlık "Personel IDabc" diye okunmasın (M60).
const TYPE_SR = { number: "sayı", date: "tarih", text: "metin" };
const TOTAL = "Genel Toplam";

function renderPreview() {
  const grid = $("#grid");
  const p = ui.st.preview;
  const cur = (ui.st.steps || []).find((s) => s.index === ui.upto);
  // Özet veri kümesinde başlangıç bitmiş özettir: "başlangıç" yazmak yanıltıyordu (M68).
  const origin = (ui.st.datasets.find((d) => d.name === ui.focus) || {}).origin;
  const start = START_TITLE[origin] || "başlangıç";
  $("#preview-title").textContent = cur ? `Önizleme — ${cur.index < 0 ? start : cur.index + 1 + ". adımdan sonra"}` : "Önizleme";
  if (!p) {
    grid.innerHTML = `<tr><td class="empty-state">${esc(ui.st.preview_error || "Bu adımda önizleme yok.")}</td></tr>`;
    $("#preview-count").textContent = "";
    scrollHint();
    return;
  }
  $("#preview-count").textContent = p.total > p.rows.length
    ? `${p.total.toLocaleString(window.SF_LOCALE || "tr-TR")} satırın ilk ${p.rows.length} satırı`
    : `${p.total.toLocaleString(window.SF_LOCALE || "tr-TR")} satır`;
  // "Genel Toplam" motorun ürettiği etikettir (veri değil): tablo çevrilmediği için burada arayüz diline çevrilir.
  const T = window.SF_T || ((x) => x);
  const sys = (name) => (name === TOTAL ? T(TOTAL) : name.endsWith(" | " + TOTAL) ? name.slice(0, -TOTAL.length) + T(TOTAL) : name);
  const head = `<thead><tr><th class="rownum" scope="col">#</th>${p.columns.map((c) =>
    `<th scope="col">${esc(sys(c.name))}<span class="type" aria-hidden="true">${T(TYPE_LABEL[c.type] || "")}</span>${
      TYPE_SR[c.type] ? `<span class="sr-only" translate="yes">(${TYPE_SR[c.type]})</span>` : ""}</th>`).join("")}</tr></thead>`;
  const cap = `<caption class="sr-only" translate="no">${esc(T($("#preview-title").textContent))}: ${esc(T($("#preview-count").textContent))}</caption>`;
  const body = p.rows.map((r, i) => {
    const total = typeof r[0] === "string" && r[0] === TOTAL;
    return `<tr${total ? ' class="total"' : ""}><td class="rownum">${i + 1}</td>${r.map((v, j) => {
      const t = total && j === 0 ? T(TOTAL) : fmt(v, p.columns[j].type, p.columns[j]);
      const num = typeof v === "number";
      return t === null ? `<td class="empty">—</td>` : `<td${num ? ' class="num"' : ""}>${num ? esc(t) : showSpaces(t)}</td>`;
    }).join("")}</tr>`;
  }).join("");
  grid.innerHTML = cap + head + `<tbody>${body}</tbody>`;
  scrollHint();
}

// Tablo yana taşıyorsa görünmeyen sütun sayısı yazılır; telefonda "Genel Toplam" sessizce ekran dışında kalıyordu (M63).
function scrollHint() {
  const wrap = $(".table-wrap");
  const hint = $("#scroll-hint");
  // Ekran konumuyla ölçülür: offsetLeft tablonun değil sayfanın kenarından sayılıyordu; geniş ekranda tablo
  // sağ sütunda durunca taşma yokken "6 sütun daha" yazıyordu (ön test, 18 Aralık 2026).
  const right = wrap.getBoundingClientRect().right;
  const hidden = [...wrap.querySelectorAll("#grid thead th")].filter((th) => {
    const r = th.getBoundingClientRect();
    return r.left + r.width / 2 > right;
  }).length;
  wrap.classList.toggle("more", hidden > 0);
  hint.hidden = hidden === 0;
  if (hidden) hint.textContent = `→ ${hidden} sütun daha: tabloyu yana kaydırın`;
}

// #notice canlı bölgedir (aria-live=polite; engelleyen hata role=alert): ekran okuyucu uyarıyı duyurur (M58).
// İçerik değişmediyse yeniden yazılmaz; her yenilemede aynı uyarı tekrar okunmasın.
function renderNotice() {
  const box = document.createElement("div");
  buildNotice(box);
  const live = $("#notice");
  if (live.dataset.sig === box.innerHTML) return;
  live.dataset.sig = box.innerHTML;
  live.replaceChildren(...box.childNodes);
}

// Eski okumalı akış: sonuç değişmesin diye baştaki sıfırlar eskisi gibi atılır. Geçiş önce önizlenir, ↶ ile geri alınır.
function readingNotice(box) {
  const d = document.createElement("div"), lines = ui.reading;
  d.className = "notice info";
  d.innerHTML = lines
    ? `<strong>Yeni okumada baştaki sıfırlar korunur, kodda büyük I ile küçük i de eşleşir, sonda ya da uzun çizgiyle yazılmış eksiler okunur.</strong>
      <ul>${lines.slice(0, 20).map((x) => `<li>${esc(x)}</li>`).join("")}${lines.length > 20 ? "<li>…</li>" : ""}</ul>
      <div class="actions"><button class="btn small primary" data-x="reading-ok">Akışı geçir</button><button class="btn small" data-x="reading-no">Vazgeç</button></div>`
    : `<span>${esc(ui.st.reading_note)}</span> <button class="btn small" data-x="reading">Yeni okumaya geçir</button>`;
  const on = (x, f) => { const b = d.querySelector(`[data-x=${x}]`); if (b) b.onclick = f; };
  on("reading", async () => { const r = await cmd("preview_reading"); if (r.ok) { ui.reading = r.lines; renderNotice(); } });
  on("reading-no", () => { ui.reading = null; renderNotice(); });
  on("reading-ok", async () => {
    const r = await cmd("update_reading"); ui.reading = null;
    if (r.ok) toast("Akış yeni okumaya geçti. Geri almak için ↶.", 6000);
    refresh({ upto: null });
  });
  box.appendChild(d);
}

function buildNotice(box) {
  if (pendingError) {
    const d = document.createElement("div");
    d.className = "notice err";
    d.setAttribute("role", "alert");
    d.innerHTML = `<strong>${esc(pendingError.title)}</strong> ${esc(pendingError.msg)}
      ${pendingError.detail ? `<span class="detail">${esc(pendingError.detail)}</span>` : ""}
      <div class="actions"><button class="btn small" data-x="close">Tamam</button></div>`;
    d.querySelector("[data-x=close]").onclick = () => { pendingError = null; renderNotice(); };
    box.appendChild(d);
  }
  if (ui.st && (ui.st.unbound || []).length) {
    // Yüklenen akışın kaynaklarının verisi JSON'da yok: her biri için dosya (ya da örnek veri) istenir (M6).
    const d = document.createElement("div");
    d.className = "notice warn";
    const sample = (ui.st.sample_sources || []).some((n) => ui.st.unbound.includes(n));
    d.innerHTML = `<strong>Akış yüklendi; kaynak verisi bekleniyor.</strong> Akış dosyası veriyi taşımaz. Şu kaynaklar için dosya seçin: ${ui.st.unbound.map((n) => `<b translate="no">${esc(n)}</b>`).join(", ")}.
      <div class="actions">${ui.st.unbound.map((n) => `<button class="btn small" data-bind="${esc(n)}">Dosya seç: <span translate="no">${esc(n)}</span></button>`).join("")}
      ${sample ? '<button class="btn small" data-x="bind-sample">Örnek veriyi bağla</button>' : ""}</div>`;
    d.querySelectorAll("[data-bind]").forEach((b) => (b.onclick = () => pickFile("bindfile", b.dataset.bind)));
    const bs = d.querySelector("[data-x=bind-sample]");
    if (bs) bs.onclick = async () => { const r = await cmd("bind_sample"); if (r.ok) refresh({}); };
    box.appendChild(d);
  }
  if (ui.st && ui.st.reading_note) readingNotice(box);
  if (!ui.st || !ui.st.steps) return;
  if (ui.suggest && ui.suggest.dataset === ui.focus && ui.st.steps.length === 1) return suggestNotice(box, ui.suggest);
  if (ui.st.total_rows) {
    // Toplam satırı (dipte, bölüm sonunda ya da altındaki satırların toplamı olan üst satır): karar kullanıcının, tek tıkla adım olarak eklenir.
    const d = document.createElement("div");
    d.className = "notice warn";
    d.innerHTML = `<strong>Dosyada toplam satırı var.</strong> Veri gibi sayılırsa toplamlar iki katına çıkar.
      <div class="actions"><button class="btn small primary" data-x="drop-totals">Toplam satırını çıkar</button></div>`;
    d.querySelector("[data-x=drop-totals]").onclick = async () => {
      const r = await cmd("drop_totals", { dataset: ui.focus });
      if (r.ok) { toast("'Toplam satırını çıkar' 1. adım olarak eklendi; yeni dosyada da çalışır. Geri almak için ↶.", 6000); refresh({ upto: null }); }
    };
    box.appendChild(d);
  }
  const merged = Object.keys(ui.st.merged || {});
  if (merged.length) {
    // Birleştirilmiş hücre: değer yalnız ilk satırda gelir, gruplama eksik toplar. Tek tıkla 'Aşağı doldur' eklenir.
    const d = document.createElement("div");
    d.className = "notice warn";
    d.innerHTML = `<strong>Dosyada birleştirilmiş hücre var:</strong> <b translate="no">${esc(merged.join(", "))}</b>. <span>Altındaki satırlar boş okundu; buna göre gruplanırsa toplamlar eksik çıkar.</span>
      <div class="actions"><button class="btn small primary" data-x="fill-merged">Boşları üstteki değerle doldur</button></div>`;
    d.querySelector("[data-x=fill-merged]").onclick = async () => {
      const r = await cmd("fill_merged", { dataset: ui.focus });
      if (r.ok) { toast("'Aşağı doldur' adımı eklendi; yeni dosyada da çalışır. Geri almak için ↶.", 6000); refresh({ upto: null }); }
    };
    box.appendChild(d);
  }
  // Farklı yazılış uyarısı: kullanıcıya sorulur, sessizce düzeltilmez.
  const s = ui.st.steps.find((x) => x.enabled && Object.keys(x.variants || {}).length);
  if (!s) return;
  const cols = Object.keys(s.variants);
  const parts = cols.map((c) => {
    const g = s.variants[c][0];
    return `<b>${esc(c)}</b> sütununda ${g.forms.map((f) => `'${esc(f)}'`).join(", ")}`;
  });
  // Sonuç cümlesi adımın türüne göre: filtre gruplamaz, yazılışlardan birini kaçırır (M43).
  const where = s.index < 0 ? "Bu özet" : `${s.index + 1}. adım`;
  const effect = ["filter", "conditional"].includes(s.op)
    ? `${where} (${s.op === "filter" ? "filtre" : "koşullu sütun"}) bu yazılışları aynı değer saymaz; koşul bazı satırları kaçırabilir.`
    : ["group", "pivot"].includes(s.op) || s.index < 0 ? `${where} bunları ayrı gruplar olarak hesaplar.`
    : `${where} bunları ayrı değer olarak işler.`;
  const d = document.createElement("div");
  d.className = "notice warn";
  d.innerHTML = `<strong>Aynı değerin farklı yazılışları var.</strong> ${parts.join("; ")} ayrı değer sayılıyor. ${effect}
    <div class="actions"><button class="btn small primary" data-x="fix">Düzelt (yazımı birleştir)</button>
    <button class="btn small" data-x="ignore">Bu adım için sorma</button></div>`;
  d.querySelector("[data-x=fix]").onclick = async () => {
    const r = await cmd("fix_variants", { dataset: ui.focus, index: s.index, columns: cols });
    // Adımın gittiği yer söylenir: özetteyken adım girdi veri kümesine eklenir (M71).
    if (r.ok) {
      toast(r.merged ? `'${r.dataset}' akışındaki ${r.step}. adıma ('Yazımı birleştir') sütun eklendi. Geri almak için ↶.`
        : `'${r.dataset}' akışına ${r.step}. adım olarak 'Yazımı birleştir' eklendi. Geri almak için ↶.`, 6000);
      refresh({ upto: null });
    }
  };
  d.querySelector("[data-x=ignore]").onclick = async () => {
    const r = await cmd("ignore_variants", { dataset: ui.focus, index: s.index });
    if (r.ok) refresh({});
  };
  box.appendChild(d);
}

// Kendi dosyası yeni gelen kullanıcıya tek düğmelik ilk rapor (SHI-05). Toplam satırı, birleştirilmiş hücre ve tekrarlı
// satır için ne yapılacağı burada söylenir; ayrıca uyarı kutusu çıkmaz. "Kendim kurarım" deyince eski uyarılar gelir.
function suggestNotice(box, { dataset, s }) {
  const b = (t) => `<b translate="no">${esc(t)}</b>`;
  const li = [];
  if (s.totals) li.push("<li>Dosyadaki toplam satırı çıkarılır; yoksa toplamlar iki katına çıkar.</li>");
  if (s.merged) li.push("<li>Birleştirilmiş hücrelerin altı üstteki değerle doldurulur.</li>");
  if (s.dup) li.push(s.ids ? `<li>${s.dup} tekrarlı satır atılır.</li>`
    : `<li>${s.dup} satır birebir aynı. Kayıt numarası olmadığı için atılmaz; tekrar mı, gerçek kayıt mı, siz bakın.</li>`);
  const d = document.createElement("div");
  d.className = "notice info suggest";
  d.innerHTML = `<strong>Hazır rapor önerisi:</strong> ${s.value ? `${b(s.value)} <span>toplamı, her</span> ${b(s.by)} <span>için ayrı.</span>` : `<span>Satır sayısı, her</span> ${b(s.by)} <span>için ayrı.</span>`}
    ${li.length ? `<ul>${li.join("")}</ul>` : ""}
    <div class="actions"><button class="btn small primary" data-x="suggest-xlsx">Kur ve Excel'e aktar</button>
    <button class="btn small" data-x="suggest-show">Yalnız kur</button>
    <button class="btn small" data-x="suggest-no">Kendim kurarım</button></div>`;
  const kur = async (excel) => {
    const r = await cmd("apply_suggestion", { dataset, lang: window.SF_LANG === "en" ? "en" : "tr" });
    if (!r.ok) return;
    ui.suggest = null;
    await refresh({ focus: r.focus, upto: null });
    if (excel && r.ask) toast("Özet kuruldu. Excel'e aktarmadan önce sarı uyarıya bakın.", 8000);
    else if (excel) await ACTIONS.export();
    else toast("Özet kuruldu; adımları değiştirebilirsiniz. Geri almak için ↶.", 6000);
  };
  d.querySelector("[data-x=suggest-xlsx]").onclick = () => kur(true);
  d.querySelector("[data-x=suggest-show]").onclick = () => kur(false);
  d.querySelector("[data-x=suggest-no]").onclick = () => { ui.suggest = null; renderNotice(); };
  box.appendChild(d);
}

// ================================================================ adım formları
const NAME_MAX = 60; // veri kümesi adı (sfweb.NAME_MAX ile aynı; Excel sayfa adı zaten 31 karakter)
const DATE_HINT = "Tarih-saat alanı her zaman damgasını ayrı satır yapar; 'Gün' seçilirse günlük toplanır.";
function dateGroup(v) { return v.date_group && v.date_group !== "none" ? { date_group: v.date_group } : {}; }
// Değer alanı varsayılanı ilk sayısal sütun: 'Tarih' + 'Toplam' varsayılanla form hata veriyordu (M45).
function firstNumber() { return (form.cols.find((c) => c.type === "number") || form.cols[0])?.name; }
// "Adet" bir sütun adı da olabilir ("Toplanan Adet"); hesaplamanın satır saydığı yazılır (M45).
function aggOptions() { return { ...ui.meta.aggs, count: `${ui.meta.aggs.count} (satır sayısı)` }; }
// Excel'den kopyalanan formülün baştaki "=" işareti atılır (M80).
const isDateCol = (name) => form.cols.find((c) => c.name === name)?.type === "date";
// Vardiya günü yalnız tarih sütununda ve gün karşılaştırmasında anlamlı; sütun değişince koşulda kalmaz.
const DAY_OPS = ["eq", "ne", "gt", "ge", "lt", "le"];
const dayStartOk = (c) => isDateCol(c.column) && DAY_OPS.includes(c.op);
function cleanCond(c) { const { day_start, ...rest } = c; return day_start && dayStartOk(c) ? { ...rest, day_start } : rest; }
const bareFormula = (f) => String(f ?? "").trim().replace(/^=\s*/, "");
const unquote = (t) => (/^"(?:[^"]|"")*"$/.test(String(t ?? "")) ? String(t).slice(1, -1).replace(/""/g, '"') : String(t ?? ""));
// Birden çok koşul (VE/VEYA): masaüstündeki koşul düzenleyicisinin karşılığı (M72; demo = masaüstü).
const newCond = () => ({ column: form.cols[0]?.name, op: "eq", value: "" });
const condsOf = (p) => ({ mode: p.mode === "or" ? "or" : "and", list: (p.conditions || []).map((c) => ({ ...c })) });
const condsParams = (c) => ({ conditions: c.list.map(cleanCond), mode: c.mode });
const otherDatasets = () => ui.st.datasets.map((d) => d.name).filter((n) => n !== ui.focus);

// Her işlem: hangi alanları sorduğu + bu alanlardan motor parametresini nasıl kurduğu.
const OPS = [
  { group: "Temizle ve düzenle" },
  { op: "filter", title: "Filtre", help: "Koşulu sağlayan satırları tutar. Metinde büyük/küçük harf ve baştaki/sondaki boşluk fark etmez (Eşleştir ile aynı kural). Saatli tarih sütununda 'eşittir 03.11.2026' günün tamamını tutar; değere 'bugün' ya da 'dün' de yazabilirsiniz.",
    fields: [{ k: "conds", type: "conds", label: "Koşullar" }],
    build: (v) => condsParams(v.conds),
    load: (p) => ({ conds: condsOf(p) }) },
  { op: "drop_totals", title: "Toplam satırını çıkar", help: "Dosyanın dibindeki TOPLAM satırını çıkarır; toplam satırı yoksa veri değişmez.",
    fields: [], build: () => ({}), load: () => ({}) },
  { op: "sort", title: "Sırala",
    fields: [{ k: "column", type: "column", label: "Sütun" },
      { k: "dir", type: "select", label: "Yön", options: { asc: "Artan (A→Z, küçükten büyüğe)", desc: "Azalan (Z→A, büyükten küçüğe)" } }],
    build: (v) => ({ keys: [{ column: v.column, ascending: v.dir === "asc" }] }),
    load: (p) => ((p.keys || []).length === 1 ? { column: p.keys[0].column, dir: p.keys[0].ascending === false ? "desc" : "asc" } : null) },
  { op: "text_clean", title: "Metin temizle", help: "Baştaki/sondaki ve çift boşlukları siler; isterseniz harf biçimini değiştirir.",
    fields: [{ k: "columns", type: "columns", label: "Sütunlar", only: "text" },
      { k: "case", type: "select", label: "Harf biçimi", options: () => ui.meta.cases }],
    build: (v) => ({ columns: v.columns, case: v.case, trim: true, collapse_spaces: true }),
    load: (p) => ({ columns: p.columns || [], case: p.case }) },
  { op: "unify", title: "Yazımı birleştir", help: "'A Blok', 'A Blok ' ve 'a blok' gibi yazılışları en sık geçen yazılışta birleştirir.",
    fields: [{ k: "columns", type: "columns", label: "Sütunlar", only: "text" }],
    build: (v) => ({ columns: v.columns }), load: (p) => ({ columns: p.columns || [] }) },
  { op: "remove", title: "Sütun kaldır",
    fields: [{ k: "columns", type: "columns", label: "Kaldırılacak sütunlar" }],
    build: (v) => ({ columns: v.columns }), load: (p) => ({ columns: p.columns || [] }) },
  { op: "dedupe", title: "Tekrarları kaldır", help: "Seçilen sütunlarda aynı olan satırlardan ilkini tutar. Hiçbiri seçilmezse tüm sütunlara bakılır.",
    fields: [{ k: "columns", type: "columns", label: "Karşılaştırılacak sütunlar", optional: true }],
    build: (v) => ({ columns: v.columns, keep: "first" }),
    load: (p) => ((p.keep || "first") === "first" ? { columns: p.columns || [] } : null) },
  { op: "select", title: "Sütun seç", help: "Yalnız seçilen sütunlar kalır; diğerleri çıkarılır.",
    fields: [{ k: "columns", type: "columns", label: "Kalacak sütunlar" }],
    build: (v) => ({ columns: v.columns }), load: (p) => ({ columns: p.columns || [] }) },
  { op: "rename", title: "Yeniden adlandır", help: "Sütunlara yeni ad verir; değiştirmediğiniz adlar aynı kalır.",
    fields: [{ k: "mapping", type: "rename", label: "Yeni adlar" }],
    build: (v) => ({ mapping: Object.fromEntries(Object.entries(v.mapping || {}).map(([a, b]) => [a, String(b).trim()]).filter(([a, b]) => b && b !== a)) }),
    load: (p) => ({ mapping: { ...(p.mapping || {}) } }) },
  { op: "convert", title: "Tip dönüştür", help: "Sütunu sayıya, tam sayıya, metne ya da tarihe çevirir. 'Katı' seçilirse çevrilemeyen değer adımı durdurur.",
    fields: [{ k: "column", type: "column", label: "Sütun" },
      // Tip adları İngilizcede burada verilir: sözlükte "Tarih" → "Date" sütun adlarını da çevirirdi.
      { k: "to", type: "select", label: "Hedef tip", options: () => (window.SF_LANG === "en"
        ? { number: "Number", integer: "Whole number", text: "Text", date: "Date" } : ui.meta.type_targets) },
      { k: "strict", type: "check", label: "Katı: çevrilemeyen değer varsa dur" }],
    build: (v) => ({ column: v.column, to: v.to, strict: !!v.strict }), load: (p) => ({ column: p.column, to: p.to, strict: !!p.strict }) },
  { op: "replace", title: "Bul ve değiştir", help: "Sütunda bir metni başka bir metinle değiştirir. 'Hücrenin tamamı' seçilirse yalnız tam eşleşen hücreler değişir.",
    fields: [{ k: "column", type: "column", label: "Sütun" }, { k: "find", type: "text", label: "Bul" },
      { k: "replace", type: "text", label: "Yerine", optional: true, placeholder: "boş bırakılırsa silinir" },
      { k: "whole_cell", type: "check", label: "Yalnız hücrenin tamamı eşleşirse" }],
    build: (v) => ({ column: v.column, find: v.find, replace: v.replace ?? "", whole_cell: !!v.whole_cell }),
    load: (p) => ({ column: p.column, find: p.find, replace: p.replace ?? "", whole_cell: !!p.whole_cell }) },
  { op: "drop_empty_rows", title: "Boş satırları kaldır", help: "Seçilen sütunların hepsi boş olan satırları kaldırır. Excel'de aşağı çekilmiş formül sütunlarını seçmeyin.",
    fields: [{ k: "cols", type: "columns", label: "Boşluğu kontrol edilecek sütunlar", allDefault: true }],
    build: (v) => ({ ignore: form.cols.map((c) => c.name).filter((n) => !(v.cols || []).includes(n)) }),
    load: (p) => ({ _ignore: p.ignore || [] }) },
  { op: "fill_down", title: "Aşağı doldur", help: "Boş hücreye üstündeki (ya da altındaki) dolu değeri yazar; birleştirilmiş hücreli raporlar için.",
    fields: [{ k: "columns", type: "columns", label: "Sütunlar" },
      { k: "direction", type: "select", label: "Yön", options: { down: "Üstteki değerle (aşağı doldur)", up: "Alttaki değerle (yukarı doldur)" } }],
    build: (v) => ({ columns: v.columns, direction: v.direction }), load: (p) => ({ columns: p.columns || [], direction: p.direction || "down" }) },
  { op: "fill_empty", title: "Boşları doldur", help: "Seçilen sütunlardaki boş hücrelere sabit bir değer yazar (örn. 0).",
    fields: [{ k: "columns", type: "columns", label: "Sütunlar" }, { k: "value", type: "text", label: "Yazılacak değer", placeholder: "0" }],
    build: (v) => ({ columns: v.columns, value: v.value }), load: (p) => ({ columns: p.columns || [], value: p.value ?? "" }) },
  { op: "split", title: "Sütunlara böl", help: "Bir sütunu ayırıcıya ya da sabit karakter sayısına göre birden çok sütuna böler (örn. 'A-01-03' → Blok, Sıra, Kat).",
    fields: [{ k: "column", type: "column", label: "Sütun" },
      { k: "mode", type: "select", label: "Bölme şekli", options: { delimiter: "Ayırıcıya göre", positions: "Sabit karakter sayısına göre" } },
      { k: "delimiter", type: "text", label: "Ayırıcı", placeholder: "-  /  ;  boşluk", showIf: (v) => v.mode !== "positions" },
      { k: "max_parts", type: "number", label: "En fazla parça (0 = sınırsız)", optional: true, showIf: (v) => v.mode !== "positions" },
      { k: "positions", type: "text", label: "Karakter sayıları", placeholder: "örn. 1,2,2 → ilk 1 karakter, sonra 2, sonra 2", showIf: (v) => v.mode === "positions" },
      { k: "names", type: "text", label: "Yeni sütun adları", optional: true, placeholder: "virgülle: Blok, Sıra, Kat" },
      { k: "keep", type: "check", label: "Asıl sütunu koru" }],
    build: (v) => ({ column: v.column, mode: v.mode, delimiter: v.mode === "positions" ? "-" : (v.delimiter || "-"),
      max_parts: +v.max_parts || 0, positions: v.mode === "positions" ? String(v.positions || "").trim() : "",
      names: String(v.names || "").split(",").map((x) => x.trim()).filter(Boolean), keep: !!v.keep }),
    load: (p) => ({ column: p.column, mode: p.mode || "delimiter", delimiter: p.delimiter ?? "-", max_parts: p.max_parts || 0,
      positions: p.positions || "", names: (p.names || []).join(", "), keep: !!p.keep }) },
  { op: "unpivot", title: "Sütunları satırlara çevir", help: "Yan yana duran sütunları (örn. Ocak, Şubat, Mart) iki sütuna çevirir: ad ve değer.",
    fields: [{ k: "columns", type: "columns", label: "Satıra çevrilecek sütunlar" },
      { k: "name_column", type: "text", label: "Ad sütunu", placeholder: "Öznitelik", optional: true },
      { k: "value_column", type: "text", label: "Değer sütunu", placeholder: "Değer", optional: true },
      { k: "drop_empty", type: "check", label: "Boş değerli satırları alma" }],
    build: (v) => ({ columns: v.columns, name_column: String(v.name_column || "").trim(), value_column: String(v.value_column || "").trim(),
      drop_empty: !!v.drop_empty }),
    load: (p) => ({ columns: p.columns || [], name_column: p.name_column || "", value_column: p.value_column || "", drop_empty: !!p.drop_empty }) },
  { op: "period_filter", title: "Dönem filtresi", help: "Yalnız seçili vardiyaya ya da güne düşen satırları tutar. Masaüstünde dönem araç çubuğundan, burada formdan seçilir; aynı akış her vardiya için çalışır.",
    fields: [{ k: "column", type: "column", label: "Tarih-saat sütunu", default: () => (form.cols.find((c) => c.type === "date") || form.cols[0])?.name },
      { k: "pdate", type: "date", label: "Dönem: tarih", default: () => periodDefault().date, session: true },
      { k: "pshift", type: "select", label: "Dönem: vardiya", options: () => Object.fromEntries([["", "Tüm gün"], ...ui.meta.shifts.map((x) => [x, x])]),
        default: () => periodDefault().shift, session: true, raw: () => ui.meta.shifts },
      { k: "scope", type: "select", label: "Kapsam", options: { period: "Seçili vardiya (vardiya saatleri)", day: "Seçili günün tamamı" } },
      { k: "shift_day", type: "check", label: "Gün vardiya başlangıcında başlasın (gece vardiyası bölünmez)", showIf: (v) => v.scope === "day" },
      { k: "day_start", type: "time", label: "Gün başlangıcı", default: () => "07:00", showIf: (v) => v.scope === "day" && v.shift_day }],
    build: (v) => ({ column: v.column, scope: v.scope, ...(v.scope === "day" && v.shift_day ? { day_start: v.day_start || "07:00" } : {}) }),
    load: (p) => ({ column: p.column, scope: p.scope || "period", shift_day: !!p.day_start, day_start: p.day_start || "07:00" }) },
  { group: "Hesapla" },
  { op: "calc", title: "Hesaplanan sütun", help: "Excel'e benzer formül: [Sütun] başvurusu; fonksiyonun bağımsız değişkenleri ; ile ayrılır (virgül ondalıktır). Türkçe (YUVARLA, EĞER) ve İngilizce (ROUND, IF) Excel adları çalışır. Örn. YUVARLA([Toplanan Adet] / [Süre (dk)] * 60; 1)",
    fields: [{ k: "name", type: "text", label: "Yeni sütunun adı" }, { k: "formula", type: "formula", label: "Formül" },
      { k: "replace", type: "check", label: "Aynı adlı sütun varsa üzerine yaz" }],
    build: (v) => ({ name: v.name, formula: bareFormula(v.formula), replace: !!v.replace }),
    load: (p) => ({ name: p.name, formula: p.formula, replace: !!p.replace }) },
  { op: "conditional", title: "Koşullu sütun (EĞER)",
    fields: [{ k: "name", type: "text", label: "Yeni sütunun adı" }, { k: "conds", type: "conds", label: "Koşullar" },
      { k: "then", type: "text", label: "Koşul doğruysa", placeholder: 'Metin, sayı veya formül: "Hedefte"' },
      { k: "else", type: "text", label: "Değilse", placeholder: '"Hedef altı"', optional: true },
      { k: "replace", type: "check", label: "Aynı adlı sütun varsa üzerine yaz" }],
    build: (v) => ({ name: v.name, ...condsParams(v.conds), then: quoteText(v.then), else: quoteText(v.else), replace: !!v.replace }),
    load: (p) => ({ name: p.name, conds: condsOf(p), then: unquote(p.then), else: unquote(p.else), replace: !!p.replace }) },
  { op: "rules", title: "Kural tablosu", help: "Kurallar yukarıdan aşağı denenir; satıra ilk uyan kuralın değeri yazılır. Hiçbiri uymazsa varsayılan değer. Değer metin, sayı ya da formül olabilir.",
    fields: [{ k: "name", type: "text", label: "Yeni sütunun adı" }, { k: "rules", type: "rules", label: "Kurallar" },
      { k: "default", type: "text", label: "Hiçbiri uymazsa", optional: true, placeholder: '"Diğer"' },
      { k: "replace", type: "check", label: "Aynı adlı sütun varsa üzerine yaz" }],
    build: (v) => ({ name: v.name, rules: v.rules.map((r) => ({ ...condsParams(r.conds), value: quoteText(r.value) })),
      default: quoteText(v.default), replace: !!v.replace }),
    load: (p) => ({ name: p.name, rules: (p.rules || []).map((r) => ({ conds: condsOf(r), value: unquote(r.value) })),
      default: unquote(p.default), replace: !!p.replace }) },
  { op: "excel_formula", title: "Excel'de hesaplanacak sütun", help: "Formül Excel çıktısına formül olarak yazılır (burada kaynaktaki değer görünür). Harfler bu tablonun düzenine göre: A = 1. sütun, veri 2. satırdan başlar. Örn. =C2/D2*60",
    fields: [{ k: "name", type: "text", label: "Sütunun adı" }, { k: "excel", type: "excelformula", label: "Excel formülü" }],
    build: (v) => ({ name: v.name, template: v._template, excel: String(v.excel || "").trim() }),
    prepare: async (v) => {
      const r = await cmd("excel_template", { dataset: ui.focus, upto: form.edit ? form.edit.index - 1 : ui.upto, formula: v.excel }, { quiet: true });
      if (!r.ok) return r.error;
      v._template = r.template;
      return null;
    },
    load: (p) => ({ name: p.name, excel: p.excel || "" }) },
  { group: "Eşleştir ve kontrol et" },
  { op: "lookup", title: "Eşleştir (DÜŞEYARA)", help: "Başka bir tablodan sütun getirir. Satır sayısı değişmez; bulunamayanlar uyarı olarak gösterilir. Anahtarda büyük/küçük harf ve baştaki/sondaki boşluk fark etmez (Filtre ile aynı kural).",
    fields: [{ k: "table", type: "dataset", label: "Arama tablosu" },
      { k: "key", type: "column", label: "Bu tablodaki anahtar" },
      { k: "key2", type: "tcolumn", label: "Arama tablosundaki anahtar" },
      { k: "bring", type: "tcolumns", label: "Getirilecek sütunlar" },
      { k: "missing", type: "text", label: "Bulunamazsa yazılacak", optional: true, placeholder: "boş bırakılabilir" },
      { k: "replace", type: "check", label: "Aynı adlı sütun varsa üzerine yaz" }],
    build: (v) => ({ table: v.table, keys: [[v.key, v.key2]], columns: v.bring.map((c) => ({ column: c, as: c })),
      if_missing: v.missing, on_duplicate: "first", replace: !!v.replace }),
    load: (p) => ((p.keys || []).length === 1 && (p.columns || []).every((c) => !c.as || c.as === c.column)
      ? { table: p.table, key: p.keys[0][0], key2: p.keys[0][1], bring: p.columns.map((c) => c.column), missing: p.if_missing ?? "",
        replace: !!p.replace } : null) },
  { op: "validate", title: "Doğrula", help: "Veriyi değiştirmez. 'Durdur' seçilirse kural sağlanmadığında Excel çıktısı üretilmez.",
    fields: [{ k: "check", type: "select", label: "Kontrol", options: () => ({
        not_empty: ui.meta.checks.not_empty, unique: ui.meta.checks.unique, range: ui.meta.checks.range, formula: ui.meta.checks.formula }) },
      { k: "column", type: "column", label: "Sütun", showIf: (v) => v.check !== "formula" },
      { k: "min", type: "text", label: "En az", optional: true, showIf: (v) => v.check === "range" },
      { k: "max", type: "text", label: "En çok", optional: true, showIf: (v) => v.check === "range" },
      { k: "formula", type: "formula", label: "Her satırda doğru olması gereken formül", showIf: (v) => v.check === "formula" },
      { k: "on_fail", type: "select", label: "Sağlanmazsa", options: { warn: "Uyar, devam et", stop: "Raporu durdur" } }],
    build: (v) => ({ checks: [{ check: v.check, column: v.check === "formula" ? undefined : v.column, min: v.min, max: v.max,
      formula: v.check === "formula" ? bareFormula(v.formula) : v.formula, on_fail: v.on_fail }] }),
    load: (p) => ((p.checks || []).length === 1 && ["not_empty", "unique", "range", "formula"].includes(p.checks[0].check)
      ? { ...p.checks[0], on_fail: p.checks[0].on_fail || "warn" } : null) },
  { group: "Özetle (yeni veri kümesi)" },
  { op: "group", title: "Grupla", derived: true, help: "Seçilen sütunlara göre gruplar ve toplam/adet/ortalama hesaplar. Değerler yazıldığı gibi gruplanır; farklı yazılışlar uyarıyla gösterilir.",
    fields: [{ k: "dname", type: "text", label: "Yeni veri kümesinin adı", max: NAME_MAX, default: () => `${ui.focus} grup` },
      { k: "by", type: "columns", label: "Gruplanacak sütunlar" },
      // Birden çok hesaplama (Toplam Adet, Ort. Adet/Saat, Hatalı…) ve sonuç adı: örnek özet arayüzden kurulabilsin (M28).
      { k: "aggs", type: "aggs", label: "Hesaplamalar" },
      { k: "date_group", type: "select", label: "Tarih sütununu grupla", options: () => ui.meta.date_groups, hintText: DATE_HINT }],
    build: (v) => ({ by: v.by, values: v.aggs.map((a) => ({ column: a.column, func: a.func, ...(a.name.trim() ? { name: a.name.trim() } : {}) })),
      ...dateGroup(v) }) },
  { op: "pivot", title: "Pivot", derived: true, help: "Excel pivot tablosu gibi: satır alanı × sütun alanı, genel toplamlarla.",
    fields: [{ k: "dname", type: "text", label: "Yeni veri kümesinin adı", max: NAME_MAX, default: () => `${ui.focus} pivot` },
      { k: "rows", type: "column", label: "Satır alanı" },
      { k: "cols", type: "column", label: "Sütun alanı", optional: true, blank: "(yok)" },
      { k: "vcol", type: "column", label: "Değer alanı", default: firstNumber },
      { k: "func", type: "select", label: "Hesaplama", options: aggOptions },
      // Tarih alanı gün/hafta/ay olarak gruplanır; önceden her zaman damgası ayrı satırdı (M20).
      { k: "date_group", type: "select", label: "Tarih alanını grupla", options: () => ui.meta.date_groups, hintText: DATE_HINT }],
    build: (v) => ({ rows: [v.rows], columns: v.cols ? [v.cols] : [], values: [{ column: v.vcol, func: v.func }], totals: true,
      ...dateGroup(v) }) },
  { op: "copy", title: "Kopya", derived: true, help: "Veri kümesinin bu hâlinin kopyasını yeni bir veri kümesi olarak açar; asıl veri kümesi değişmez (masaüstünde 'Kopyala').",
    fields: [{ k: "dname", type: "text", label: "Yeni veri kümesinin adı", max: NAME_MAX, default: () => `${ui.focus} ${(window.SF_LANG === "en" ? "copy" : "kopya")}` }],
    build: () => ({}) },
  { group: "Tabloları birleştir (yeni veri kümesi)" },
  { op: "join", title: "Birleştir", derived: true, help: "İki tabloyu anahtar sütunlara göre yan yana birleştirir (SQL JOIN). Satır sayısı birleştirme türüne göre değişebilir; tek sütun getirmek için Eşleştir yeterlidir.",
    fields: [{ k: "dname", type: "text", label: "Yeni veri kümesinin adı", max: NAME_MAX, default: () => `${ui.focus} ${(window.SF_LANG === "en" ? "joined" : "birleşik")}` },
      { k: "table", type: "dataset", label: "Sağdaki tablo" },
      { k: "how", type: "select", label: "Birleştirme türü", options: () => ui.meta.join_types },
      { k: "keys", type: "keys", label: "Anahtar sütunlar" },
      { k: "match", type: "check", label: "Sonuca 'Eşleşme Durumu' sütunu ekle" }],
    inputs: (v) => [ui.focus, v.table],
    build: (v) => ({ how: v.how, left_keys: v.keys.map((k) => k[0]), right_keys: v.keys.map((k) => k[1]), right_label: v.table,
      add_match_column: !!v.match }) },
  { op: "append", title: "Alt alta ekle", derived: true, help: "Aynı düzendeki tabloları alt alta ekler (örn. iki vardiyanın raporu). Bir tabloda olmayan sütun boş kalır.",
    fields: [{ k: "dname", type: "text", label: "Yeni veri kümesinin adı", max: NAME_MAX, default: () => `${ui.focus} ${(window.SF_LANG === "en" ? "appended" : "birleşik liste")}` },
      { k: "others", type: "datasets", label: "Altına eklenecek tablolar" },
      { k: "source_column", type: "text", label: "Kaynağı yazan sütun", optional: true, placeholder: "örn. Kaynak (boşsa eklenmez)" }],
    inputs: (v) => [ui.focus, ...v.others],
    build: (v) => ({ labels: [ui.focus, ...v.others], source_column: String(v.source_column || "").trim() }) },
];

// Dönem filtresinin varsayılan dönemi: seçili dönem varsa o, yoksa örnek verinin günü (ya da bugün) ve ilk vardiya.
function periodDefault() {
  const c = ui.st.period_ctx;
  if (c) return { date: c.date, shift: c.shift === "Tüm gün" ? "" : c.shift };
  const m = /(\d{2})\.(\d{2})\.(\d{4})/.exec(ui.st.sample_day || "");
  const d = m ? `${m[3]}-${m[2]}-${m[1]}` : yerelGun();
  return { date: d, shift: ui.meta.shifts[0] || "" };
}

function quoteText(t) {
  t = (t ?? "").trim();
  if (!t) return "";
  if (/^".*"$/.test(t) || /[\[\]();]/.test(t) || /^-?\d+([.,]\d+)?$/.test(t)) return t;
  return `"${t.replace(/"/g, '""')}"`;
}

function buildMenu() {
  const m = $("#add-menu");
  m.innerHTML = OPS.map((o, i) => o.group ? `<h5>${esc(o.group)}</h5>`
    : `<button type="button" data-i="${i}">${esc(o.title)}${o.help ? `<small>${esc(firstSentence(o.help))}</small>` : ""}</button>`).join("");
  m.querySelectorAll("button").forEach((b) => (b.onclick = () => { m.hidden = true; openForm(OPS[+b.dataset.i], $("[data-act=add-menu]")); }));
}

// "+ Adım ekle" menüsü yukarı açılır; üstte yer yoksa aşağı açılır, ikisine de sığmazsa kendi içinde kayar.
// Önceden 1366x800'de menünün üstü −265 px'e taşıyor, Filtre ve Sırala ekran dışında kalıyordu (M35).
function placeMenu(m) {
  const btn = $("[data-act=add-menu]").getBoundingClientRect();
  const gap = 8;
  m.style.maxHeight = "";
  m.classList.remove("down");
  const above = btn.top - gap;
  const below = window.innerHeight - btn.bottom - gap;
  const need = m.scrollHeight;
  if (need > above && below > above) m.classList.add("down");
  m.style.maxHeight = Math.max(120, Math.min(need, m.classList.contains("down") ? below : above)) + "px";
}

function toggleMenu(open) {
  const m = $("#add-menu");
  const b = $("[data-act=add-menu]");
  m.hidden = !open;
  b.setAttribute("aria-expanded", open ? "true" : "false");
  if (open) { placeMenu(m); m.querySelector("button")?.focus(); }
}

let form = null; // {def, cols, tcols, values}

// edit: { index, values } — var olan adımı düzenler (M32): form adımın girdisindeki sütunlarla, kayıtlı değerlerle açılır.
async function openForm(def, opener, edit = null) {
  const res = await cmd("columns", { dataset: ui.focus, upto: edit ? edit.index - 1 : ui.upto });
  if (!res.ok) return;
  form = { def, cols: res.columns, tcols: [], values: edit ? { ...edit.values } : {}, opener: opener || document.activeElement,
    edit, keepLookup: !!edit };
  for (const f of def.fields) {
    if (f.default && form.values[f.k] === undefined) form.values[f.k] = f.default();
  }
  $("#modal-title").textContent = edit ? `${def.title} — ${edit.index + 1}. adımı düzenle`
    : def.title + (ui.upto != null && ui.st.steps && ui.upto < ui.st.steps.length - 2
      ? ` — ${ui.upto < 0 ? "başa" : ui.upto + 1 + ". adımın arkasına"} eklenecek` : "");
  $("#modal-help").textContent = def.help || "";
  $("#modal-form button[type=submit]").textContent = edit ? "Kaydet" : def.derived ? "Oluştur" : "Ekle";
  $("#modal-error").hidden = true;
  await renderForm();
  $("#modal").hidden = false;
  $("#toast").hidden = true;
  const first = $("#modal-body input, #modal-body select, #modal-body textarea");
  if (first) first.focus();
}

// raw: çevrilmeyecek seçenekler (vardiya adları gibi kullanıcı verisi).
function opts(map, sel, raw = []) {
  return Object.entries(map).map(([k, v]) => `<option value="${esc(k)}"${raw.includes(k) ? ' translate="no"' : ""}${k === sel ? " selected" : ""}>${esc(v)}</option>`).join("");
}
function colOpts(cols, sel, blank) {
  return (blank !== undefined ? `<option value="">${esc(blank)}</option>` : "") +
    cols.map((c) => `<option translate="no"${c.name === sel ? " selected" : ""}>${esc(c.name)}</option>`).join("");
}

function colLetter(i) { let t = ""; while (i) { const r = (i - 1) % 26; t = String.fromCharCode(65 + r) + t; i = Math.floor((i - 1) / 26); } return t; }

// Koşul satırları (sütun · işlem · değer), birden çoksa VE/VEYA seçimi; vardiya günü seçeneği tarih sütununda.
function condsHtml(c, path) {
  const opsMap = Object.fromEntries(Object.entries(ui.meta.conditions).filter(([k]) => k !== "in_list"));
  const rows = c.list.map((x, i) => {
    const noVal = ui.meta.no_value.includes(x.op);
    return `<div class="row cond-row">
      <select data-cs="${path}" data-ci="${i}" data-part="column" aria-label="Sütun ${i + 1}">${colOpts(form.cols, x.column)}</select>
      <select data-cs="${path}" data-ci="${i}" data-part="op" aria-label="Koşul ${i + 1}">${opts(opsMap, x.op)}</select>
      ${noVal ? "" : `<input type="text" data-cs="${path}" data-ci="${i}" data-part="value" aria-label="Değer ${i + 1}" value="${esc(x.value ?? "")}" placeholder="${isDateCol(x.column) ? "31.12.2026, bugün ya da dün" : "değer"}">`}
      ${c.list.length > 1 ? `<button type="button" class="link-btn" data-cs-del="${path}" data-ci="${i}" aria-label="${i + 1}. koşulu kaldır" title="Kaldır">✕</button>` : ""}
    </div>${dayStartOk(x) ? `<div class="row day-start"><label><input type="checkbox" data-cs-day="${path}" data-ci="${i}"${x.day_start ? " checked" : ""}> Vardiya gününe göre (gece vardiyası bölünmez)</label>
      ${x.day_start ? `<label>Gün başlangıcı <input type="time" data-cs-time="${path}" data-ci="${i}" value="${esc(x.day_start)}"></label>` : ""}</div>` : ""}`;
  }).join("");
  const mode = c.list.length > 1 ? `<label class="small">Satır tutulsun: <select data-cs-mode="${path}" aria-label="Koşulların birleşimi">${opts({ and: "Tüm koşullar sağlanırsa (VE)", or: "Koşullardan biri sağlanırsa (VEYA)" }, c.mode)}</select></label>` : "";
  return rows + mode + `<button type="button" class="btn small" data-cs-add="${path}">+ Koşul ekle</button>`;
}

async function renderForm() {
  const { def, cols, values } = form;
  // Arama tablosunun sütunları (DÜŞEYARA formu)
  const tf = def.fields.find((f) => f.type === "dataset");
  if (tf) {
    const others = ui.st.datasets.map((d) => d.name).filter((n) => n !== ui.focus);
    if (!values[tf.k] || !others.includes(values[tf.k])) values[tf.k] = others[0];
    if (values[tf.k] && form.tname !== values[tf.k]) {
      const r = await cmd("columns", { dataset: values[tf.k] });
      form.tcols = r.ok ? r.columns : [];
      form.tname = values[tf.k];
      // Anahtar varsayılanı iki tabloda aynı adlı sütun (ör. Personel ID); ilk sütun (Tarih) değil (M27).
      const inT = (n) => form.tcols.some((c) => c.name === n);
      const common = cols.find((c) => inT(c.name))?.name;
      if (form.keepLookup) form.keepLookup = false; // düzenleme: kayıtlı anahtarlar ve sütunlar kalır
      else if (def.op === "join") {
        values.keys = [[common || cols[0]?.name, common || form.tcols[0]?.name]];
      } else {
        if (!values.key || !inT(values.key)) values.key = common || values.key || cols[0]?.name;
        values.key2 = inT(values.key) ? values.key : form.tcols[0]?.name;
        values.bring = [];
      }
    }
  }
  const html = [];
  for (const f of def.fields) {
    if (f.showIf && !f.showIf(values)) continue;
    const id = "f_" + f.k;
    const lab = f.label ? `<label for="${id}">${esc(f.label)}${f.optional ? ' <span class="muted">(isteğe bağlı)</span>' : ""}</label>` : "";
    const v = values[f.k];
    if (f.type === "text") {
      html.push(`<div class="field">${lab}<input type="text" id="${id}" data-k="${f.k}" value="${esc(v ?? "")}" placeholder="${esc(f.placeholder || "")}"${f.max ? ` maxlength="${f.max}"` : ""}></div>`);
    } else if (f.type === "check") {
      html.push(`<div class="field"><label class="check"><input type="checkbox" id="${id}" data-check="${f.k}"${v ? " checked" : ""}> ${esc(f.label)}</label></div>`);
    } else if (f.type === "formula") {
      html.push(`<div class="field">${lab}<textarea id="${id}" data-k="${f.k}" spellcheck="false">${esc(v ?? "")}</textarea>
        <div class="chips" translate="no">${cols.map((c) => `<button type="button" class="chip" data-ins="${esc(c.name)}">${esc(c.name)}</button>`).join("")}</div>
        <div class="hint">Sütun adına tıklayınca formüle eklenir. Fonksiyonlar: YUVARLA, EĞER, VE, YADA, EĞERHATA, SOLDAN, BİRLEŞTİR, YIL, AY, GÜN… İngilizce adlar (ROUND, IF, AND, OR) da çalışır. Yüzde Excel'deki gibi: 10% = 0,1.</div></div>`);
    } else if (f.type === "select") {
      const map = typeof f.options === "function" ? f.options() : f.options;
      if (v === undefined) values[f.k] = Object.keys(map)[0];
      html.push(`<div class="field">${lab}<select id="${id}" data-k="${f.k}">${opts(map, values[f.k], f.raw ? f.raw() : [])}</select>${
        f.hintText ? `<div class="hint">${esc(f.hintText)}</div>` : ""}</div>`);
    } else if (f.type === "aggs") {
      const rows = values[f.k] || (values[f.k] = [{ column: firstNumber(), func: "sum", name: "" }]);
      html.push(`<div class="field"><span class="flabel">${esc(f.label)}</span>${rows.map((r, i) => `<div class="row agg-row">
          <select data-agg="${i}" data-part="column" aria-label="Hesaplanacak sütun ${i + 1}">${colOpts(cols, r.column)}</select>
          <select data-agg="${i}" data-part="func" aria-label="Hesaplama ${i + 1}">${opts(aggOptions(), r.func)}</select>
          <input type="text" data-agg="${i}" data-part="name" aria-label="Sonuç sütununun adı ${i + 1}" placeholder="sonuç adı (isteğe bağlı)" value="${esc(r.name || "")}">
          ${rows.length > 1 ? `<button type="button" class="link-btn" data-agg-del="${i}" aria-label="${i + 1}. hesaplamayı kaldır" title="Kaldır">✕</button>` : ""}
        </div>`).join("")}
        <button type="button" class="btn small" data-agg-add="${f.k}">+ Hesaplama ekle</button></div>`);
    } else if (f.type === "column" || f.type === "tcolumn") {
      const list = f.type === "tcolumn" ? form.tcols : cols;
      if (v === undefined && f.blank === undefined) values[f.k] = list[0]?.name;
      html.push(`<div class="field">${lab}<select id="${id}" data-k="${f.k}">${colOpts(list, values[f.k], f.blank)}</select></div>`);
    } else if (f.type === "columns" || f.type === "tcolumns") {
      const list = (f.type === "tcolumns" ? form.tcols.filter((c) => c.name !== values.key2) : cols)
        .filter((c) => !f.only || c.type === f.only);
      if (values[f.k] === undefined && f.allDefault) values[f.k] = list.map((c) => c.name).filter((n) => !(values._ignore || []).includes(n));
      const sel = new Set(values[f.k] || []);
      html.push(`<div class="field"><span class="flabel">${esc(f.label)}${f.optional ? ' <span class="muted">(isteğe bağlı)</span>' : ""}</span>
        <div class="checks">${list.map((c) => `<label translate="no"><input type="checkbox" data-multi="${f.k}" value="${esc(c.name)}"${sel.has(c.name) ? " checked" : ""}>${esc(c.name)}</label>`).join("") || '<span class="muted small">Uygun sütun yok.</span>'}</div></div>`);
    } else if (f.type === "dataset") {
      const others = ui.st.datasets.map((d) => d.name).filter((n) => n !== ui.focus);
      html.push(`<div class="field">${lab}<select id="${id}" data-k="${f.k}" data-rerender="1">${others.map((n) => `<option translate="no"${n === v ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>
        ${others.length ? "" : '<div class="hint">Eşleştirme için önce ikinci bir tablo ekleyin.</div>'}</div>`);
    } else if (f.type === "number" || f.type === "date" || f.type === "time") {
      if (v === undefined && f.type === "number") values[f.k] = 0;
      html.push(`<div class="field">${lab}<input type="${f.type}" id="${id}" data-k="${f.k}" value="${esc(values[f.k] ?? "")}"${f.type === "number" ? ' min="0" step="1"' : ""}></div>`);
    } else if (f.type === "excelformula") {
      const letters = cols.map((c, i) => `${colLetter(i + 1)} = ${c.name}`).join(" · ");
      html.push(`<div class="field">${lab}<textarea id="${id}" data-k="${f.k}" spellcheck="false" placeholder="=C2/D2*60">${esc(v ?? "")}</textarea>
        <div class="hint">Bu tablonun Excel düzeni: <span translate="no">${esc(letters)}</span>. Veri 2. satırdan başlar.</div></div>`);
    } else if (f.type === "conds") {
      const c = values[f.k] || (values[f.k] = { mode: "and", list: [newCond()] });
      if (!c.list.length) c.list.push(newCond());
      html.push(`<div class="field"><span class="flabel">${esc(f.label || "Koşullar")}</span>${condsHtml(c, f.k)}</div>`);
    } else if (f.type === "rules") {
      const rules = values[f.k] || (values[f.k] = [{ conds: { mode: "and", list: [newCond()] }, value: "" }]);
      html.push(`<div class="field"><span class="flabel">${esc(f.label)}</span>${rules.map((r, i) => `<fieldset class="rule">
          <legend>${i + 1}. kural</legend>${condsHtml(r.conds, `${f.k}.${i}`)}
          <label class="small">Uyarsa yazılacak <input type="text" data-rule="${i}" aria-label="${i + 1}. kuralın değeri" value="${esc(r.value ?? "")}" placeholder='"Yüksek", 1 ya da formül'></label>
          ${rules.length > 1 ? `<button type="button" class="link-btn" data-rule-del="${i}" aria-label="${i + 1}. kuralı kaldır" title="Kaldır">✕</button>` : ""}
        </fieldset>`).join("")}
        <button type="button" class="btn small" data-rule-add="${f.k}">+ Kural ekle</button></div>`);
    } else if (f.type === "rename") {
      const m = values[f.k] || (values[f.k] = {});
      html.push(`<div class="field"><span class="flabel">${esc(f.label)}</span><div class="rename">${cols.map((c, i) => `<div class="row">
          <span class="muted" translate="no">${esc(c.name)}</span><span aria-hidden="true">→</span>
          <input type="text" data-ren="${esc(c.name)}" aria-label="'${esc(c.name)}' için yeni ad" value="${esc(m[c.name] ?? c.name)}"></div>`).join("")}</div></div>`);
    } else if (f.type === "keys") {
      const keys = values[f.k] || (values[f.k] = [[cols[0]?.name, form.tcols[0]?.name]]);
      html.push(`<div class="field"><span class="flabel">${esc(f.label)}</span>${keys.map((k, i) => `<div class="row">
          <select data-key="${i}" data-side="0" aria-label="Bu tablodaki anahtar ${i + 1}">${colOpts(cols, k[0])}</select>
          <span aria-hidden="true">=</span>
          <select data-key="${i}" data-side="1" aria-label="Sağdaki tablodaki anahtar ${i + 1}">${colOpts(form.tcols, k[1])}</select>
          ${keys.length > 1 ? `<button type="button" class="link-btn" data-key-del="${i}" aria-label="${i + 1}. anahtarı kaldır" title="Kaldır">✕</button>` : ""}</div>`).join("")}
        <button type="button" class="btn small" data-key-add="${f.k}">+ Anahtar ekle</button></div>`);
    } else if (f.type === "datasets") {
      const others = otherDatasets();
      const sel = new Set(values[f.k] || []);
      html.push(`<div class="field"><span class="flabel">${esc(f.label)}</span><div class="checks">${others.map((n) => `<label translate="no"><input type="checkbox" data-multi="${f.k}" value="${esc(n)}"${sel.has(n) ? " checked" : ""}>${esc(n)}</label>`).join("")
        || '<span class="muted small">Önce ikinci bir tablo ekleyin.</span>'}</div></div>`);
    } else if (f.type === "cond") {
      const c = values[f.k] || (values[f.k] = { column: cols[0]?.name, op: "eq", value: "" });
      const noVal = ui.meta.no_value.includes(c.op);
      html.push(`<div class="field"><span class="flabel">${esc(f.label || "Koşul")}</span><div class="row">
        <select data-cond="${f.k}" data-part="column" aria-label="Sütun">${colOpts(cols, c.column)}</select>
        <select data-cond="${f.k}" data-part="op" aria-label="Koşul">${opts(Object.fromEntries(Object.entries(ui.meta.conditions).filter(([k]) => k !== "in_list")), c.op)}</select>
        ${noVal ? "" : `<input type="text" data-cond="${f.k}" data-part="value" aria-label="Değer" value="${esc(c.value ?? "")}" placeholder="${isDateCol(c.column) ? "31.12.2026, bugün ya da dün" : "değer"}">`}</div>
        ${dayStartOk(c) ? `<div class="row day-start"><label><input type="checkbox" data-daystart="${f.k}"${c.day_start ? " checked" : ""}> Vardiya gününe göre (gece vardiyası bölünmez)</label>
          ${c.day_start ? `<label>Gün başlangıcı <input type="time" data-daytime="${f.k}" value="${esc(c.day_start)}"></label>` : ""}</div>` : ""}</div>`);
    }
  }
  const body = $("#modal-body");
  body.innerHTML = html.join("");
  body.querySelectorAll("[data-k]").forEach((el) => {
    el.oninput = el.onchange = () => {
      values[el.dataset.k] = el.value;
      if (el.tagName === "SELECT") renderForm();
    };
  });
  body.querySelectorAll("[data-check]").forEach((el) => (el.onchange = () => { values[el.dataset.check] = el.checked; }));
  body.querySelectorAll("[data-multi]").forEach((el) => (el.onchange = () => {
    values[el.dataset.multi] = [...body.querySelectorAll(`[data-multi="${el.dataset.multi}"]:checked`)].map((x) => x.value);
  }));
  body.querySelectorAll("[data-cond]").forEach((el) => {
    el.oninput = el.onchange = () => {
      values[el.dataset.cond][el.dataset.part] = el.value;
      if (el.dataset.part !== "value") renderForm();
    };
  });
  body.querySelectorAll("[data-daystart]").forEach((el) => (el.onchange = () => {
    values[el.dataset.daystart].day_start = el.checked ? "07:00" : undefined;
    renderForm();
  }));
  body.querySelectorAll("[data-daytime]").forEach((el) => (el.onchange = () => { values[el.dataset.daytime].day_start = el.value || "07:00"; }));
  body.querySelectorAll("[data-agg]").forEach((el) => (el.oninput = el.onchange = () => {
    values.aggs[+el.dataset.agg][el.dataset.part] = el.value;
  }));
  body.querySelectorAll("[data-agg-add]").forEach((b) => (b.onclick = () => {
    values.aggs.push({ column: firstNumber(), func: "sum", name: "" });
    renderForm().then(() => body.querySelector(`[data-agg="${values.aggs.length - 1}"]`)?.focus());
  }));
  body.querySelectorAll("[data-agg-del]").forEach((b) => (b.onclick = () => {
    values.aggs.splice(+b.dataset.aggDel, 1);
    renderForm().then(() => body.querySelector("[data-agg-add]")?.focus());
  }));
  // Çok koşul (conds) ve kural tablosu: yol "k" ya da "k.kuralNo".
  const condsAt = (path) => { const [k, r] = path.split("."); return r === undefined ? values[k] : values[k][+r].conds; };
  body.querySelectorAll("[data-cs]").forEach((el) => (el.oninput = el.onchange = () => {
    const c = condsAt(el.dataset.cs).list[+el.dataset.ci];
    c[el.dataset.part] = el.value;
    if (el.dataset.part !== "value") renderForm();
  }));
  body.querySelectorAll("[data-cs-day]").forEach((el) => (el.onchange = () => {
    condsAt(el.dataset.csDay).list[+el.dataset.ci].day_start = el.checked ? "07:00" : undefined; renderForm();
  }));
  body.querySelectorAll("[data-cs-time]").forEach((el) => (el.onchange = () => {
    condsAt(el.dataset.csTime).list[+el.dataset.ci].day_start = el.value || "07:00";
  }));
  body.querySelectorAll("[data-cs-mode]").forEach((el) => (el.onchange = () => { condsAt(el.dataset.csMode).mode = el.value; }));
  body.querySelectorAll("[data-cs-add]").forEach((b) => (b.onclick = () => {
    const c = condsAt(b.dataset.csAdd); c.list.push(newCond());
    renderForm().then(() => body.querySelector(`[data-cs="${b.dataset.csAdd}"][data-ci="${c.list.length - 1}"]`)?.focus());
  }));
  body.querySelectorAll("[data-cs-del]").forEach((b) => (b.onclick = () => {
    condsAt(b.dataset.csDel).list.splice(+b.dataset.ci, 1);
    renderForm().then(() => body.querySelector(`[data-cs-add="${b.dataset.csDel}"]`)?.focus());
  }));
  body.querySelectorAll("[data-rule]").forEach((el) => (el.oninput = () => { values.rules[+el.dataset.rule].value = el.value; }));
  body.querySelectorAll("[data-rule-add]").forEach((b) => (b.onclick = () => {
    values.rules.push({ conds: { mode: "and", list: [newCond()] }, value: "" });
    renderForm().then(() => body.querySelector(`[data-cs="rules.${values.rules.length - 1}"]`)?.focus());
  }));
  body.querySelectorAll("[data-rule-del]").forEach((b) => (b.onclick = () => {
    values.rules.splice(+b.dataset.ruleDel, 1);
    renderForm().then(() => body.querySelector("[data-rule-add]")?.focus());
  }));
  body.querySelectorAll("[data-ren]").forEach((el) => (el.oninput = () => { values.mapping[el.dataset.ren] = el.value; }));
  body.querySelectorAll("[data-key]").forEach((el) => (el.onchange = () => { values.keys[+el.dataset.key][+el.dataset.side] = el.value; }));
  body.querySelectorAll("[data-key-add]").forEach((b) => (b.onclick = () => {
    values.keys.push([cols[0]?.name, form.tcols[0]?.name]);
    renderForm().then(() => body.querySelector(`[data-key="${values.keys.length - 1}"]`)?.focus());
  }));
  body.querySelectorAll("[data-key-del]").forEach((b) => (b.onclick = () => {
    values.keys.splice(+b.dataset.keyDel, 1);
    renderForm().then(() => body.querySelector("[data-key-add]")?.focus());
  }));
  body.querySelectorAll("[data-ins]").forEach((b) => (b.onclick = () => {
    const ta = b.closest(".field").querySelector("textarea");
    const ins = `[${b.dataset.ins}]`;
    const s = ta.selectionStart ?? ta.value.length, e = ta.selectionEnd ?? s;
    ta.value = ta.value.slice(0, s) + ins + ta.value.slice(e);
    values[ta.dataset.k] = ta.value;
    ta.focus();
    ta.selectionStart = ta.selectionEnd = s + ins.length;
  }));
}

const condsMissing = (c) => c.list.some((x) => !ui.meta.no_value.includes(x.op) && String(x.value ?? "").trim() === "");

function formProblem() {
  const { def, values } = form;
  for (const f of def.fields) {
    if (f.optional || f.type === "check" || (f.showIf && !f.showIf(values))) continue;
    const v = values[f.k];
    if (f.type === "columns" || f.type === "tcolumns") { if (!v || !v.length) return `'${f.label}' için en az bir sütun seçin.`; }
    else if (f.type === "aggs") { if (!v || !v.length || v.some((a) => !a.column)) return "Her hesaplama için bir sütun seçin."; }
    else if (f.type === "cond") { if (!ui.meta.no_value.includes(v.op) && String(v.value ?? "").trim() === "") return "Koşul için bir değer yazın."; }
    else if (f.type === "conds") { if (condsMissing(v)) return "Her koşul için bir değer yazın."; }
    else if (f.type === "rules") {
      const i = v.findIndex((r) => condsMissing(r.conds));
      if (i >= 0) return `${i + 1}. kuralda her koşul için bir değer yazın.`;
    }
    else if (f.type === "rename") { if (!Object.entries(v || {}).some(([a, b]) => String(b).trim() && String(b).trim() !== a)) return "Hiçbir ad değiştirilmedi."; }
    else if (f.type === "keys") { if (!v || !v.length || v.some((k) => !k[0] || !k[1])) return "Her anahtar için iki sütun seçin."; }
    else if (f.type === "datasets") { if (!v || !v.length) return `'${f.label}' için en az bir tablo seçin.`; }
    else if (v === undefined || v === null || String(v).trim() === "") return `'${f.label}' alanını doldurun.`;
  }
  return null;
}

async function submitForm(e) {
  e.preventDefault();
  const problem = formProblem();
  const errBox = $("#modal-error");
  if (problem) { errBox.textContent = problem; errBox.hidden = false; return; }
  const { def, values } = form;
  if (def.prepare) {
    const err = await def.prepare(values);
    if (err) { errBox.textContent = err; errBox.hidden = false; return; }
  }
  // Dönem filtresi: dönem oturumun ayarıdır (masaüstünde araç çubuğu); adımdan önce kurulur.
  if (def.fields.some((f) => f.session)) {
    const pr = await cmd("set_period", { date: values.pdate, shift: values.pshift || null }, { quiet: true });
    if (!pr.ok) { errBox.textContent = pr.error; errBox.hidden = false; return; }
  }
  const params = def.build(values);
  // İngilizcede "1,000" bindir: motor (Türkçe) 1,0 okumasın diye sayı değeri sfweb'de düzeltilir.
  const lang = window.SF_LANG === "en" ? "en" : "tr";
  let r;
  if (form.edit) {
    r = await cmd("edit_step", { dataset: ui.focus, index: form.edit.index, params, lang }, { quiet: true });
  } else if (def.derived) {
    r = await cmd("add_derived", { name: values.dname, op: def.op, inputs: def.inputs ? def.inputs(values) : [ui.focus], params, lang }, { quiet: true });
  } else {
    const steps = ui.st.steps || [];
    const atEnd = ui.upto == null || ui.upto >= steps.length - 2;
    r = await cmd("add_step", { dataset: ui.focus, op: def.op, params, lang, position: atEnd ? null : ui.upto + 1 }, { quiet: true });
  }
  if (!r.ok) {
    // Motor değişikliği uygulamadı (geri alındı); kullanıcı formu düzeltip yeniden dener.
    errBox.innerHTML = `${esc(r.error)}${r.detail ? `<br><span class="small">${esc(r.detail)}</span>` : ""}`;
    errBox.hidden = false;
    return;
  }
  const edited = form.edit;
  closeForm();
  pendingError = null;
  if (edited) await refresh({ upto: edited.index });
  else if (def.derived) await refresh({ focus: r.focus });
  else {
    const atEnd = ui.upto == null || ui.upto >= (ui.st.steps || []).length - 2;
    await refresh({ upto: atEnd ? null : ui.upto + 1 });
    revealActiveStep();
  }
}

function closeForm() {
  const opener = form && form.opener;
  $("#modal").hidden = true;
  form = null;
  // Odak diyaloğu açan düğmeye döner (önceden <body>'ye düşüyordu: M37).
  if (opener && opener.isConnected) opener.focus();
}

// Diyalog açıkken Tab/Shift+Tab diyaloğun içinde döner (aria-modal tek başına odağı tutmaz: M37).
function trapFocus(e) {
  if (e.key !== "Tab" || $("#modal").hidden) return;
  const items = [...$("#modal-form").querySelectorAll("button, input, select, textarea, [tabindex]:not([tabindex='-1'])")]
    .filter((el) => !el.disabled && el.offsetParent !== null);
  if (!items.length) return;
  const first = items[0], last = items[items.length - 1];
  const inside = $("#modal-form").contains(document.activeElement);
  if (e.shiftKey && (document.activeElement === first || !inside)) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && (document.activeElement === last || !inside)) { e.preventDefault(); first.focus(); }
}

// ================================================================ dosya
// Gizli dosya seçiciler görünür düğmelerden açılır: <label> + hidden input klavyeyle açılamıyordu (M4).
let bindTarget = null;
function pickFile(id, bind) {
  bindTarget = bind || null;
  $("#" + id).click();
}

async function loadFlow(input) {
  const file = input.files[0];
  input.value = "";
  if (!file) return;
  if (hasWork() && !confirm("Akış yüklenirse mevcut veri ve adımlar silinir. Devam edilsin mi?")) return;
  const text = await file.text();
  const r = await cmd("load_workflow", { json: text }, { quiet: true });
  if (!r.ok) return showErrorTop(r.error, r.detail, "Akış yüklenmedi.");
  pendingError = null;
  await refresh({ focus: r.focus });
  toast(r.unbound.length ? "Akış yüklendi. Kaynaklar için önizlemedeki uyarıdan dosya seçin." : "Akış yüklendi.", 6000);
}

async function uploadFile(input) {
  $("#welcome-error").hidden = true;
  const file = input.files[0];
  const bind = bindTarget;
  bindTarget = null;
  if (file && /\.json$/i.test(file.name) && !bind) return loadFlow(input);
  input.value = "";
  if (!file) return;
  if (file.size > 30 * 1024 * 1024) return showErrorTop("Demo en fazla 30 MB dosya kabul eder.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  try { await startEngine(); } catch { return; }
  const path = await backend.putFile(file.name, bytes);
  let sheet = null;
  if (/\.xls[xm]$/i.test(file.name)) {
    const sh = await cmd("sheets", { path }, { quiet: true });
    if (!sh.ok) return showErrorTop(sh.error, sh.detail);
    if (sh.sheets.length > 1) {
      const pick = prompt(`Hangi sayfa okunsun?\n${sh.sheets.map((s, i) => `${i + 1}. ${s}`).join("\n")}`, "1");
      if (pick === null) return;
      sheet = sh.sheets[Math.max(0, Math.min(sh.sheets.length - 1, (parseInt(pick, 10) || 1) - 1))];
    }
  }
  if (bind) {
    const r = await cmd("bind_file", { source: bind, path, sheet }, { quiet: true });
    if (!r.ok) return showErrorTop(r.error, r.detail);
    pendingError = null;
    toast([`'${bind}' kaynağına dosya bağlandı.`, ...r.notes], 6000);
    return refresh({});
  }
  const name = file.name.replace(/\.[^.]+$/, "");
  const r = await cmd("load_file", { path, name, sheet }, { quiet: true });
  if (!r.ok) return showErrorTop(r.error, r.detail);
  pendingError = null;
  toast([`'${r.focus}' yüklendi. Dosya bu bilgisayardan çıkmadı.`, ...r.notes], r.notes.length ? 8000 : 4000);
  const oneri = await cmd("suggest", { dataset: r.focus }, { quiet: true });
  ui.suggest = oneri.ok && oneri.suggestion ? { dataset: r.focus, s: oneri.suggestion } : null;
  await refresh({ focus: r.focus });
}

// Dosya/akış yükleme hatası. Karşılama ekranında (çalışma alanı yokken) sayfa içinde gösterilir: önceden alert()
// kullanılıyordu, boş ya da bozuk dosya bazı tarayıcılarda ve otomasyonda iz bırakmadan geçiyordu (M5).
function showErrorTop(msg, detail, title = "Dosya yüklenmedi.") {
  if (!$("#work").hidden) return showError(msg, detail, title);
  const box = $("#welcome-error");
  box.innerHTML = `<strong>${esc(title)}</strong> ${esc(msg)}${detail ? `<span class="detail">${esc(detail)}</span>` : ""}`;
  box.hidden = false;
}

function download(bytes, name, type) {
  const url = URL.createObjectURL(new Blob([bytes], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

// Adım menüsündeki kısa açıklama: metin önce bütün çevrilir, sonra ilk cümlesi alınır. Önce kesilince sözlükte bulunmuyor,
// İngilizce menüde "Seçilen columnsların hepsi…" gibi karışık metin çıkıyordu (23 Aralık 2026). "örn." ve "e.g." cümle sonu değildir.
function firstSentence(text) {
  const whole = (window.SF_T || ((x) => x))(text);
  const m = /^.*?(?<!örn|e\.g|vb|etc)\.(?=\s|$)/.exec(whole);
  return m ? m[0] : whole;
}

// ================================================================ eylemler
const ACTIONS = {
  async demo() {
    if (hasWork() && !confirm("Örnek akış kurulursa mevcut veri ve adımlar silinir. Devam edilsin mi?")) return;
    const r = await cmd("build_demo_flow", { lang: window.SF_LANG === "en" ? "en" : "tr" });
    if (r.ok) {
      pendingError = null;
      await refresh({ focus: r.focus });
      toast(`Örnek akış kuruldu: '${window.SF_LANG === "en" ? "Shift data" : "Vardiya verisi"}' üzerinde 6 adım ve iki özet tablo. Önizlemedeki sarı uyarıya bakın.`, 6000);
    }
  },
  async sample() {
    if (hasWork() && !confirm("Mevcut veri ve adımlar silinir. Devam edilsin mi?")) return;
    const r = await cmd("load_sample");
    if (r.ok) { pendingError = null; await refresh({ focus: r.focus }); }
  },
  async "sample-add"() { await ACTIONS.sample(); },
  // Çalışırken düğmeler kapalı: çift tıklama iki gün atlatıyordu (M51). Yalnız örnek veri değişir (M34).
  async nextday(b, delta = 1) {
    if (dayBusy) return;
    dayBusy = true;
    $("[data-act=nextday]").disabled = $("[data-act=prevday]").disabled = true;
    try {
      const r = await cmd("next_day", { delta });
      if (!r.ok) return;
      await refresh({ upto: null });
      const own = ui.st.datasets.find((d) => d.name === ui.focus && d.origin === "source" && !r.changed.includes(d.name));
      toast([`Örnek veri ${r.date} vardiya gününe geçti (${r.changed.map((n) => `'${n}'`).join(", ")}); aynı adımlar yeniden çalıştı.`,
        ...(own ? [`'${own.name}' sizin dosyanız, değişmedi; yenilemek için 'Seçili kaynağı yeni dosyayla değiştir'.`] : [])], 6000);
    } finally {
      dayBusy = false;
      if (ui.st) renderDatasets();
    }
  },
  async prevday(b) { await ACTIONS.nextday(b, -1); },
  rebind() { pickFile("bindfile", ui.focus); },
  async undo() { const r = await cmd("undo"); if (r.ok) refresh({ upto: null }); },
  async redo() { const r = await cmd("redo"); if (r.ok) refresh({ upto: null }); },
  "add-menu"() { toggleMenu($("#add-menu").hidden); },
  "pick-file"(b) { pickFile(b.dataset.input); },
  "flow-load"() { pickFile("flowfile"); },
  "modal-cancel"() { closeForm(); },
  async export() {
    const r = await cmd("export", { lang: window.SF_LANG === "en" ? "en" : "tr" }, { quiet: true });
    if (!r.ok) return showError(r.error, r.detail, "Excel dosyası oluşturulmadı.");
    const bytes = await backend.getFile(r.path);
    download(bytes, r.file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
    toast(r.warnings.length ? "Excel indirildi. Uyarılar: " + r.warnings.join(" ") : "Excel dosyası indirildi (her veri kümesi ayrı sayfada).");
  },
  async "flow-json"() {
    const r = await cmd("workflow_json", { lang: window.SF_LANG === "en" ? "en" : "tr" });
    if (r.ok) download(new TextEncoder().encode(r.json), r.file, "application/json");
  },
};

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b && ACTIONS[b.dataset.act]) { e.preventDefault(); ACTIONS[b.dataset.act](b); return; }
  const m = $("#add-menu");
  if (!m.hidden && !e.target.closest(".add-step")) toggleMenu(false);
});
window.addEventListener("resize", () => { const m = $("#add-menu"); if (!m.hidden) placeMenu(m); scrollHint(); });
$(".table-wrap").addEventListener("scroll", () => scrollHint(), { passive: true });
document.addEventListener("keydown", (e) => {
  trapFocus(e);
  if (e.key === "Escape") {
    if (!$("#modal").hidden) closeForm();
    else if (!$("#add-menu").hidden) { toggleMenu(false); $("[data-act=add-menu]").focus(); }
  }
  if ((e.ctrlKey || e.metaKey) && !$("#work").hidden && $("#modal").hidden && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
    if (e.key === "z") { e.preventDefault(); ACTIONS.undo(); }
    if (e.key === "y") { e.preventDefault(); ACTIONS.redo(); }
  }
});
$("#modal-form").addEventListener("submit", submitForm);
$("#file").addEventListener("change", (e) => uploadFile(e.target));
$("#file2").addEventListener("change", (e) => uploadFile(e.target));
$("#bindfile").addEventListener("change", (e) => uploadFile(e.target));
$("#flowfile").addEventListener("change", (e) => loadFlow(e.target));

// ================================================================ başlat
// Motor (Pyodide + pandas, ~20 MB) sayfa açılır açılmaz değil, gerektiğinde yüklenir:
// masaüstünde sayfa boşa çıkınca arka planda; telefonda ve veri tasarrufu açıkken ilk işlemde.
// Böylece karşılama ekranı hemen görünür, telefonda kullanıcı habersiz 20 MB indirmez.
// Arka planda başlayan yükleme karşılama ekranını kapatmaz: ziyaretçi ürünün ne yaptığını okurken motor iner.
// Önceden sayfa açılır açılmaz tam ekran yükleyici karşılamanın yerini alıyordu (çok gözlü tarama M78).
// Yükleyici yalnız kullanıcı bir işlem başlattığında ve motor henüz hazır değilken görünür.
let enginePromise = null;
let engineInBackground = false;
function showLoader() {
  engineInBackground = false;
  const onPlan = !$("#app").hidden && !hasWork();
  $("#loader").classList.remove("failed");
  $("#loader h2").textContent = "Hesaplama motoru yükleniyor";
  $("#loader").hidden = false;
  if (onPlan) $("#app").hidden = true;
}
function startEngine({ background = false } = {}) {
  if (enginePromise) {
    if (!background && engineInBackground) showLoader();
    return enginePromise;
  }
  if (background) {
    engineInBackground = true;
    $("#ver").textContent = "motor arka planda yükleniyor…";
  } else showLoader();
  enginePromise = (async () => {
    await backend.init((t) => ($("#loader-step").textContent = t));
    const m = await backend.call("meta", { lang: window.SF_LANG === "en" ? "en" : "tr" });
    if (!m.ok) throw new Error(m.error);
    ui.meta = m;
    $("#ver").textContent = "motor sürümü " + m.version;
    buildMenu();
    engineInBackground = false;
    $("#loader").hidden = true;
    $("#app").hidden = false;
    window.__sfReady = true;
  })().catch((e) => {
    enginePromise = null;
    if (engineInBackground) { engineInBackground = false; $("#ver").textContent = "motor ilk işlemde yüklenir"; throw e; }
    $("#loader").classList.add("failed");
    $("#loader h2").textContent = "Demo başlatılamadı";
    $("#loader-step").textContent = e.message;
    console.error(e);
    throw e;
  });
  return enginePromise;
}
window.__sfStart = startEngine;
renderResume();

const otomatik = matchMedia("(pointer: fine) and (min-width: 900px)").matches && !navigator.connection?.saveData;
if (otomatik) {
  const bosta = window.requestIdleCallback || ((f) => setTimeout(f, 300));
  const basla = () => bosta(() => startEngine({ background: true }).catch(() => {}));
  if (document.readyState === "complete") basla(); else addEventListener("load", basla, { once: true });
} else {
  $("#ver").textContent = "motor ilk işlemde yüklenir";
  $("#lazy-note").hidden = false;
}
