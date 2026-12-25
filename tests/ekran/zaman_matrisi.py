#!/usr/bin/env python3
"""Zaman matrisi: uygulamayı tek bir saatte değil, saate ve takvime bağlı mantığın kırıldığı anlarda açar.
Kaynak: ysfdurak.com/sablonlar/ekran-testleri/zaman_matrisi.py

Neden (25 Aralık 2026): PR testleri sabit saatte ve hep dolu veriyle koşuyordu; gece testi ve kullanıcı gerçek saatte.
Kıvılcım'ın günün karışımı 60 günün 30'unda yüklenmemiş oyunu seçip hata verdi (PR günü hatasız günlerden biriydi);
Arıza Defteri'nin "son 24 saat" panosu kayıpsız günde boş kaldı, yük senaryosu satır bekledi, gece her gün düştü;
Emanet gece yarısı geçerken kırmızıydı (#93), "bugün" UTC günüyle alınınca 00.00-03.00 arası bir gün geride kaldı.

Tarayıcının saati Playwright `clock.install` ile sabitlenir (Türkiye saat dilimi), denenen anlar:
  rastgele günler   tohumlu, tekrarlanabilir; varsayılan 16 gün (en az 14), tabanın ±1 yılı, günün rastgele saati
  takvim sınırları  ay sonu / ay başı, Şubat sonu, 30 çeken ay, yıl sonu / yılbaşı, artık gün
  gece yarısı       23:59 (sayfa açıkken saat 2 dk ileri alınır: gece yarısı geçerken) ve 00:01
  UTC gün farkı     Türkiye 01:30 (UTC'de hâlâ dün), aynı an UTC saat dilimli cihazda
  vardiya           her vardiya değişiminin 1 dk öncesi (geçişle) ve sonrası
  hafta             Pazartesi 00:01, Pazar 23:59 (geçişle)
  boş dönem         3 yıl sonrası (sunucu verisi yeniden üretilmez): döneme bağlı liste ve grafikler boş kalır; 5 yıl öncesi
  şu an             karşılaştırma için gerçek saat

Her anda her ekranda: sayfa hatası, konsol hatası, okuma isteğinde 4xx (her istekte 5xx), görünen hata kutusu,
ekranda "Invalid Date"/NaN/undefined, eksi süre ("-2,5 saat"), ayardaki kurallar. Boş dönem: `donemli` listesindeki
alan boşsa boş durum metni görünmeli (Pareto boş çizilip hiçbir şey yazmıyorsa bulgu).

Sunucu saati: uygulamanın test sunucusu saat enjeksiyonu destekliyorsa `sunucu` ayarı her andan önce onu çağırır
(`adres`: GET, {iso}, {epoch} ve {uret} yerine konur, {uret} boş dönem anında 0: veri yeniden üretilmez; `baslik`: her isteğe
ISO anı başlık olarak eklenir; `sifirla`: en sonda çağrılır). Örnek: Arıza Defteri `tests/ekran/sunucu.js` › /__test/saat.

Kullanım: python3 zaman_matrisi.py --adres http://127.0.0.1:8000/ --ayar tests/ekran/ekran.json [--tohum N] [--taban 2026-12-25] [--an 2026-12-31T23:59]
Ayar `ekran.json`'un `zaman` bölümüdür; yoksa ekranlar `duzen` listesinden alınır. Uygulanamıyorsa `"yok": {"zaman": "neden"}`.
Biçim README.md › Zaman matrisi. Bulgu varsa çıkış kodu 1, ayar hatasında 2. Python sunucu testleri `anlar()` işlevini içe aktarabilir.
"""
import argparse
import calendar
import concurrent.futures
import datetime as dt
import json
import os
import random
import re
import sys
import urllib.parse
import urllib.request
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

try:
    from playwright.sync_api import Error, sync_playwright
except ImportError:   # anlar() Playwright olmadan da kullanılır
    Error = sync_playwright = None

TR = "Europe/Istanbul"
GUNLER = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
VARDIYALAR = ("08:00", "16:00", "00:00")
# Ekranda kalan tarih/sayı artığı: tarih hesabı bozulunca ilk görünen budur
ARTIK = re.compile(r"Invalid Date|Geçersiz Tarih|\bNaN\b|\bundefined\b|\[object Object\]")
# Eksi süre: üretim anını geçen demo kaydı, tek uçlu zaman penceresi (Emanet: gece "-2,5 saat")
EKSI_SURE = re.compile(r"(?<![\w.,])[-−]\s?\d+(?:[.,]\d+)?\s?(?:sa|saat|dk|dakika|gün|hafta|ay|yıl|sn|saniye|hours?|hrs?|mins?|minutes?|days?|weeks?|months?|years?)\b", re.I)
BOS_METIN = r"yok|boş|bulunamadı|kayıt (yok|bulunmadı)|veri (yok|bulunmadı)|henüz|hiç|no (data|records?|entries|results)|nothing|empty|none yet"
DOLU = "tbody tr, li, svg rect, svg path, svg circle, svg line, canvas, img, .kart, .card, [data-deger]"

HATA_KUTUSU = r"""h => {
  const gor = e => e.checkVisibility ? e.checkVisibility({visibilityProperty: true, opacityProperty: true}) : e.offsetParent, out = [];
  const ad = /(^|[-_])(hata|error|err)([-_](kutusu|kutu|banner|note|box|msg|mesaji))?$/i, atla = e => h && e.closest(h);
  const yer = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + [...e.classList].map(c => '.' + c).join(''));
  const yaz = (e, t) => { t = t.replace(/\s+/g, ' ').trim(); if (t && !out.some(x => x[0].contains(e) || e.contains(x[0]))) out.push([e, yer(e) + ' ' + JSON.stringify(t.slice(0, 120))]) };
  for (const e of document.querySelectorAll('[role=alert], [class], [id]'))
    if ((e.getAttribute('role') === 'alert' || [e.id, ...e.classList].some(x => ad.test(x)) || e.matches('.alert.danger')) && !e.matches('input, select, textarea, button, label, svg, svg *') && !atla(e) && gor(e)) yaz(e, e.innerText || '');
  const js = /(^|[\s:(])[A-Za-z_$][\w$.]* is not (defined|a function)\b|Cannot read propert(y|ies) of|(^|[\s:])(Failed to fetch|NetworkError when)|Unexpected token .{1,20}JSON/;
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) { const e = n.parentElement;
    if (js.test(n.nodeValue) && !e.closest('pre, code, script, style, textarea, template, noscript') && !atla(e) && gor(e)) yaz(e, n.nodeValue) }
  return out.map(x => x[1]) }"""
METIN = """h => { if (!h) return document.body.innerText;
  const g = [...document.querySelectorAll(h)].map(e => [e, e.style.display]); g.forEach(([e]) => e.style.display = 'none');
  try { return document.body.innerText } finally { g.forEach(([e, d]) => e.style.display = d) } }"""
# Döneme bağlı alan: görünür mü, içinde veri öğesi var mı, yazısı ne (başlıklar hariç)
DONEM = """([kap, dolu]) => { const e = document.querySelector(kap); if (!e) return null;
  const gor = x => x.checkVisibility ? x.checkVisibility({visibilityProperty: true}) : x.offsetParent;
  if (!gor(e)) return {gorunur: false};
  const veri = [...e.querySelectorAll(dolu)].filter(x => !x.closest('thead, legend, .bos, [data-bos]')).length;
  const k = e.cloneNode(true); k.querySelectorAll('h1, h2, h3, h4, h5, h6, caption, thead, th, legend, button, script, style').forEach(x => x.remove());
  return {gorunur: true, veri, yazi: (k.textContent || '').replace(/\\s+/g, ' ').trim()} }"""


def _yerel(gun, saat, dilim=TR, saniye=0):
    h, m = map(int, saat.split(":"))
    return dt.datetime(gun.year, gun.month, gun.day, h, m, saniye, tzinfo=ZoneInfo(dilim))


def anlar(taban=None, tohum=20261225, gun_adedi=16, vardiyalar=VARDIYALAR, simdi=True):
    """Denenecek anlar: [{"ad", "an" (saat dilimli datetime), "dilim", "gecis" (sayfa açıkken 2 dk ileri alınır)}].
    Aynı taban ve tohum hep aynı listeyi verir. Python sunucu testleri de bu listeyle döner (saat enjeksiyonuyla)."""
    if gun_adedi < 14:
        raise ValueError("gun_adedi en az 14 olmalı: 60 günün 30'unda bozulan seçim 7 günde hiç görünmeyebilir")
    taban = taban or dt.datetime.now(ZoneInfo(TR)).date()
    r, out = random.Random(tohum), []
    ekle = lambda ad, an, gecis=False, dilim=TR, bos=False: out.append({"ad": ad, "an": an.astimezone(ZoneInfo(dilim)), "dilim": dilim, "gecis": gecis, "bos": bos})
    gunler = sorted(r.sample(range(-365, 366), gun_adedi))
    for i, f in enumerate(gunler, 1):
        g = taban + dt.timedelta(days=f)
        ekle(f"rastgele gün {i}", _yerel(g, f"{r.randrange(24):02d}:{r.randrange(60):02d}"))
    y, a = taban.year, taban.month
    ay_sonu = dt.date(y, a, calendar.monthrange(y, a)[1])
    ekle("ay sonu 23:59", _yerel(ay_sonu, "23:59"), True)
    ekle("ay başı 00:01", _yerel(ay_sonu + dt.timedelta(days=1), "00:01"))
    sub = dt.date(y, 2, calendar.monthrange(y, 2)[1])
    ekle("Şubat sonu 23:59", _yerel(sub, "23:59"), True)
    ekle("1 Mart 00:01", _yerel(dt.date(y, 3, 1), "00:01"))
    ekle("30 Nisan 23:59 (30 çeken ay)", _yerel(dt.date(y, 4, 30), "23:59"), True)
    ekle("yıl sonu 23:59", _yerel(dt.date(y, 12, 31), "23:59", saniye=0), True)
    ekle("yılbaşı 00:00:30", _yerel(dt.date(y + 1, 1, 1), "00:00", saniye=30))
    artik = next(z for z in range(y, y + 8) if calendar.isleap(z))
    ekle("artık gün 29 Şubat", _yerel(dt.date(artik, 2, 29), "12:00"))
    gy = taban + dt.timedelta(days=r.randrange(1, 60))
    ekle("gece yarısı -1 dk", _yerel(gy, "23:59"), True)
    ekle("gece yarısı +1 dk", _yerel(gy + dt.timedelta(days=1), "00:01"))
    ekle("UTC gün farkı (TR 01:30)", _yerel(gy, "01:30"))
    ekle("UTC saat dilimli cihaz (TR 01:30)", _yerel(gy, "01:30"), dilim="UTC")
    for v in vardiyalar:
        an = _yerel(gy, v)
        ekle(f"vardiya {v} -1 dk", an - dt.timedelta(minutes=1), True)
        ekle(f"vardiya {v} +1 dk", an + dt.timedelta(minutes=1))
    pzt = taban + dt.timedelta(days=(7 - taban.weekday()) % 7 or 7)
    ekle("Pazar 23:59", _yerel(pzt - dt.timedelta(days=1), "23:59"), True)
    ekle("Pazartesi 00:01", _yerel(pzt, "00:01"))
    # Sunucu verisi bu anda yeniden üretilmez ({uret}=0): bütün dönemler boş kalır, boş durum metni denenir
    ekle("boş dönem: 3 yıl sonra", _yerel(taban.replace(year=y + 3, day=min(taban.day, 28)), "10:00"), bos=True)
    ekle("5 yıl önce", _yerel(taban.replace(year=y - 5, day=min(taban.day, 28)), "10:00"))
    if simdi:
        ekle("şu an", dt.datetime.now(ZoneInfo(TR)))
    tekil = {}   # ay sonu Aralık'ta yıl sonudur, vardiya 00:00 gece yarısıdır: aynı an bir kez denenir, adları birleşir
    for z in out:
        k = (z["an"], z["dilim"])
        if k in tekil:
            tekil[k]["ad"] += " = " + z["ad"]
            tekil[k]["gecis"] = tekil[k]["gecis"] or z["gecis"]
        else:
            tekil[k] = z
    return list(tekil.values())


def an_yazisi(z):
    a = z["an"]
    return f"{a:%Y-%m-%d %H:%M} {GUNLER[a.weekday()]}" + ("" if z["dilim"] == TR else f" ({z['dilim']})")


def tek_an(metin):
    """--an 2026-12-31T23:59 → Türkiye saatinde tek an (geçişli: 23:59 ise gece yarısı da geçirilir)."""
    a = dt.datetime.fromisoformat(metin)
    a = a if a.tzinfo else a.replace(tzinfo=ZoneInfo(TR))
    return [{"ad": "verilen an", "an": a, "dilim": TR, "gecis": a.strftime("%H:%M") >= "23:58", "bos": False}]


VARSAYILAN_EKRAN = 4   # zaman.ekranlar yoksa duzen listesinin ilk dördü (38 an × 18 ekran PR'da 30 dk sürerdi)


def ekranlar(ayar):
    z = ayar.get("zaman") or {}
    liste = z.get("ekranlar") or (ayar.get("duzen") or [""])[:VARSAYILAN_EKRAN]
    return [{"sayfa": k} if isinstance(k, str) else k for k in liste]


def _eslesir(d, ekran):
    """donemli ya da kural bu ekranda mı: "ekran" (ad ya da sayfa) veya "sayfa" verilmediyse her ekranda."""
    hedef = d.get("ekran", d.get("sayfa"))
    return hedef is None or hedef in (ekran.get("ad"), ekran.get("sayfa"))


class Matris:
    def __init__(self, tarayici, adres, ayar):
        self.t, self.adres, self.ayar = tarayici, adres.rstrip("/") + "/", ayar
        self.z = ayar.get("zaman") or {}
        self.koken = "{0.scheme}://{0.netloc}".format(urlsplit(self.adres))
        self.bulgu = {}       # (ekran, ileti) -> [an yazısı]
        self.donem = {}       # donemli adı -> {"bos": n, "dolu": n, "gorunmedi": n}
        self.denenen = 0
        dil = self.dil = self.z.get("dil", "tr")
        self.locale = "tr-TR" if dil == "tr" else "en-US"

    def ekle(self, ekran, ileti, z):
        """Aynı bulgu (sayılar dışında) bütün anlarda tek satır: hangi anlarda görüldüğü listelenir."""
        anahtar = (ekran, re.sub(r"\d+", "#", ileti[:220]))
        self.bulgu.setdefault(anahtar, {"ileti": ileti[:220], "anlar": []})["anlar"].append(an_yazisi(z))

    def sunucu_saati(self, z):
        s = self.z.get("sunucu") or {}
        if s.get("adres"):
            u = s["adres"].format(iso=urllib.parse.quote(z["an"].isoformat()), epoch=int(z["an"].timestamp()), uret=0 if z.get("bos") else 1)
            urllib.request.urlopen(u if "://" in u else self.adres + u.lstrip("/"), timeout=10).read()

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
                except Error as e:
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

    def denetle(self, s, ekran, z, olay, once=None):
        """Bu ekranda, bu anda görülenler. olay: sayfa/konsol/istek dinleyicilerinin topladığı liste (boşaltılır).
        once verilirse (sınır geçişi) yalnız geçişten önce görülmeyen bulgular yazılır. Görülenler döner."""
        ad = (ekran.get("ad") or ekran.get("sayfa") or "açılış") + (" (sınır geçerken)" if once is not None else "")
        gorulen = []
        ekle = lambda _ad, ileti, _z: gorulen.append(ileti)
        for ileti in olay:
            ekle(ad, ileti, z)
        olay.clear()
        self._denetle(s, ekran, z, ekle, ad)
        for ileti in gorulen:
            if once is None or ileti not in once:
                self.ekle(ad, ileti, z)
        return gorulen

    def _denetle(self, s, ekran, z, ekle, ad):
        haric = ekran.get("haric", self.z.get("haric", self.ayar.get("duzen_haric", "")))
        try:
            for x in s.evaluate(HATA_KUTUSU, ", ".join(x for x in (haric, ekran.get("hata_haric", self.z.get("hata_haric", self.ayar.get("hata_haric", "")))) if x)):
                ekle(ad, "hata kutusu: " + x, z)
            metin = s.evaluate(METIN, haric)
        except Error as e:
            return ekle(ad, f"sayfa okunamadı: {str(e).splitlines()[0][:120]}", z)
        izin = set(self.z.get("artik_izin", self.ayar.get("artik_izin", [])))
        for m in sorted({m[0] for m in ARTIK.finditer(metin)} - izin):
            ekle(ad, f"ekranda {m!r}", z)
        eksi_izin = self.z.get("eksi_izin")
        for m in sorted({m[0] for m in EKSI_SURE.finditer(metin)}):
            if not (eksi_izin and re.search(eksi_izin, m)):
                ekle(ad, f"eksi süre {m!r}", z)
        for d in self.z.get("donemli", []):
            if not _eslesir(d, ekran):
                continue
            v = s.evaluate(DONEM, [d["kap"], d.get("dolu", DOLU)])
            say = self.donem.setdefault(d["ad"], {"bos": 0, "dolu": 0, "gorunmedi": 0})
            if not v or not v["gorunur"]:
                say["gorunmedi"] += 1
                if not v and ("ekran" in d or "sayfa" in d) and not d.get("gizlenebilir"):
                    ekle(ad, f"{d['ad']}: {d['kap']} sayfada yok (boş dönemde alanı kaldırmak yerine boş durum metni yazılır)", z)
                continue
            if v["veri"] and not re.search(d.get("bos_metin", BOS_METIN), v["yazi"], re.I):
                say["dolu"] += 1
                continue
            say["bos"] += 1
            if not re.search(d.get("bos_metin", BOS_METIN), v["yazi"], re.I):
                ekle(ad, f"{d['ad']}: dönem boş ama boş durum metni yok (yazı: {v['yazi'][:60]!r})", z)
        for k in self.z.get("kurallar", []):
            if not _eslesir(k, ekran):
                continue
            try:
                r = s.evaluate(k["js"], {"iso": z["an"].isoformat(), "gun": z["an"].astimezone(ZoneInfo(TR)).strftime("%Y-%m-%d"),
                                         "saat": z["an"].astimezone(ZoneInfo(TR)).strftime("%H:%M"), "dilim": z["dilim"], "ad": z["ad"]})
            except Error as e:
                r = f"kural çalışmadı: {str(e).splitlines()[0][:120]}"
            if r is not True:
                ekle(ad, f"kural {k['ad']}: {r}", z)

    def an_dene(self, z):
        self.sunucu_saati(z)
        g = self.ayar.get("gorunum", [1280, 900])
        b = self.t.new_context(viewport={"width": g[0], "height": g[1]}, locale=self.locale, timezone_id=z["dilim"])
        if (self.z.get("sunucu") or {}).get("baslik"):
            b.set_extra_http_headers({self.z["sunucu"]["baslik"]: z["an"].isoformat()})
        b.clock.install(time=z["an"])
        # Dışarı giden istek (ortak ölçüm servisi) saati sorulan uygulamanın değildir; boş yanıtla kapatılır
        for e in self.z.get("engelle", ["**/olcum.ysfdurak.com/**"]):
            b.route(e, lambda r: r.fulfill(status=204, body=""))
        olay = []
        izin_k = self.z.get("konsol_izin", [])
        izin_i = self.z.get("istek_izin", [])

        def konsol(m):
            if m.type == "error" and not m.text.startswith("Failed to load resource") and not any(re.search(x, m.text) for x in izin_k):
                olay.append("konsol hatası: " + m.text.splitlines()[0][:160])

        def yanit(r):
            yol = r.url[len(self.koken):] if r.url.startswith(self.koken) else None
            if yol is None or any(re.search(x, r.url) for x in izin_i):
                return
            if r.status >= 500 or (r.status >= 400 and r.request.method in ("GET", "HEAD")):
                olay.append(f"{r.request.method} {yol.split('?')[0]} → {r.status}")

        s = b.new_page()
        s.set_default_timeout(self.ayar.get("sure_asimi_ms", 8000))
        s.on("pageerror", lambda e: olay.append("sayfa hatası: " + (str(e).splitlines() or ["?"])[0][:160]))
        s.on("console", konsol)
        s.on("response", yanit)
        s.on("dialog", lambda d: d.accept())
        hazir = False
        try:
            for ekran in ekranlar(self.ayar):
                sayfa = ekran.get("sayfa", "")
                # Yalnız bir dilde olan ekran (duzen: "diller": ["en"]) kendi dilinin adresiyle açılır
                d = self.dil if self.dil in ekran.get("diller", [self.dil]) else ekran["diller"][0]
                hedef = self.adres + self.ayar.get("yol", "") + self.ayar.get("diller", {}).get(d, "") + (sayfa if not sayfa.startswith("/") else sayfa.lstrip("/"))
                ad = ekran.get("ad") or sayfa or "açılış"
                try:
                    if (self.z.get("sunucu") or {}).get("baslik"):   # önceki ekranın sınır geçişinden kalan başlık geri alınır
                        b.set_extra_http_headers({self.z["sunucu"]["baslik"]: z["an"].isoformat()})
                    s.goto(hedef)
                    s.wait_for_timeout(self.z.get("bekle_ms", self.ayar.get("bekle_ms", 700)))
                    if not hazir or self.z.get("her_ekranda_hazirla"):
                        self.adimlar(s, self.ayar.get("hazirla", []))
                        hazir = True
                        if sayfa.startswith("#"):
                            s.evaluate("h => { location.hash = h }", sayfa)
                            s.wait_for_timeout(self.ayar.get("adim_ms", 250))
                    self.adimlar(s, ekran.get("adimlar", []))
                    if ekran.get("bekle"):
                        s.wait_for_selector(ekran["bekle"])
                except Error as e:
                    olay.append(f"ekran açılamadı: {str(e).splitlines()[0][:140]}")
                self.denenen += 1
                once = self.denetle(s, ekran, z, olay)
                if z["gecis"] and self.z.get("gecis", True):
                    # Sayfa açıkken saat sınırı geçer: zamanlayıcılar çalışır, ekran kendini yeniler (Emanet #93)
                    if (self.z.get("sunucu") or {}).get("baslik"):   # sunucu da sınırı geçsin
                        b.set_extra_http_headers({self.z["sunucu"]["baslik"]: (z["an"] + dt.timedelta(minutes=2)).isoformat()})
                    try:
                        s.clock.fast_forward("02:00")
                    except Error as e:   # zamanlayıcıda atılan hata ileri alma çağrısından döner
                        m = re.search(r"Clock\.fast_forward: (.*)", str(e))
                        olay.append("sayfa hatası: " + (m[1] if m else str(e).splitlines()[0])[:160])
                    s.wait_for_timeout(300)
                    self.denetle(s, ekran, z, olay, once)
        finally:
            b.close()

    def kos(self, liste):
        for z in liste:
            self.an_dene(z)
        if (self.z.get("sunucu") or {}).get("sifirla"):
            u = self.z["sunucu"]["sifirla"]
            urllib.request.urlopen(u if "://" in u else self.adres + u.lstrip("/"), timeout=10).read()


def _parca(adres, ayar, liste):
    with sync_playwright() as p:
        t = p.chromium.launch()
        m = Matris(t, adres, ayar)
        m.kos(liste)
        t.close()
    return m.bulgu, m.donem, m.denenen


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--adres", required=True)
    a.add_argument("--ayar", required=True)
    a.add_argument("--tohum", type=int, help="rastgele günlerin tohumu (gecede tarih: --tohum $(date +%%Y%%m%%d))")
    a.add_argument("--taban", help="günlerin seçildiği yılın ortası (YYYY-AA-GG; varsayılan bugün, Türkiye)")
    a.add_argument("--an", help="yalnız bu anı dene (bulguyu tekrarlamak için): 2026-12-31T23:59")
    a.add_argument("--paralel", type=int, help="aynı anda kaç tarayıcı (varsayılan 4)")
    a.add_argument("--gun", type=int, help="rastgele gün sayısı (en az 14)")
    a = a.parse_args()
    with open(a.ayar, encoding="utf-8") as f:
        ayar = json.load(f)
    if "zaman" in ayar.get("yok", {}):
        print(f"ZAMAN atlandı: {ayar['yok']['zaman']}")
        return 0
    z = ayar.get("zaman") or {}
    if not z and not ayar.get("duzen"):
        print("Ayar eksik: zaman (ekranlar) ya da duzen listesi. Uygulanamıyorsa \"yok\": {\"zaman\": \"neden\"}.")
        return 2
    taban = dt.date.fromisoformat(a.taban) if a.taban else None
    tohum = a.tohum if a.tohum is not None else z.get("tohum", 20261225)
    try:
        liste = tek_an(a.an) if a.an else anlar(taban, tohum, a.gun or z.get("gun_adedi", 16), z.get("vardiyalar", VARDIYALAR))
    except ValueError as e:
        print(f"Ayar hatası: {e}")
        return 2
    # Anlar paralel tarayıcılarda denenir (bir açılış ~1 sn; 38 an × 9 ekran tek tarayıcıda 6 dk sürüyordu)
    n = max(1, min(a.paralel or z.get("paralel", 4), len(liste)))
    if (z.get("sunucu") or {}).get("adres") and n > 1:
        # Sunucunun saati tek: paralel anlar birbirinin saatini değiştirir, tarayıcı ile sunucu ayrı anlarda kalır
        # (25 Aralık 2026, Zimmet CI: 4 paralel tarayıcıda vardiya ekranında "-122381 dk"). Başlık yolu her istekte kendi anını taşır.
        print("NOT sunucu.adres ile saat sunucuda tek: anlar sırayla denenir (paralel için sunucu.baslik)")
        n = 1
    parcalar = [liste[i::n] for i in range(n)]
    m = Matris(None, a.adres, ayar)
    if n == 1:
        sonuclar = [_parca(a.adres, ayar, parcalar[0])]
    else:
        with concurrent.futures.ProcessPoolExecutor(n) as ex:
            sonuclar = list(ex.map(_parca, [a.adres] * n, [ayar] * n, parcalar))
    for bulgu, donem, denenen in sonuclar:
        m.denenen += denenen
        for k, v in bulgu.items():
            m.bulgu.setdefault(k, {"ileti": v["ileti"], "anlar": []})["anlar"] += v["anlar"]
        for k, v in donem.items():
            d = m.donem.setdefault(k, {"bos": 0, "dolu": 0, "gorunmedi": 0})
            for x in d:
                d[x] += v[x]
    for ad, s in sorted(m.donem.items()):
        print(f"DÖNEM {ad}: {s['dolu']} anda dolu, {s['bos']} anda boş" + (f", {s['gorunmedi']} anda görünmedi" if s["gorunmedi"] else ""))
        if not s["bos"]:
            print(f"UYARI {ad}: boş dönem hiç görülmedi; boş durum denenmedi (boş dönem anı ya da sunucu saati ayarı gerekir)")
    for (ekran, _), b in sorted(m.bulgu.items()):
        ans = sorted(set(b["anlar"]))
        her = " (her anda: saate bağlı değil, yine de hata)" if len(liste) > 1 and len(ans) >= len({an_yazisi(z) for z in liste}) else ""
        print(f"BULGU [zaman] {ekran}: {b['ileti']} — {len(ans)}/{len(liste)} anda{her}: {', '.join(ans[:6])}{' …' if len(ans) > 6 else ''}")
    tekrar = f"--an '{next(iter(m.bulgu.values()))['anlar'][0][:16].replace(' ', 'T')}'" if m.bulgu else ""
    if not z.get("ekranlar") and len(ayar.get("duzen") or []) > VARSAYILAN_EKRAN:
        print(f"NOT ekranlar duzen listesinin ilk {VARSAYILAN_EKRAN} ekranı; tarihe bağlı başka ekran varsa zaman.ekranlar'a yazın")
    print(f"ÖZET {len(liste)} an × {len(ekranlar(ayar))} ekran ({m.denenen} açılış) · {len(m.bulgu)} bulgu · tohum {tohum}"
          + (f" · taban {taban}" if taban else "") + (f" · tekrar: {tekrar}" if tekrar else ""))
    return 1 if m.bulgu else 0


if __name__ == "__main__":
    sys.exit(main())
