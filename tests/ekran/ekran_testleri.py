#!/usr/bin/env python3
"""Ekran testleri: birim testlerinin göremediği, parçalar arasındaki on bir hata türü.
Kaynak: ysfdurak.com/sablonlar/ekran-testleri/ekran_testleri.py

  esit      aynı sayı bütün ekranlarda aynı mı
  dil       aynı ekranın Türkçe ve İngilizce sayıları eşit mi (çeviriye bağlı hesap, dile göre değişen varsayılan)
  gecersiz  0, eksi, boş, gelecek tarih sessizce başka değere çevrilmiyor, kullanıcıya söyleniyor mu
  taslak    yazılan metin yenileyince, dil ya da ekran değişince duruyor mu
  rastgele  rastgele sırayla iş yapılırken "hep doğru olması gereken" kurallar her adımdan sonra tutuyor mu
  duzen     her ekran telefonda (360) ve bilgisayarda: taşan yazı, tekerlekle değişen sayı, yazısız ölçek, çek/seç
            uyuşmazlığı, içeriği örten sabit düğme, ekranda kalmış artık, açılışta görünen hata kutusu; telefonda her yazı alanına boşluksuz uzun sözcük
  iki_sekme aynı tarayıcıda iki sekme: birinin kaydettiği, öbürünün sonraki kaydıyla siliniyor mu
  bos       hiç dokunulmamış form kaydedilmiyor, sonuç üretmiyor ve nedenini söylüyor mu
  dosya     indirilen Excel/CSV'de sayı metin olarak yazılmamış, undefined/NaN sızmamış mı
  turkce    İngilizce kullanımda Türkçe kalan her şey: bütün ekranlar (duzen listesi), alan ipuçları, seçenekler ve indirilen
            her dosya (dosya listesi: sayfa adı, hücre, formül metni, grafik, not). Ayarı yoksa da koşar
  (her bölüm) açılan sayfada yakalanmamış JS hatası (pageerror) "[sayfa-hatasi]" bulgusudur; kabul edilen hata ayarda
            "sayfa_hatasi_yoksay": ["düzenli ifade"]
  kayma     açılış telefonda yavaş ağ ve işlemcide: düzen kayması (CLS) ve ilk büyük içerik (LCP) sınırda mı; ayarı
            yoksa varsayılan sınırlarla koşar (gece Lighthouse bütçesini aşacak site PR'da kırmızı olsun)

Kullanım: python3 ekran_testleri.py --adres http://127.0.0.1:8000/ --ayar tests/ekran.json [--yalniz dil]
Ayar dosyasının biçimi README.md'de. Bulgu varsa çıkış kodu 1, ayar hatasında 2.
"""
import argparse
import collections
import html
import json
import os
import random
import re
import sys
import zipfile

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:   # sayı okuma testleri Playwright olmadan da koşar
    Error = sync_playwright = None

UYARI = r"^(hata|error)\b|geçersiz|zorunlu|gerekli|boş (bırak|ol)|doldur|required|olmalı|olamaz|arası|en az|en çok|en fazla|seç|gir(in|iniz)?\b|yaz(ın|ınız)?\b|artır|invalid|must|between|at least|at most|enter|cannot"
# İngilizcede de aynı kalan adlar: dil düğmesi, sanal şirket, portföy ürünleri (büyük/küçük yazılışı fark etmez)
IZINLI = ("Türkçe", "Türkiye", "Yıldız Ev & Yaşam", "Yıldız Ev ve Yaşam", "Kıyas", "Sentetik Veri Atölyesi", "Sorgu Haritası", "Ölçü Eleği",
          "Teşvik Laboratuvarı", "Sırdaş", "Duruş", "Kıvılcım", "İvme", "Diyalog Atölyesi", "Arıza Defteri", "Termin Olasılığı", "Nabız Analiz",
          "Nabız", "Destek Merkezi", "Video İş Etüdü", "Video Zaman Etüdü", "Bütçe Sapma", "Bütçe Sapması", "Hâkimiyet Atölyesi",
          "Aday Atölyesi", "İngilizce Atölyesi", "Ünite Atölyesi", "YÖKDİL")
SAYI = re.compile(r"(?<![\w.,:/-])[-−+]?\d[\d.,]*")
SAAT_TARIH = re.compile(r"\b\d{1,2}:\d{2}(:\d{2})?\b|\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b")
TURLER = ("esit", "dil", "gecersiz", "taslak", "rastgele", "duzen", "bos", "dosya", "iki_sekme", "turkce", "kayma")
# Türkçe harfi olmayan sık sözcükler (İngilizcede anlamı olanlar alınmadı: var, ara, on, orta, sol, can)
TR_SOZCUK = set("""ve ile veya bir toplam tarih ocak mart nisan temmuz ekim pazartesi cuma cumartesi pazar hafta saat dakika saniye gece adet
kod tutar gider gelir fiyat birim genel detay ayar ayarlar veri veriler dosya dosyalar sayfa rapor raporlar tablo grafik liste sonuc durum
kaydet kapat iptal tamam evet hepsi yeni eski ekle kaldir indir geri ileri devam bitir oturum kullanici personel yonetici ekip vardiya depo
depolama toplama paketleme planlama kalite kontrol bakim uyari hata eksik fazla kimse hedef proje senaryo soru cevap puan adres bilgi
kaynak kaynaklar giderler maliyet lehte aleyhte metin hareket stok yarin bekliyor kapanis bolum mudurluk""".split())
GORUNEN = """h => {
  const EN = window.I18N_EN || {}, kel = m => String(m).toLowerCase().split(/[^a-zçğıöşüâîû]+/).filter(k => /^[a-z]{3,}$/.test(k));
  const ing = new Set(Object.values(EN).flatMap(kel)), tr = [...new Set(Object.keys(EN).flatMap(kel))].filter(k => !ing.has(k));
  const gor = e => e.checkVisibility ? e.checkVisibility({visibilityProperty: true}) : e.offsetParent, disi = '[translate="no"], [lang="tr"], script, style, noscript, template' + (h ? ', ' + h : '');
  const out = [], yer = e => e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.classList[0] ? '.' + e.classList[0] : '');
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const e = n.parentElement;
    if (!n.nodeValue.trim() || e.closest(disi) || e.closest('textarea') || !(e.closest('option') ? gor(e.closest('select') || e) : gor(e))) continue;
    out.push([yer(e), n.nodeValue.trim()]) }
  for (const e of document.querySelectorAll('[placeholder], [title], [aria-label], img[alt], input[type=button], input[type=submit]')) {
    if (e.closest(disi) || !gor(e)) continue;
    for (const a of ['placeholder', 'title', 'aria-label', 'alt']) if (e.getAttribute(a)) out.push([yer(e) + ' ' + a, e.getAttribute(a)]);
    if (/^(button|submit)$/.test(e.type) && e.tagName === 'INPUT') out.push([yer(e), e.value]) }
  out.push(['sekme başlığı', document.title]);
  return {metin: out, sozcuk: tr} }"""
METIN = "() => document.body.innerText"
# Hariç tutulan alanlar (duzen_haric) gizlenip okunan sayfa yazısı (19 Aralık 2026: Sentetik'te SQL NULL'u gösteren önizleme
# "ekranda kalmış artık" sayılıyordu; haric yalnız taşma, tekerlek ve örtmede geçerliydi).
METIN_HARIC = """h => { if (!h) return document.body.innerText;
  const g = [...document.querySelectorAll(h)].map(e => [e, e.style.getPropertyValue('display'), e.style.getPropertyPriority('display')]);
  g.forEach(([e]) => e.style.setProperty('display', 'none', 'important'));
  try { return document.body.innerText } finally { g.forEach(([e, d, o]) => d ? e.style.setProperty('display', d, o) : e.style.removeProperty('display')) } }"""
UZUN = "W" * 600   # boşluksuz uzun sözcük: yapıştırılan adres, kod, dosya yolu (defter #38; 19 Aralık 2026'da 4 projede taşırdı)
# Görünen her yazı alanına uzun sözcüğü kullanıcı yazmış gibi koyar (olaylarıyla; maxlength kadar). Gönderme, Enter yok.
UZUN_YAZ = """([h, v]) => { let n = 0;
  for (const e of document.querySelectorAll('input, textarea')) {
    if (!/^(text|search|email|url|tel|)$/.test(e.getAttribute('type') || '') && e.tagName === 'INPUT' || e.disabled || e.readOnly || (h && e.closest(h))) continue;
    const st = getComputedStyle(e);
    if (!(e.checkVisibility ? e.checkVisibility() : e.offsetParent) || /rect\\(0/.test(st.clip) || /inset\\(50%|circle\\(0/.test(st.clipPath)) continue;
    Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, e.maxLength > 0 ? v.slice(0, e.maxLength) : v);
    for (const o of ['input', 'change']) e.dispatchEvent(new Event(o, {bubbles: true}));
    n++ }
  return n }"""
CEK = r"foto\w* çek|video çek|kamera(yı|yla)? (aç|çek)|take (a )?(photo|picture)|open camera"
SEC = r"(foto|video|görsel|resim|dosya)\w* (seç|yükle)|galeri|(choose|select|upload) (a |from )?(photo|image|picture|file|video|gallery)"
SIZINTI = re.compile(r"\b(undefined|NaN|null)\b|\[object Object\]|#(REF|NAME|VALUE|DIV/0)[!?]?")

# Ekranda kalmış boş değer ve çalışma notu (Aralık 2026: Kalkan'da çıplak "null", Zimmet'te "[doğrulanacak: …]").
# Boş değer küçük harfle aranır: büyük harfli NULL bir SQL sözcüğüdür (Kesit SQL'de "NULL: bilinmeyen değer" dersi, 19 Aralık 2026).
ARTIK = re.compile("(?-i:" + SIZINTI.pattern + r")|\[(doğrulanacak|yapılacak|taslak|to be|tbd)[^\]]*\]|\b(TODO|FIXME|lorem ipsum)\b", re.I)

# Görünen öğelerden yazısı ekranın sağından taşan ya da kendi kutusunda kesilenler. Bilerek yana kayan kutular (overflow auto)
# ve üç noktayla kısaltılanlar (text-overflow: ellipsis, title ile) sayılmaz.
# Ekran açılır açılmaz görünen hata kutusu (24 Aralık 2026, AD-06: Arıza Defteri'nin Tanımlar ekranı "OrtakMetin is not defined"
# kutusuyla boş açılırken test 0 bulgu veriyordu). Kutu: role="alert" ya da adı hata/error ile biten sınıf ve kimlik, yazısı
# görünüyorsa. Tarayıcının kendi hata cümlesi hangi öğede yazarsa yazsın sayılır (kod örneği hariç).
HATA_KUTUSU = r"""h => {
  const gor = e => e.checkVisibility ? e.checkVisibility({visibilityProperty: true, opacityProperty: true}) : e.offsetParent, out = [];
  const ad = /(^|[-_])(hata|error|err)([-_](kutusu|kutu|banner|note|box|msg|mesaji))?$/i, atla = e => h && e.closest(h);
  const yer = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + [...e.classList].map(c => '.' + c).join(''));
  const yaz = (e, t) => { t = t.replace(/\s+/g, ' ').trim(); if (t && !out.some(x => x[0].contains(e) || e.contains(x[0]))) out.push([e, yer(e) + ' ' + JSON.stringify(t.slice(0, 140))]) };
  for (const e of document.querySelectorAll('[role=alert], [class], [id]'))
    if ((e.getAttribute('role') === 'alert' || [e.id, ...e.classList].some(x => ad.test(x)) || e.matches('.alert.danger')) && !e.matches('input, select, textarea, button, label, svg, svg *') && !atla(e) && gor(e)) yaz(e, e.innerText || '');
  const js = /(^|[\s:(])[A-Za-z_$][\w$.]* is not (defined|a function)\b|Cannot read propert(y|ies) of|(^|[\s:])(Failed to fetch|NetworkError when)|Unexpected token .{1,20}JSON/;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const e = n.parentElement;
    if (js.test(n.nodeValue) && !e.closest('pre, code, script, style, textarea, template, noscript') && !atla(e) && gor(e)) yaz(e, n.nodeValue) }
  return out.map(x => x[1]) }"""
# Öğenin yazısı. SVG öğesinde innerText yok: role=button taşıyan şema kutusunda (Ölçü Eleği) çek/seç denetimi "denetlenemedi"
# yanlış alarmı veriyor, hoyrat testinin rastgele tıklaması da kutuyu sessizce atlıyordu (29 Aralık 2026).
YAZI = "e => e.innerText ?? e.getAttribute('aria-label') ?? e.textContent ?? ''"
TASMA = """h => {
  // Ekran okuyucuya ayrılmış (sr-only: clip ya da clip-path ile görünmez kırpılmış) öğe gözle görülmez, sayılmaz (19 Aralık 2026, Kesit Python)
  const kirpik = e => { const s = getComputedStyle(e); return /rect\\(0/.test(s.clip) || /inset\\(50%|circle\\(0/.test(s.clipPath) };
  const gor = e => (e.checkVisibility ? e.checkVisibility({visibilityProperty: true, opacityProperty: true}) : e.offsetParent) && !kirpik(e);
  const kayar = e => { for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) if (/auto|scroll/.test(getComputedStyle(x).overflowX) && x.scrollWidth > x.clientWidth) return true; return false };
  const ad = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.classList[0] ? '.' + e.classList[0] : '')) + ' "' + (e.innerText || e.value || '').trim().replace(/\\s+/g, ' ').slice(0, 30) + '"';
  const bul = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (e.closest('svg, script, style, template') || (h && e.closest(h)) || !gor(e)) continue;
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (r.width < 2 || r.height < 2 || !(e.innerText || '').trim() && !e.matches('input, select, textarea, button, img')) continue;
    const sag = r.right > innerWidth + 1 && r.left < innerWidth && s.position !== 'fixed' && !kayar(e);
    const kes = e.scrollWidth > e.clientWidth + 2 && e.clientWidth > 0 && s.display !== 'inline' && !/auto|scroll/.test(s.overflowX)
      && s.textOverflow !== 'ellipsis' && !e.matches('input, select, textarea') && !kayar(e)
      && !(s.overflowX === 'visible' && [...e.querySelectorAll('*')].some(x => /auto|scroll/.test(getComputedStyle(x).overflowX) && x.getBoundingClientRect().right > r.right));   // kenara kadar uzatılmış kaydırma kutusu
    if (sag || kes) bul.push([e, ad(e) + (sag ? ' ekrandan ' + Math.round(r.right - innerWidth) : ' kutusundan ' + (e.scrollWidth - e.clientWidth)) + ' px taşıyor']);
    // Yazı alanı komşularının yanında ezilip okunmaz hâle gelmesin (İvme: arama kutusu 0 px'e indi, kör test). Sayı alanı ve
    // en fazla 12 harflik kısa kod alanı (ör. "A" sınıfı) 80 px'e kadar dar olabilir.
    if (e.matches('input[type=text], input[type=search], input[type=email], input:not([type]), textarea')
      && r.width < (e.maxLength > 0 && e.maxLength <= 12 ? 80 : 100)) bul.push([e, ad(e) + ' yazı alanı ' + Math.round(r.width) + ' px: okunmayacak kadar dar']);
  }
  return bul.filter(([e]) => !bul.some(([x]) => x !== e && e.contains(x))).map(x => x[1]);   // kapsayanı değil, taşanın kendisini söyle
}"""
# Seçim listesindeki çıplak rakam ("3") neyin 3'ü olduğunu söylemez; ölçeğin en az bir değerinde yazı varsa hepsinde aranır.
OLCEK = """h => [...document.querySelectorAll('select')].filter(s => !(h && s.closest(h))).map(s => {
  const o = [...s.options].filter(x => x.value !== '').map(x => x.text.trim()), c = o.filter(x => /^[\\d.,]+$/.test(x));
  return c.length && c.length < o.length ? (s.id || s.name || s.getAttribute('aria-label') || Object.values(s.dataset).join('.') || 'liste') + ': ' + c.slice(0, 4).join(', ') : null;
}).filter(Boolean)"""
# capture olan alan telefonda yalnız kamerayı açar: çoklu seçim işe yaramaz, yanında galeri yolu yoksa eldeki fotoğraf eklenemez.
KAMERA = """() => { const g = [...document.querySelectorAll('input[type=file][capture]')], d = [...document.querySelectorAll('input[type=file]:not([capture])')];
  const yer = e => e.closest('section, form, dialog, [role=dialog], main') || document.body, ad = e => e.id ? '#' + e.id : 'dosya alanı';
  return g.flatMap(e => [e.multiple && ad(e) + ' kamerayı açıyor ama çoklu seçim bekliyor', !d.some(x => yer(x) === yer(e) && /image|\\*/.test(x.accept || '*')) && ad(e) + ' yalnız kamerayı açıyor, galeriden seçme yolu yok']).filter(Boolean) }"""
# Sayfanın en altında sabit bir öğenin altında kalan düğme, alan ya da yazıya kullanıcı hiç ulaşamaz.
ORTEN = """h => { const sabit = e => { for (let x = e; x && x !== document.body; x = x.parentElement) if (getComputedStyle(x).position === 'fixed') return x; return null };
  const bul = new Set();
  for (const e of document.querySelectorAll('button, a[href], input, select, textarea, label, p, td, li')) {
    if (sabit(e) || (h && e.closest(h)) || e.closest('[inert], [aria-hidden=true]')) continue;
    // Kapalı <details> içindeki öğe çizilmez ama konumu vardır; örtülmüş sayılmaz (19 Aralık 2026, Kesit SQL Yolum'da yanlış alarm)
    if (e.checkVisibility && !e.checkVisibility({contentVisibilityAuto: true, visibilityProperty: true})) continue;
    const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (r.width < 2 || r.height < 2 || x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) continue;
    if (!e.matches('button, input, select, textarea') && !(e.innerText || '').trim()) continue;
    const u = document.elementFromPoint(x, y), s = u && sabit(u);
    if (s && !s.matches('dialog, [role=dialog], [aria-modal=true]')) bul.add((s.id ? '#' + s.id : s.tagName.toLowerCase() + (s.classList[0] ? '.' + s.classList[0] : '')) + ' şunu örtüyor: "' + (e.innerText || e.value || e.id || e.tagName).trim().slice(0, 30) + '"');
  }
  return [...bul] }"""


# Açılış ölçümü (kayma bölümü). Beş projede elle yazılmış kayma_testi.py'lerin ortak hâli (20 Aralık 2026: Teşvik CLS 0,256,
# İvme LCP 4736 ms gece bütçesini aştı; PR'da koruma yoktu). Değerler Lighthouse'un telefon ayarına yakın ama ondan hafif:
# sıkıştırma ve CDN yok, yavaşlatma kaba. Bu yüzden sınırlar gece bütçesinin (CLS 0,25, LCP 4000 ms) altında tutulur.
KAYMA_CLS, KAYMA_LCP = 0.1, 2500
KAYMA_AG = {"offline": False, "latency": 150, "downloadThroughput": 1600 * 128, "uploadThroughput": 96000}   # 1,6 Mbit/s
KAYMA_ISLEMCI = 4
KAYMA_DINLE = """(() => { window.__k = []; window.__l = [];
  const ad = n => !n || !n.tagName ? (n && n.nodeName || '?') : n.tagName.toLowerCase() + (n.id ? '#' + n.id : n.classList[0] ? '.' + n.classList[0] : '');
  const yazi = n => n && n.innerText ? ' "' + n.innerText.trim().replace(/\\s+/g, ' ').slice(0, 30) + '"' : '';
  new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__k.push({v: e.value,
    n: (e.sources || []).map(s => ad(s.node) + ' y ' + Math.round(s.previousRect.y) + '→' + (s.currentRect.height ? Math.round(s.currentRect.y) + (s.previousRect.height !== s.currentRect.height ? ', boy ' + Math.round(s.previousRect.height) + '→' + Math.round(s.currentRect.height) : '') : 'ekran dışı'))}) })
    .observe({type: 'layout-shift', buffered: true});
  new PerformanceObserver(l => { for (const e of l.getEntries()) window.__l.push({t: e.startTime, el: ad(e.element) + (e.url ? ' ' + e.url.split('/').pop().slice(0, 40) : yazi(e.element))}) })
    .observe({type: 'largest-contentful-paint', buffered: true}); })()"""
# Ortak geri bildirim düğmesi (geri-bildirim.js, olcum.js) üst çubuğa yer tutucusuz girerse açılıştan sonra yanındakileri
# kaydırır (20 Aralık 2026: Zimmet, Emanet, Termin; her projede ayrı CSS ile kapatılmıştı). Kural: çubukta
# <span data-geri-bildirim-yer> olur, düğme ölçüm beklemeden oraya girer. Bu bölüm düğmenin nereye girdiğine bakar.
GB_YER = """(() => { const k = document.querySelector('[data-geri-bildirim-dugme],[data-olcum-dugme]');
  if (!k) return null;
  return {yer: k.getAttribute('data-yer'), yuvada: !!k.closest('[data-geri-bildirim-yer]'), gorunur: k.getBoundingClientRect().width > 0}; })()"""
GB_CUBUK = ("cubuk", "simge", "baglanti")


def kayma_ayari(k):
    """Varsayılandan gevşek sınır gerekçesiz verilemez: gece bütçesini aşan site sessizce yeşil kalmasın."""
    if not isinstance(k, dict):
        return "ayar bir nesne olmalı: {\"bekle\": \"#ilk-sonuc\", \"cls\": 0.1, \"lcp\": 2500, \"gerekce\": \"…\"}"
    gevsek = [f"{a} {k[a]:g} > {v:g}" for a, v in (("cls", KAYMA_CLS), ("lcp", KAYMA_LCP)) if isinstance(k.get(a), (int, float)) and k[a] > v]
    if gevsek and not str(k.get("gerekce", "")).strip():
        return "varsayılandan gevşek sınır gerekçesiz (" + ", ".join(gevsek) + "); \"gerekce\" yazın ya da açılışı düzeltin"
    return None


def sayi(yazi, dil):
    """'1.234,5' (tr) ve '1,234.5' (en) aynı sayıdır."""
    t = yazi.strip(".,").replace("−", "-").lstrip("+")
    t = t.replace(",", "") if dil == "en" else t.replace(".", "").replace(",", ".")
    try:
        return round(float(t), 4)
    except ValueError:
        return None


def sayilar(metin, dil, yoksay=()):
    for d in yoksay:
        metin = re.sub(d, " ", metin)
    metin = SAAT_TARIH.sub(" ", metin)
    metin = re.sub(r"(?<!\w)([-−+])\s?%\s?(?=\d)", r"\1", metin)   # Türkçe "-%7" ile İngilizce "-7%" aynı sayıdır
    return collections.Counter(s for m in SAYI.finditer(metin) if (s := sayi(m[0], dil)) is not None)


def dosya_sorunlari(yol, ad, metin_kalsin=()):
    """Excel'de metin olarak duran sayı toplanmaz, hücrede yeşil üçgen çıkar. Kod, sipariş no gibi bilerek metin olan
    hücreler metin_kalsin ile (metne uyan desen) bırakılır; başında sıfır olan ve 11 haneden uzun sayılar zaten koddur."""
    if not ad.lower().endswith((".xlsx", ".xlsm")):
        with open(yol, encoding="utf-8-sig", errors="replace") as f:
            metin = f.read()
        return (["dosya boş"] if not metin.strip() else []) + [f"değer yerine {m} yazıyor" for m in sorted({m[0] for m in SIZINTI.finditer(metin)})]
    sorun = []
    with zipfile.ZipFile(yol) as z:
        coz = lambda x: html.unescape("".join(re.findall(r"<t(?: [^>]*)?>([^<]*)</t>", x)))
        ortak = [coz(x) for x in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8"), re.S)] if "xl/sharedStrings.xml" in z.namelist() else []
        for sayfa in sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            metinsel = []
            for oz, ic in re.findall(r"<c ([^>/]*)>(.*?)</c>", z.read(sayfa).decode("utf-8"), re.S):
                tur, yer = re.search(r'\bt="(\w+)"', oz), re.search(r'\br="(\w+)"', oz)
                v = re.search(r"<v>([^<]*)</v>", ic)
                if tur and tur[1] == "s" and v:
                    yazi = ortak[int(v[1])]
                elif tur and tur[1] in ("inlineStr", "str", "e"):
                    yazi = coz(ic) or (html.unescape(v[1]) if v else "")
                else:
                    continue
                yer, yazi = yer[1] if yer else "?", yazi.strip()
                if SIZINTI.search(yazi):
                    sorun.append(f"{yer} hücresinde {yazi[:40]!r}")
                elif re.fullmatch(r"[-+−]?\d{1,11}([.,]\d+)?", yazi) and not re.match(r"0\d", yazi) and not any(re.search(p, yazi) for p in metin_kalsin):
                    metinsel.append(f"{yer}={yazi}")
            if metinsel:
                sorun.append(f"{sayfa.split('/')[-1]}: {len(metinsel)} sayı metin olarak yazılmış ({', '.join(metinsel[:6])})")
    return sorun


def turkce_mi(yazi, sozcukler=(), izin=()):
    """Yazıda kalan ilk Türkçe sözcük (yoksa ""): Türkçe harf ya da bilinen Türkçe sözcük. izin: özel ad ya da /desen/ (kişi, ürün, kurum)."""
    yazi = re.sub("“[^”]*”", " ", yazi)
    buyuk = str.maketrans("ıi", "Iİ")
    for i in sorted(izin, key=len, reverse=True):
        if not i.startswith("/"):
            yazi = yazi.replace(i.translate(buyuk).upper(), " ").replace(i.translate(str.maketrans("Iİ", "ıi")).lower(), " ")
        yazi = re.sub(i[1:-1], " ", yazi) if len(i) > 2 and i[0] == i[-1] == "/" else yazi.replace(i, " ")
    yazi = re.sub(r"https?://\S+|\S*[\\/]\S*[\\/]\S*", " ", yazi)   # adres ve dosya yolu
    if m := re.search(r"\w*[çğışöüÇĞİŞÖÜ]\w*", yazi):
        return m[0]
    duz = " ".join(x for x in yazi.split() if not re.search(r"[\d_]", x))   # rakamlı ya da alt çizgili sözcük kimliktir
    return next((x for x in re.findall(r"[a-z]{2,}", duz.lower()) if x in TR_SOZCUK or x in sozcukler), "")


def evren_adlari(klasor, yol):
    """Ortak demo evrenindeki (sablonlar/evren) mağaza, şehir ve tedarikçi adları özel addır, İngilizcede de aynı kalır. Kişi adı kalmaz:
    İngilizce demoda ad_en görünür (kullanıcı kararı, 23 Aralık 2026). Dönen: (izinli adlar, görünmemesi gereken kişi adları)."""
    if not yol:
        return [], []
    with open(os.path.join(klasor, yol), encoding="utf-8") as f:
        e = json.load(f)
    adlar = {x.get(a) for b in ("magazalar", "tedarikciler", "depolar", "tesisler") for x in e.get(b, [])
             for a in (("ad", "sehir") if b not in ("depolar", "tesisler") else ("sehir",))}
    adlar |= {k.get("ad_en") for k in e.get("kisiler", [])}   # "Ben Archer": "ben" Türkçe sözcük sayılmasın
    return [a for a in adlar if a], [k["ad"] for k in e.get("kisiler", []) if k.get("ad_en") and k["ad_en"] != k["ad"]]


def dosya_metinleri(yol, ad):
    """İndirilen dosyadaki okunabilir yazılar: [(yer, metin)]. Office dosyasında sayfa adı, hücre, formül içindeki "metin", not, grafik,
    doğrulama iletisi; ötekilerde satırlar. Açılamayan tür (pdf, png, mp4) boş döner."""
    kucuk = ad.lower()
    if kucuk.endswith((".xlsx", ".xlsm", ".xlam", ".docx", ".pptx")):
        out = []
        with zipfile.ZipFile(yol) as z:
            for n in z.namelist():
                if not n.endswith(".xml") or re.search(r"(^|/)(styles|theme|_rels|app|core|\[Content)", n):
                    continue
                x = z.read(n).decode("utf-8", "replace")
                if n.endswith("workbook.xml"):
                    out += [("sayfa adı", html.unescape(m)) for m in re.findall(r'<sheet [^>]*?name="([^"]*)"', x)]
                out += [(n.split("/")[-1], html.unescape(m)) for m in re.findall(r"<(?:\w+:)?(?:t|v)(?: [^>]*)?>([^<]+)</", x)]
                for f in re.findall(r"<(?:f|formula1|formula|definedName)(?: [^>]*)?>([^<]+)</", x):
                    out += [(n.split("/")[-1] + " formül", m) for m in re.findall(r'"([^"]{2,})"', html.unescape(f))]
                out += [(n.split("/")[-1], html.unescape(m)) for m in re.findall(r'(?:prompt|error|promptTitle|errorTitle|formatCode)="([^"]+)"', x)]
        return out
    if kucuk.endswith((".csv", ".tsv", ".txt", ".md", ".json", ".html", ".svg", ".ics", ".sql", ".yaml", ".yml")):
        with open(yol, encoding="utf-8-sig", errors="replace") as f:
            metin = f.read()
        if kucuk.endswith((".html", ".svg")):
            metin = html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"(?s)<(script|style)\b.*?</\1>|<!--.*?-->", "", metin)))
        return [(f"satır {i}", x) for i, x in enumerate(metin.splitlines(), 1) if x.strip()]
    return []


def dosya_secici(sayfa, eylem, sure=4000):
    """Eylemi yapar, açılan dosya seçiciyi döndürür; `sure` ms içinde açılmazsa None (düğme seçici açmıyor). Yakalama kurulamazsa hata.

    `with sayfa.expect_file_chooser(): tikla()` yarışa açıktır: Playwright yakalama isteğini yanıtını beklemeden yollar, yüklü makinede
    tıklama ondan önce işlenir, düğme tıklanır ama olay gelmez (27 Aralık 2026: 80 denemede 23). Dinleyici önce kurulur, sayfaya
    eklenmeyen bir deneme girdisiyle çalıştığı görülür, sonra eylem yapılır."""
    gelen = []

    def dinle(secici):
        gelen.append(secici)
    sayfa.on("filechooser", dinle)
    try:
        for _ in range(100):
            sayfa.evaluate("() => { const i = document.createElement('input'); i.type = 'file'; i.click() }")
            sayfa.wait_for_timeout(20)
            if gelen:
                break
        else:
            raise Error("dosya seçici yakalanamıyor (deneme girdisi olay üretmedi)")
        sayfa.wait_for_timeout(50)   # deneme girdisinin geciken olayı eyleminki sanılmasın
        gelen.clear()
        eylem()
        for _ in range(max(1, sure // 20)):
            if gelen:
                return gelen[0]
            sayfa.wait_for_timeout(20)
        return None
    finally:
        sayfa.remove_listener("filechooser", dinle)


class Kosu:
    def __init__(self, tarayici, adres, ayar, tohum=None, adet=None):
        self.tohum, self.adet, self.gorulen, self.oturum = tohum, adet, set(), {}
        self.t, self.adres, self.ayar, self.bulgu, self.denenen = tarayici, adres.rstrip("/") + "/", ayar, [], 0
        self.dil_ek = ayar.get("diller", {"tr": "?lang=tr", "en": "?lang=en"})
        self.bekle = ayar.get("bekle_ms", 700)
        self.olcum = []   # kayma bölümünün her ölçümü (yeşilken de yazılır: sınıra ne kadar yakın olduğu görünsün)
        # Açılan her sayfanın yakalanmamış JS hatası (pageerror). Neden (25 Aralık 2026): Kıvılcım'da açılış bazı günler
        # "Cannot read properties of undefined" verdi; bu araç sayfayı on bir denetimde açtığı hâlde hatayı dinlemiyordu,
        # canlıda görsel fark testi buldu. Bilinen ve kabul edilen hata "sayfa_hatasi_yoksay" (düzenli ifade) ile geçilir.
        self.sayfa_hatalari = {}

    def ac(self, sayfa="", dil="tr", gorunum=None, salt_okuma=False):
        """Her deneme temiz tarayıcı bağlamında başlar."""
        g = gorunum or self.ayar.get("gorunum", [1280, 900])
        ortak = salt_okuma and self.ayar.get("ortak_oturum")   # yalnız bakan denetimler tek deneme alanını paylaşır (saatlik alan sınırı)
        b = self.t.new_context(storage_state=self.oturum.get(dil) if ortak else None, viewport={"width": g[0], "height": g[1]}, locale="tr-TR" if dil == "tr" else "en-US")
        s = b.new_page()
        s.on("pageerror", lambda e, s=s: self.sayfa_hatasi(s, e))
        s.set_default_timeout(self.ayar.get("sure_asimi_ms", 8000))
        s.goto(self.adres + self.ayar.get("yol", "") + self.dil_ek.get(dil, "") + sayfa)
        s.wait_for_timeout(self.bekle)
        if not (ortak and dil in self.oturum):
            self.adimlar(s, self.ayar.get("hazirla", []))
            if ortak:
                self.oturum[dil] = b.storage_state()
        return s

    def adimlar(self, s, liste):
        for a in liste:
            (tur, d), = a.items()
            if tur == "tikla":
                s.locator(d).first.click()
            elif tur == "yaz":
                s.locator(d[0]).first.fill(d[1])
            elif tur == "sec":
                s.locator(d[0]).first.select_option(d[1])
            elif tur == "isaretle":
                s.locator(d).first.check()
            elif tur == "git":
                s.evaluate("h => { location.hash = h }", d)
            elif tur == "js":
                try:
                    s.evaluate(d)
                except Error as e:   # sayfayı yenileyen adım kendi bağlamını kapatır: hata değil, yeni sayfa beklenir
                    if "Execution context was destroyed" not in str(e):
                        raise
                    s.wait_for_load_state()
            elif tur == "ac_hepsi":
                s.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
            elif tur == "bekle":
                s.wait_for_timeout(d)
                continue
            else:
                raise ValueError(f"bilinmeyen adım: {tur}")
            s.wait_for_timeout(self.ayar.get("adim_ms", 250))

    def ekle(self, tur, ad, ileti):
        self.bulgu.append(f"[{tur}] {ad}: {ileti}")

    def sayfa_hatasi(self, s, e):
        ileti = (str(e).splitlines() or ["?"])[0][:200]
        if not any(re.search(y, ileti) for y in self.ayar.get("sayfa_hatasi_yoksay", [])):
            self.sayfa_hatalari.setdefault(ileti, s.url.replace(self.adres, "/"))

    def sayfa_hatalarini_yaz(self):
        for ileti, yer in self.sayfa_hatalari.items():
            self.ekle("sayfa-hatasi", yer, ileti)
        self.sayfa_hatalari = {}

    def esit(self, k):
        degerler = {}
        for y in k["kaynaklar"]:
            s = self.ac(y.get("sayfa", ""))
            self.adimlar(s, y.get("adimlar", []))
            ad = y.get("ad") or y.get("sayfa") or "açılış"
            if "js" in y:
                v = s.evaluate(y["js"])
            else:
                m = re.search(y["desen"], s.evaluate(METIN))
                v = sayi(m[1], "tr") if m else None
            s.context.close()
            if v is None:
                return self.ekle("esit", k["ad"], f"{ad}: değer ekranda bulunamadı")
            degerler[ad] = float(v)
        if max(degerler.values()) - min(degerler.values()) > k.get("tolerans", 0):
            self.ekle("esit", k["ad"], " ≠ ".join(f"{a} {v:g}" for a, v in degerler.items()))

    def dil(self, k):
        k = {"sayfa": k} if isinstance(k, str) else k
        sonuc = {}
        for d in ("tr", "en"):
            s = self.ac(k.get("sayfa", ""), d, salt_okuma=True)
            self.adimlar(s, k.get("adimlar", []))
            s.wait_for_timeout(k.get("bekle", 0))
            sonuc[d] = sayilar(s.evaluate(METIN), d, self.ayar.get("dil_yoksay", []) + k.get("yoksay", []))
            s.context.close()
        if not sonuc["tr"]:
            return self.ekle("dil", k.get("sayfa", ""), "Türkçe ekranda hiç sayı yok; sayfa açılmamış olabilir")
        tr, en = sonuc["tr"] - sonuc["en"], sonuc["en"] - sonuc["tr"]
        if sum(tr.values()) + sum(en.values()) > k.get("izin", 0):
            yaz = lambda c: ", ".join(f"{v:g}" + (f"×{n}" if n > 1 else "") for v, n in sorted(c.items())[:12]) or "yok"
            self.ekle("dil", k.get("ad") or k.get("sayfa") or "açılış", f"yalnız Türkçede: {yaz(tr)} · yalnız İngilizcede: {yaz(en)}")

    def gecersiz(self, k):
        for deger in k["degerler"]:
            s = self.ac(k.get("sayfa", ""))
            self.adimlar(s, k.get("adimlar", []))
            onceki = set(s.evaluate(METIN).splitlines())
            alan = s.locator(k["alan"]).first
            # :invalid yetmez: min="1" olan alana 0 yazılınca alan geçersizdir ama form gönderilmezse kimseye söylenmez.
            # Tarayıcının balonu yalnız "invalid" olayı doğunca görünür.
            s.evaluate("() => { window.__balon = 0; document.addEventListener('invalid', () => window.__balon++, true) }")
            alan.fill(deger)
            if "gonder" in k:
                s.locator(k["gonder"]).first.click()
            else:
                alan.press("Tab")
            s.wait_for_timeout(k.get("bekle", self.bekle))
            tarayici = s.evaluate("() => window.__balon > 0") or (
                alan.count() and alan.get_attribute("aria-invalid") == "true")
            yeni = [x for x in s.evaluate(METIN).splitlines() if x.strip() and x not in onceki]
            if not tarayici and not any(re.search(k.get("uyari", UYARI), x, re.I) for x in yeni):
                self.ekle("gecersiz", k["ad"], f"{deger!r} uyarısız kabul edildi; ekranda değişen: {(' | '.join(yeni) or 'hiçbir şey')[:160]}")
            s.context.close()

    def taslak(self, k):
        for olay in k.get("olaylar", ["yenile", "dil"]):
            s = self.ac(k.get("sayfa", ""))
            s.on("dialog", lambda d: d.accept())
            self.adimlar(s, k.get("adimlar", []))
            uyardi = []
            s.on("dialog", lambda d: uyardi.append(d.type))
            alan = s.locator(k["alan"]).first
            try:
                alan.click(timeout=5000)
            except Error:   # renklendirme katmanı (pre) üstteyse: kullanıcının tıklaması da alana gider, odak verilir
                alan.focus()
            s.keyboard.type(k["deger"])
            s.wait_for_timeout(k.get("bekle", self.bekle))
            if olay == "yenile":
                s.reload()
            elif olay == "dil":
                s.locator(self.ayar["dil_dugmesi"]).first.click()
            else:
                self.adimlar(s, k["olay_adimlari"][olay])
            s.wait_for_timeout(self.bekle)
            self.adimlar(s, k.get("geri_don", []))
            alan = s.locator(k["alan"]).first
            v = alan.evaluate("e => e.value ?? e.innerText") if alan.count() else None
            if k["deger"] not in (v or "") and not uyardi:   # sormak da kabul; başlangıç kodu olan alanda yazılan, kodun içinde aranır
                self.ekle("taslak", k["ad"], f"'{olay}' sonrası yazılan kayboldu (alan: {v!r})")
            s.context.close()

    def rastgele(self, k):
        """Eylemler tohumlu sırayla; js eylemleri window.__r() ile aynı tohumdan sayı alır, bulgu aynen tekrarlanır."""
        tohum = self.tohum or k.get("tohum", 7)
        r = random.Random(tohum)
        s = self.ac(k.get("sayfa", ""))
        s.on("dialog", lambda d: d.accept())
        yapilan, bozulan, basarisiz = [], set(), collections.Counter()
        agirlik = [e.get("agirlik", 1) for e in k["eylemler"]]
        for adim in range((self.adet or k.get("adet", 25)) + 1):
            if adim:   # 0. adım: kurallar hiç iş yapılmadan önce de tutmalı
                e = r.choices(k["eylemler"], agirlik)[0]
                s.evaluate("t => { let x = t; window.__r = n => { x = (x * 48271) % 2147483647; return x % n } }", r.randrange(1, 2 ** 31 - 1))
                try:
                    sonuc = s.evaluate(e["js"]) if "js" in e else self.adimlar(s, e["adimlar"])
                    yapilan.append(e["ad"] + (f" ({sonuc})" if sonuc else ""))
                except Error:   # o an yapılamayan iş olağandır; hiç yapılamıyorsa aşağıda bulgu olur
                    basarisiz[e["ad"]] += 1
                    continue
            for kural in k["kurallar"]:
                v = s.evaluate(kural["js"])
                if v is not True and kural["ad"] not in bozulan:
                    bozulan.add(kural["ad"])
                    self.ekle("rastgele", kural["ad"], f"{v} · tohum {tohum}, adım {adim}: " + (" → ".join(yapilan[-6:]) or "daha iş yapılmadan"))
        tam = {a for a, n in basarisiz.items() if not any(y.startswith(a) for y in yapilan)}
        if tam:
            self.ekle("rastgele", "eylem hiç yapılamadı", ", ".join(sorted(tam)))
        s.context.close()

    def duzen(self, k):
        """Bir ekranı iki dilde ve iki genişlikte gezer. Ayarda yalnız sayfa yazmak yeter."""
        k = {"sayfa": k} if isinstance(k, str) else k
        ad, haric = k.get("ad") or k.get("sayfa") or "açılış", k.get("haric", self.ayar.get("duzen_haric", ""))
        for d in k.get("diller", self.ayar.get("duzen_diller", list(self.dil_ek))):
            for en, boy in k.get("gorunumler", [[360, 780], [1366, 900]]):
                s = self.ac(k.get("sayfa", ""), d, (en, boy), True)
                s.on("dialog", lambda p: p.accept())
                self.adimlar(s, k.get("adimlar", []))
                # Hata kutusu en başta okunur: aşağıdaki denetimler (tekerlek, uzun sözcük) alanlara dokunur ve kendi hatasını doğurabilir.
                hata_haric = ", ".join(x for x in (haric, k.get("hata_haric", self.ayar.get("hata_haric", ""))) if x)
                bulunan = [("hata kutusu", x) for x in s.evaluate(HATA_KUTUSU, hata_haric)]
                bulunan += [("taşma", x) for x in s.evaluate(TASMA, haric)] + [("kamera", x) for x in s.evaluate(KAMERA)]
                izin = set(k.get("artik_izin", self.ayar.get("artik_izin", [])))   # içerikte bilerek geçen sözcük (Python dersinde NaN)
                bulunan += [("ekranda kalmış artık", x) for x in sorted({m[0] for m in ARTIK.finditer(s.evaluate(METIN_HARIC, haric))} - izin)]
                bulunan += [("yazısız ölçek değeri", x) for x in s.evaluate(OLCEK, k.get("olcek_haric", self.ayar.get("olcek_haric", "")))]
                bulunan += [("tekerlekle değişen sayı", x) for x in self.tekerlek(s, haric)]
                s.evaluate("() => { document.activeElement.blur(); scrollTo(0, document.documentElement.scrollHeight) }")
                s.wait_for_timeout(120)
                orten = s.evaluate(ORTEN, haric)
                if orten:   # birkaç saniyede kaybolan bildirim örtmüş sayılmaz
                    s.wait_for_timeout(6000)
                    orten = [x for x in s.evaluate(ORTEN, haric) if x in orten]
                bulunan += [("örtülen içerik", x) for x in orten]
                if en <= 500:
                    bulunan += [("çek/seç", x) for x in self.cek_sec(s)]
                    if k.get("uzun", True):
                        bulunan += [("uzun sözcük taşması", x) for x in self.uzun(s, haric)]
                s.context.close()
                yeni = collections.defaultdict(list)
                for tur, ileti in bulunan:   # aynı öğenin aynı sorunu başka ekran, dil ya da genişlikte yeniden yazılmaz
                    oz = (tur, ad if tur == "taşma" else "", re.sub(r'"[^"]*"|\d+(\.\d+)?', "", ileti) if tur != "yazısız ölçek değeri" else ileti)
                    if oz not in self.gorulen:
                        self.gorulen.add(oz)
                        yeni[tur].append(ileti)
                for tur, x in yeni.items():
                    self.ekle("duzen", ad, f"{tur} ({d}, {en} px): " + " · ".join(x[:4]) + (f" · ve {len(x) - 4} öğe daha" if len(x) > 4 else ""))

    def uzun(self, s, haric):
        """Telefonda her yazı alanına boşluksuz uzun sözcük: alanın kendisi, canlı önizleme, arama sonucu ya da hata iletisi
        sayfayı yana taşırmamalı, kutusunda kesilmemeli. Önceden taşan öğe yeniden sayılmaz (yukarıda taşma olarak yazıldı)."""
        s.evaluate("() => scrollTo(0, 0)")
        once = set(s.evaluate(TASMA, haric))
        if not s.evaluate(UZUN_YAZ, [haric, UZUN]):
            return []
        s.wait_for_timeout(self.ayar.get("adim_ms", 250))
        return [x for x in s.evaluate(TASMA, haric) if x not in once]

    def iki_sekme(self, k):
        """Aynı tarayıcıda iki sekme açık: A bir iş kaydeder, eski hâli gösteren B sonra başka bir iş kaydeder.
        A'nın işi kaybolmamalı (19 Aralık 2026: yedi projede son yazan sekme öbürünün ilerlemesini siliyordu).
        Ayar: {"ad", "sayfa", "a": [adımlar], "b": [adımlar], "kontrol": "js: true ya da neden"}; kontrol yeni açılan sekmede koşar."""
        s = self.ac(k.get("sayfa", ""))
        s.on("dialog", lambda d: d.accept())
        b = s.context.new_page()
        b.on("dialog", lambda d: d.accept())
        b.goto(s.url)
        b.wait_for_timeout(self.bekle)
        self.adimlar(b, k.get("hazirla_b", []))
        self.adimlar(s, k["a"])
        s.wait_for_timeout(k.get("bekle", self.bekle))
        self.adimlar(b, k["b"])
        b.wait_for_timeout(k.get("bekle", self.bekle))
        c = s.context.new_page()
        c.goto(s.url)
        c.wait_for_timeout(self.bekle)
        self.adimlar(c, k.get("geri_don", []))
        v = c.evaluate(k["kontrol"])
        if v is not True:
            self.ekle("iki_sekme", k["ad"], f"ilk sekmenin işi ikinci sekmenin kaydından sonra kayboldu: {v}")
        s.context.close()

    def tekerlek(self, s, haric):
        """Sayı alanı odaktayken sayfayı kaydıran kullanıcı, yazdığı değeri fark etmeden değiştirmemeli."""
        bozuk = []
        for a in s.locator("input[type=number]:visible").all()[:12]:
            try:
                if a.evaluate("(e, h) => e.disabled || e.readOnly || !!(h && e.closest(h))", haric):
                    continue
                a.scroll_into_view_if_needed(timeout=1500)
                eski = a.input_value()
                a.evaluate("e => { const x = Number(e.min || 0), y = Number(e.max || x + 10); if (e.value === '') { e.value = Math.round((x + y) / 2) } e.focus({preventScroll: true}) }")
                once = a.input_value()
                a.hover(timeout=1500)
                s.mouse.wheel(0, 120)
                s.wait_for_timeout(60)
                if a.input_value() != once:
                    bozuk.append(a.evaluate("e => e.id ? '#' + e.id : e.getAttribute('aria-label') || e.name || Object.values(e.dataset).join('.')") + f": {once} → {a.input_value()}")
                a.evaluate("(e, v) => { e.value = v }", eski)
            except Error:   # alan o sırada yeniden çizilmiş ya da örtülü: örtülme ayrıca denetleniyor
                continue
        return bozuk

    def cek_sec(self, s):
        sorun = []
        for d in s.locator("button:visible, label:visible, [role=button]:visible").all():
            yazi = ""
            try:
                if not d.is_visible() or not d.is_enabled():   # önceki tıklama ekranı değiştirmiş olabilir
                    continue
                yazi = " ".join(d.evaluate(YAZI, timeout=1000).split())
                cek, sec = re.search(CEK, yazi, re.I), re.search(SEC, yazi, re.I)
                if len(yazi) > 60 or bool(cek) == bool(sec):
                    continue
                f = dosya_secici(s, lambda: d.click(timeout=3000))
                if f is None:   # dosya alanı açmayan düğme (ör. kendi kamera ekranı): bu kuralın konusu değil
                    continue
                kamera = f.element.get_attribute("capture") is not None
                if kamera != bool(cek):
                    sorun.append(f"\"{yazi}\" {'kamerayı' if kamera else 'dosya seçiciyi'} açıyor")
            except Error as e:   # sessizce geçilirse denetim yapılmamışken yeşil görünür
                sorun.append(f"\"{yazi or 'düğme'}\" denetlenemedi: {str(e).splitlines()[0][:80]}")
        return sorun

    def bos(self, k):
        s = self.ac(k.get("sayfa", ""))
        s.on("dialog", lambda d: d.accept())
        self.adimlar(s, k.get("adimlar", []))
        oku = lambda: json.dumps(s.evaluate(k["degismez"]), sort_keys=True)
        onceki, once = set(s.evaluate(METIN).splitlines()), oku()
        s.evaluate("() => { window.__balon = 0; document.addEventListener('invalid', () => window.__balon++, true) }")
        g = s.locator(k["gonder"]).first
        kapali = g.is_disabled()
        if not kapali:
            g.click()
        s.wait_for_timeout(k.get("bekle", self.bekle))
        sonra = oku()
        if sonra != once:
            self.ekle("bos", k["ad"], f"hiç dokunulmadan kaydedildi ya da sonuç üretti: {once[:60]} → {sonra[:60]}")
        yeni = [x for x in s.evaluate(METIN).splitlines() if x.strip() and x not in onceki]
        if sonra == once and not kapali and not s.evaluate("() => window.__balon > 0") and not any(re.search(k.get("uyari", UYARI), x, re.I) for x in yeni):
            self.ekle("bos", k["ad"], "kaydetmedi ama nedenini de söylemedi")
        s.context.close()

    def dosya(self, k):
        for d in k.get("diller", list(self.dil_ek)):
            s = self.ac(k.get("sayfa", ""), d)
            s.on("dialog", lambda p: p.accept())
            self.adimlar(s, k.get("adimlar", []))
            with s.expect_download(timeout=k.get("sure_ms", 30000)) as f:
                s.locator(k["indir"]).first.click()
            ad, yol = f.value.suggested_filename, f.value.path()
            for x in dosya_sorunlari(yol, ad, k.get("metin_kalsin", [])):
                self.ekle("dosya", k["ad"], f"{d} · {ad}: {x}")
            s.context.close()

    def turkce(self, k):
        """Bütün İngilizce ekranlar (duzen listesi) ve indirilen her dosya (dosya listesi). Kullanıcının yazdığı ya da özel ad olan metin
        izin / haric ile ya da öğede translate="no" ile dışarıda bırakılır. 23 Aralık 2026: Bütçe Sapma'nın İngilizce raporunda
        başlıklar İngilizce, örnek adlar ve ayar ekranı Türkçeydi; testler yalnız başlıklara ve sayılara bakıyordu."""
        if "en" not in self.dil_ek:
            return self.ekle("turkce", "ayar", 'İngilizce sürüm yoksa "yok": {"turkce": "neden"} yazın')
        yer_adi, kisi_adi = evren_adlari(self.ayar.get("_klasor", "."), k.get("evren"))
        izin, haric = [*IZINLI, *k.get("izin", []), *yer_adi], k.get("haric", "")
        kisi = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, kisi_adi)) + r")(?!\w)") if kisi_adi else None
        sozcuk, bulunan = set(), collections.OrderedDict()

        def bak(yer, ciftler):
            for alt, yazi in ciftler:
                m = kisi and kisi.search(yazi)   # "Kaan Aydemir": Türkçe harfi olmayan ad da bulunur
                if kalan := (m[0] if m else turkce_mi(yazi, sozcuk, izin)):
                    bulunan.setdefault(yazi.strip()[:80], (f"{yer} · {alt}", kalan))
        ekranlar = k.get("ekranlar") or self.ayar.get("duzen") or [""]   # en azından açılış
        for e in ekranlar:
            e = {"sayfa": e} if isinstance(e, str) else e
            if "en" not in e.get("diller", self.ayar.get("duzen_diller", ["en"])):
                continue
            s = self.ac(e.get("sayfa", ""), "en", salt_okuma=True)
            s.on("dialog", lambda p: (bak(e.get("ad", "ileti"), [("ileti kutusu", p.message)]), p.accept()))
            try:
                self.adimlar(s, e.get("adimlar", []))
            except Error as h:   # öteki ekranlar yine taranır
                self.ekle("turkce", e.get("ad") or e.get("sayfa") or "açılış", "ekran açılamadı: " + str(h).splitlines()[0])
                s.context.close()
                continue
            r = s.evaluate(GORUNEN, haric)
            sozcuk |= set(r["sozcuk"])
            bak(e.get("ad") or e.get("sayfa") or "açılış", r["metin"])
            s.context.close()
        for d in self.ayar.get("dosya", []):
            if "en" not in d.get("diller", list(self.dil_ek)) or d.get("turkce") is False:
                continue
            s = self.ac(d.get("sayfa", ""), "en")
            s.on("dialog", lambda p: p.accept())
            self.adimlar(s, d.get("adimlar", []))
            try:
                with s.expect_download(timeout=d.get("sure_ms", 30000)) as f:
                    s.locator(d["indir"]).first.click()
            except Error as h:
                self.ekle("turkce", d.get("ad", d["indir"]), "dosya indirilemedi: " + str(h).splitlines()[0])
                s.context.close()
                continue
            ad = f.value.suggested_filename
            bak(f"indirilen {ad}", [("dosya adı", re.sub(r"[_\-.]", " ", ad))] + dosya_metinleri(f.value.path(), ad))
            s.context.close()
        for yazi, (yer, kalan) in list(bulunan.items())[:k.get("en_cok", 40)]:
            self.ekle("turkce", yer, f"“{kalan}” · {yazi!r}")
        if len(bulunan) > k.get("en_cok", 40):
            self.ekle("turkce", "toplam", f"{len(bulunan)} ayrı metin Türkçe kalmış")

    def kayma(self, k):
        """Açılış adresini telefonda (412×823, dokunmatik; her dilde) ve masaüstünde (1280×900, ilk dil) yavaş ağ ve 4× yavaş
        işlemciyle açar. Kayma (CLS, kullanıcı girdisiyle gelenler hariç) toplamı ve LCP zamanı ölçülür; hazirla adımları
        koşmaz (ölçülen ilk açılıştır). Ortak geri bildirim düğmesi üst çubuğa yer tutucusuz giriyorsa da bulgudur. Ayar: {"bekle": "seçici", "cls": 0.1, "lcp": 2500, "gerekce": "…", "sayfa": "", "diller": []}."""
        sorun = kayma_ayari(k)
        if sorun:
            return self.ekle("kayma", "ayar", sorun)
        cls_sinir, lcp_sinir = k.get("cls", KAYMA_CLS), k.get("lcp", KAYMA_LCP)
        diller = k.get("diller", list(self.dil_ek) or ["tr"])
        ad = k.get("ad") or k.get("sayfa") or "açılış"
        for en, boy, d in [(412, 823, x) for x in diller] + [(1280, 900, diller[0])]:
            tel = en < 500
            b = self.t.new_context(viewport={"width": en, "height": boy}, is_mobile=tel, has_touch=tel, locale="tr-TR" if d == "tr" else "en-US")
            try:
                s = b.new_page()
                for desen in k.get("engelle", ["**/olcum.ysfdurak.com/**"]):   # ortak ölçüm servisi testte çağrılmaz
                    s.route(desen, lambda r: r.abort())
                s.add_init_script(KAYMA_DINLE)
                c = b.new_cdp_session(s)
                c.send("Network.enable")
                c.send("Network.emulateNetworkConditions", KAYMA_AG)
                c.send("Emulation.setCPUThrottlingRate", {"rate": KAYMA_ISLEMCI})
                sure = k.get("sure_ms", 90000)
                s.goto(self.adres + self.ayar.get("yol", "") + self.dil_ek.get(d, "") + k.get("sayfa", ""), timeout=sure)
                if k.get("bekle"):
                    s.wait_for_selector(k["bekle"], timeout=sure)   # ilk gerçek içerik (veri, ilk sonuç) çizildi
                else:
                    s.wait_for_load_state("load", timeout=sure)
                    s.wait_for_timeout(500)
                s.wait_for_timeout(k.get("dinle_ms", 1500))   # geç gelen yazı tipi, görsel, alt bilgi kayması da sayılsın
                kaymalar, lcpler = s.evaluate("window.__k"), s.evaluate("window.__l")
                if s.evaluate(GB_YER):   # düğme var: yerini bulması beklenir (yükten 600 ms sonra, yavaş işlemcide daha geç)
                    try:
                        s.wait_for_function(GB_YER + "?.yer", timeout=10000)
                    except Exception:
                        pass
                gb = s.evaluate(GB_YER)
            finally:
                b.close()
            cls = sum(x["v"] for x in kaymalar)
            lcp = lcpler[-1] if lcpler else {"t": 0, "el": "?"}
            yer = f"{ad} ({d}, {en} px)"
            if gb and gb["yer"] in GB_CUBUK and not gb["yuvada"]:
                self.ekle("kayma", yer, f"geri bildirim düğmesi açılıştan sonra üst çubuğa giriyor (biçim: {gb['yer']}); yanındaki öğeler kayar. "
                          "Çubuğa <span data-geri-bildirim-yer></span> koyun ve CSS ile 40×40 yer ayırın (sablonlar/geri-bildirim/README)")
            elif gb and gb["yer"] == "yuva" and not gb["gorunur"]:
                self.ekle("kayma", yer, "geri bildirim yer tutucusu bu genişlikte görünmüyor; düğme kullanıcıya hiç çıkmıyor")
            self.olcum.append(f"{yer}: CLS {cls:.3f}" + (f", LCP {lcp['t']:.0f} ms ({lcp['el']})" if tel else ""))
            if cls > cls_sinir:
                en_buyuk = max(kaymalar, key=lambda x: x["v"])
                self.ekle("kayma", yer, f"CLS {cls:.3f} > {cls_sinir:g}; en büyük kayma {en_buyuk['v']:.3f}: "
                          + (" · ".join(en_buyuk["n"][:4]) or "kaynak öğe bildirilmedi") + f" ({len(kaymalar)} kayma)")
            if tel and lcp["t"] > lcp_sinir:
                self.ekle("kayma", yer, f"LCP {lcp['t']:.0f} ms > {lcp_sinir:g} ms; LCP öğesi {lcp['el']}"
                          + (f" (ondan önceki aday: {lcpler[-2]['el']} {lcpler[-2]['t']:.0f} ms)" if len(lcpler) > 1 else ""))

    def kos(self, yalniz=None):
        for tur in TURLER:
            if yalniz and tur != yalniz:
                continue
            liste = self.ayar.get(tur, [])
            if tur == "turkce":
                if tur in self.ayar.get("yok", {}) or "en" not in self.dil_ek:
                    continue
                liste = [liste] if isinstance(liste, dict) else liste or [{}]
                if not yalniz and liste[0].get("ayri_kosu"):   # İngilizce demo ayrı derlemede (ör. ivme-en): iş akışı orada --yalniz turkce ile koşar
                    self.olcum.append("turkce: ayrı koşuda, " + liste[0]["ayri_kosu"])
                    continue
            if tur == "kayma":   # geçiş kuralı: ayarı olmayan proje varsayılan sınırlarla ölçülür; kapatmak "yok" ile
                if tur in self.ayar.get("yok", {}):
                    continue
                liste = (liste if isinstance(liste, list) else [liste]) or [{}]
            for k in liste:
                self.denenen += 1
                try:
                    getattr(self, tur)(k)
                except Error as e:   # adım tamamlanamadı: ekran değişmiş ya da bozulmuş, sessiz geçilmez
                    self.ekle(tur, k if isinstance(k, str) else k.get("ad", k.get("sayfa", "?")), "adım tamamlanamadı: " + str(e).splitlines()[0])
        self.sayfa_hatalarini_yaz()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--adres", required=True)
    a.add_argument("--ayar", required=True)
    a.add_argument("--yalniz", choices=TURLER)
    a.add_argument("--tohum", type=int, help="rastgele bölümünün tohumu (gecede tarih verilir)")
    a.add_argument("--adet", type=int, help="rastgele bölümünün adım sayısı")
    a = a.parse_args()
    with open(a.ayar, encoding="utf-8") as f:
        ayar = json.load(f)
    ayar["_klasor"] = os.path.dirname(os.path.abspath(a.ayar))
    eksik = [t for t in ([a.yalniz] if a.yalniz else TURLER) if not ayar.get(t) and t not in ayar.get("yok", {}) and t not in ("kayma", "turkce")]   # bu ikisi ayarsız da koşar
    if eksik:
        print(f"Ayar eksik: {', '.join(eksik)}. Denetim yazın ya da \"yok\" altında nedenini belirtin.")
        return 2
    with sync_playwright() as p:
        t = p.chromium.launch()
        k = Kosu(t, a.adres, ayar, a.tohum, a.adet)
        k.kos(a.yalniz)
        t.close()
    for o in k.olcum:
        print(o if o.startswith("turkce") else "KAYMA " + o)
    for b in k.bulgu:
        print("BULGU", b)
    print(f"ÖZET {k.denenen} denetim · {len(k.bulgu)} bulgu")
    return 1 if k.bulgu else 0


if __name__ == "__main__":
    sys.exit(main())
