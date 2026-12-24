/*
 * Arayüz dili: Türkçe (varsayılan) ya da İngilizce. Seçim: adresteki ?lang=tr|en, yoksa tarayıcıda saklanan seçim.
 * (Aynı katman Bütçe Sapması'nda da kullanılır: ysfdurak/butce-sapmasi-rapor-otomasyonu, python/web/i18n.js.)
 *
 * Kaynak kod Türkçe kalır; İngilizcede ekrana yazılan metin sözlükle (i18n-en.js) çevrilir.
 * Bir MutationObserver, sayfaya eklenen ya da değişen her metin düğümünü ve placeholder/title/aria-label
 * niteliğini boyamadan önce çevirir; app.js ve motor koduna dokunmadan çalışır.
 *
 * Eşleştirme sırası: birebir → şablon ({n} sayı, {m} ay, {q} tırnaklı ad) → " · " / " — " parçaları → cümleler →
 * "a: b" → ad listesi → "@" kalıpları (adım özetlerindeki işleç sözcükleri).
 * Kullanıcının verisi çevrilmez: tablo, sütun adları ve formüller translate="no" işaretli alanlardadır.
 */
(function () {
  "use strict";
  let lang = "tr";
  try {
    const q = new URLSearchParams(location.search).get("lang");
    if (q === "tr" || q === "en") {
      lang = q;
      localStorage.setItem("shiftflow_dil", q);
    } else if (localStorage.getItem("shiftflow_dil") === "en") lang = "en";
  } catch (e) {}
  window.SF_LANG = lang;
  window.SF_LOCALE = lang === "en" ? "en-US" : "tr-TR";
  document.documentElement.lang = lang;

  // Motor iletileri masaüstü sözlüğünden (i18n-motor-en.js, build_web.py üretir); demonun kendi sözlüğü önceliklidir.
  const D = lang === "en" ? Object.assign({}, window.SF_EN_MOTOR || {}, window.SF_EN || {}) : {};
  const has = (k) => Object.prototype.hasOwnProperty.call(D, k);
  const PHRASES = Object.keys(D)
    .filter((k) => k.startsWith("@"))
    .map((k) => [k.slice(1), D[k]])
    .sort((a, b) => b[0].length - a[0].length);
  const M = "Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık|Oca|Şub|Mar|Nis|May|Haz|Tem|Ağu|Eyl|Eki|Kas|Ara";
  // Ay adı ya da virgülle ayrılmış ay listesi (bir yer tutucu), sayı ya da "1, 2, 3" sayı listesi (bir yer tutucu).
  // Sayının sondaki nokta/virgülü cümleye aittir.
  const NUM = "[-+−]?\\d(?:[\\d.,]*\\d)?";
  // Tırnak içindeki ad ya da ad listesi ('A Blok', 'a blok') de tek yer tutucudur: {q}. İçi sözlükte varsa çevrilir
  // (ör. form alanı adı), yoksa kullanıcı verisi olarak aynen kalır.
  const Q = "(?<!\\p{L}|\\d)'[^'\\n]{1,80}'"; // "07:00'de" ve "Excel'deki" içindeki kesme işareti tırnak değildir
  const TOKEN = new RegExp(`(${Q}(?:, ${Q})*)|(?<!\\p{L})((?:${M})(?:, (?:${M}))*)(?!\\p{L})|${NUM}(?:, ${NUM})*`, "gu");
  // Dosya adı ve yol: "… .xlsx", "C:\\…", "/home/…" (12/12 gibi oranlar çevrilir)
  const SKIP = /\.xls[xm]?\b|\\|(^|\s)\/[\w.-]+\//i;

  // İngilizce söz dizimi sayıların sırasını değiştirirse sıra numarası yazılır: "{n} satırın ilk {n} satırı" → "first {n2} of {n1} rows".
  // Numarasız {n} soldan sağa dolar (SHI-04: "first 3,000 of 200 rows" yazıyordu).
  // Günü önde yazan tarih İngilizcede belirsizdir (02.11.2026: 2 Kasım mı, 11 Şubat mı): ay adıyla yazılır.
  const DATE = /(?<![\d.])(\d{2})\.(0[1-9]|1[0-2])\.(\d{4})(?![\d.])/g;
  const AY_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function fill(template, tokens) {
    const left = { m: tokens.filter((t) => t[0] === "m"), n: tokens.filter((t) => t[0] === "n"), q: tokens.filter((t) => t[0] === "q") };
    const all = { m: [...left.m], n: [...left.n], q: [...left.q] };
    return template.replace(/\{([mnq])(\d?)\}/g, (_, k, no) => {
      const t = no ? all[k][no - 1] : left[k].shift();
      return t ? t[1] : "";
    });
  }

  function template(t) {
    const tokens = [];
    const key = t.replace(TOKEN, (all, quoted, months) => {
      if (quoted) {
        tokens.push(["q", quoted.replace(/'([^']*)'/g, (x, inner) => "'" + (has(inner) ? D[inner] : inner) + "'")]);
        return "{q}";
      }
      if (months) {
        tokens.push(["m", months.split(", ").map((m) => (has(m) ? D[m] : m)).join(", ")]);
        return "{m}";
      }
      tokens.push(["n", all.replace(DATE, (_, g, a, y) => `${+g} ${AY_EN[a - 1]} ${y}`)]);
      return "{n}";
    });
    return tokens.length && has(key) ? fill(D[key], tokens) : null;
  }

  // Açık şablon: {s} tırnaksız ad ya da yol (olduğu gibi kalır), {t} içinde motor iletisi (o da çevrilir).
  // Masaüstündeki dil.py ile aynı kural; sayı ve tırnaklı ad yetmeyince denenir ("Toplama için dosya").
  const kacir = (x) => x.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");
  const ACIK = Object.keys(D).filter((k) => /\{[st]\}/.test(k)).map((k) => {
    const parca = k.split(/\{([nqst])\}/), turler = parca.filter((_, i) => i % 2), sabit = parca.filter((_, i) => !(i % 2));
    const re = kacir(sabit[0]) + turler.map((x, i) => ({ n: `(${NUM}(?:, ${NUM})*)`, q: `(${Q}(?:, ${Q})*)` }[x] || "(.+?)") + kacir(sabit[i + 1])).join("");
    return { sabit: sabit.reduce((a, b) => (b.length > a.length ? b : a)), re: new RegExp(`^${re}$`, k.includes("\n") ? "su" : "u"), turler, en: D[k] };
  }).sort((a, b) => b.sabit.length - a.sabit.length);
  function acik(t, depth) {
    for (const a of ACIK) {
      const m = t.includes(a.sabit) && t.match(a.re);
      if (!m) continue;
      const hepsi = { n: [], q: [], s: [], t: [] };
      a.turler.forEach((x, i) => hepsi[x].push(x === "t" ? core(m[i + 1], depth + 1) : m[i + 1]));
      const kalan = { n: [...hepsi.n], q: [...hepsi.q], s: [...hepsi.s], t: [...hepsi.t] };
      return a.en.replace(/\{([nqst])(\d?)\}/g, (_, x, no) => (no ? hepsi[x][no - 1] : kalan[x].shift()) ?? "");
    }
    return null;
  }

  // Cümle sınırı; kısaltmadan sonra bölünmez: "örn. P020", "Ort. Adet"
  const SENTENCE = /(?<=(?<![Öö]rn|Ort|vb)\.)\s+(?=\p{Lu}|\d)/u;
  function core(t, depth) {
    if (has(t)) return D[t];
    if (SKIP.test(t.replace(new RegExp(Q, "gu"), "")) || depth > 4) return t;   // tırnak içindeki dosya adı {q} olur, ileti çevrilir
    const tpl = template(t);
    if (tpl !== null) return tpl;
    const ac = acik(t, depth);
    if (ac !== null) return ac;
    if (/ ·$/.test(t)) return core(t.slice(0, -2), depth + 1) + " ·";
    // Birden çok cümlede sondaki nokta atılmaz: yoksa son cümle noktasız aranıyor, sözlükte bulunmuyordu.
    const sentences = t.split(SENTENCE);
    if (/[.:]$/.test(t) && sentences.length < 2) {
      const inner = core(t.slice(0, -1), depth + 1);
      if (inner !== t.slice(0, -1)) return inner + t.slice(-1);
    }
    for (const sep of [" · ", " — "]) {
      if (t.includes(sep)) return t.split(sep).map((p) => (p.trim() ? core(p.trim(), depth + 1) : p)).join(sep);
    }
    if (sentences.length > 1) return sentences.map((p) => core(p, depth + 1)).join(" ");
    const i = t.indexOf(": ");
    if (i > 0) return (has(t.slice(0, i + 1)) ? D[t.slice(0, i + 1)] : core(t.slice(0, i), depth + 1) + ":") + " " + core(t.slice(i + 2), depth + 1);
    // "Giriş, Tartım" gibi ad listesi: her parçanın karşılığı varsa
    if (t.includes(", ")) {
      const parts = t.split(", ");
      if (parts.every(has)) return parts.map((p) => D[p]).join(", ");
    }
    // Son çare: adım özetlerindeki işleç ve kalıp sözcükleri ("büyüktür", " VE "); sözlükte "@" ile başlayan girdiler.
    // Uzun kalıp önce uygulanır ("küçük veya eşittir", "eşittir"den önce). Sütun adları ve değerler olduğu gibi kalır.
    let out = t;
    for (const [k, v] of PHRASES) if (out.includes(k)) out = out.split(k).join(v);
    return out;
  }

  // Tekil: Türkçe "1 satır" şablondan "1 rows" çıkıyordu (M48). Sayı tam olarak 1 ise isim tekile döner.
  const PLURAL = /(^|[^\d.,])1 (data warnings|rows|cells|columns|values|steps|warnings|keys|groups|files|errors|records|days|items|times|more columns)\b/g;
  const singular = (t) => t.replace(PLURAL, (all, pre, w) => pre + "1 " + w.slice(0, -1))
    .replace(/(^|[^\d.,])(1 [a-z ]+?) were\b/g, "$1$2 was");

  /** Metni seçili dile çevirir; Türkçede ya da karşılığı yoksa olduğu gibi döner. */
  function T(s) {
    if (lang !== "en" || typeof s !== "string") return s;
    const t = s.trim();
    if (!t || !/\p{L}/u.test(t)) return s;
    const r = singular(core(t, 0));
    return r === t ? s : s.slice(0, s.indexOf(t)) + r + s.slice(s.indexOf(t) + t.length);
  }
  window.SF_T = T;
  if (lang !== "en") return;

  const ATTRS = ["placeholder", "title", "aria-label", "alt"];
  const NO = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE"]);
  // translate="no" işaretli alanın içi (kullanıcı verisi, sütun adları, formüller) çevrilmez
  // En yakın translate niteliği belirler: tablonun (no) içindeki ekran okuyucu metni translate="yes" ile çevrilir.
  const own = (el) => el && !(el.closest && el.closest("[translate]")?.getAttribute("translate") === "no");
  function textNode(n) {
    const p = n.parentNode;
    if (!p || NO.has(p.nodeName) || !own(p)) return;
    const v = n.nodeValue;
    const r = T(v);
    if (r !== v) n.nodeValue = r;
  }
  function element(el) {
    if (el.nodeName === "SCRIPT" || el.nodeName === "STYLE" || !own(el)) return;
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (v) {
        const r = T(v);
        if (r !== v) el.setAttribute(a, r);
      }
    }
  }
  function walk(root) {
    if (root.nodeType === 3) return textNode(root);
    if (root.nodeType !== 1) return;
    element(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    while (w.nextNode()) (w.currentNode.nodeType === 3 ? textNode : element)(w.currentNode);
  }
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === "childList") r.addedNodes.forEach(walk);
      else if (r.type === "characterData") textNode(r.target);
      else if (r.type === "attributes") element(r.target);
    }
    if (document.title) {
      const t = T(document.title);
      if (t !== document.title) document.title = t;
    }
  }).observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });

  // Tarayıcı iletileri (onay, uyarı) da çevrilsin
  const confirm0 = window.confirm.bind(window);
  const alert0 = window.alert.bind(window);
  const prompt0 = window.prompt.bind(window);
  window.confirm = (m) => confirm0(T(String(m)));
  window.alert = (m) => alert0(T(String(m)));
  window.prompt = (m, d) => prompt0(T(String(m)), d);
})();

/* Dil seçici: üst çubuktaki rozetlerin yanına "English / Türkçe" bağlantısı */
const DIL_UYARI = "Dil değişince sayfa yeniden yüklenir; yüklediğiniz veri ve akış adımları silinir. Gerekirse önce Excel'e aktarın. Devam edilsin mi?";
document.addEventListener("DOMContentLoaded", () => {
  const box = document.querySelector(".badges");
  if (!box) return;
  const en = window.SF_LANG === "en";
  const a = document.createElement("a");
  a.className = "badge lang-switch";
  const u = new URL(location.href);
  u.searchParams.set("lang", en ? "tr" : "en");
  a.href = u.toString();
  a.textContent = en ? "Türkçe" : "English";
  a.setAttribute("lang", en ? "tr" : "en");
  a.setAttribute("translate", "no");
  // Dil değişimi sayfayı yeniden yükler: akış ve veri silinir. Varsa önce sor.
  a.addEventListener("click", (e) => {
    if (!(window.SF_HAS_WORK && window.SF_HAS_WORK())) return;
    if (!window.confirm(DIL_UYARI)) { e.preventDefault(); return; }
    window.SF_LEAVE_OK = true; // onaylandı: tarayıcının "sayfadan ayrıl" sorusu ikinci kez çıkmasın
  });
  box.appendChild(a);
});
