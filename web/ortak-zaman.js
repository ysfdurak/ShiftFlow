// Ortak çatı paket 3: tarih ve saat. Kaynak: ysfdurak.com/sablonlar/ortak-cati/zaman.mjs
// Kopya `esitle.sh` ile gelir, elle değişmez (tara.py → kopya-sapma). Python eşi: zaman.py (aynı vakalar: vakalar.json).
//
// "Bugün" iki türlüdür, karıştırılmaz:
//   trGunu()   sunucu ve ortak kayıt: Türkiye günü. UTC günü 00.00–03.00 arasında bir gün geridedir.
//   yerelGun() verisi kullanıcının cihazında kalan araç: cihazın günü (dosya adı, seri, sertifika tarihi).
// Gün "YYYY-AA-GG" metnidir; an, epoch milisaniyesidir.

export const SURUM = '1.0.0';
export const GUN_MS = 86_400_000;
const UC_SAAT = 3 * 3_600_000;

const iso = ms => new Date(ms).toISOString();
const iki = n => String(n).padStart(2, '0');

/**
 * Türkiye takvim günü. zaman: epoch ms ya da Date. Sabit UTC+3 (27 Mart 2016'dan beri; daha eski kış anlarında 1 saat fark
 * eder). Intl kullanılmaz: her çağrıda biçimleyici açmak yük testinde geri verilmeyen bellek biriktiriyordu.
 */
export function trGunu(zaman = Date.now()) {
  return iso(Number(zaman) + UC_SAAT).slice(0, 10);
}
/** Kullanıcının cihazındaki takvim günü (UTC günü değil). */
export function yerelGun(d = new Date()) { return `${String(d.getFullYear()).padStart(4, '0')}-${iki(d.getMonth() + 1)}-${iki(d.getDate())}`; }
/** Türkiye saati (0-23). */
export const trSaati = (zaman = Date.now()) => new Date(Number(zaman) + UC_SAAT).getUTCHours();
/** Gün + saat + dakika (Türkiye saati) → an. saat 24 = ertesi gün 00:00. */
export const trAni = (gun, saat = 0, dakika = 0) => Date.parse(`${gun}T00:00:00+03:00`) + (saat * 60 + dakika) * 60_000;
/** An → "2026-11-24T14:05:00+03:00". */
export const trIso = ms => (ms == null ? null : iso(ms + UC_SAAT).slice(0, 19) + '+03:00');

/** Takvimde olan gün mü? 30 Şubat hayır (Date.parse onu sessizce 2 Mart yapar). */
export const gunGecerli = g => typeof g === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(g)
  && !Number.isNaN(Date.parse(`${g}T00:00:00Z`)) && iso(Date.parse(`${g}T00:00:00Z`)).slice(0, 10) === g;
/** "2026-12-27" ya da "27.12.2026" → "2026-12-27"; takvimde yoksa ya da biçim farklıysa ("7.1.2027") null. */
export function gunOku(v) {
  const s = String(v ?? '').trim(), m = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(s);
  const g = m ? `${m[3]}-${m[2]}-${m[1]}` : s;
  return gunGecerli(g) ? g : null;
}
/** Gün → "27.12.2026" (en: "27/12/2026"); boşsa "–". */
export const gunYaz = (gun, dil = 'tr') => (gun ? [gun.slice(8, 10), gun.slice(5, 7), gun.slice(0, 4)].join(dil === 'en' ? '/' : '.') : '–');

export const gunEkle = (gun, n) => iso(Date.parse(`${gun}T12:00:00Z`) + n * GUN_MS).slice(0, 10);
/** b - a, gün. */
export const gunFarki = (a, b) => Math.round((Date.parse(`${b}T12:00:00Z`) - Date.parse(`${a}T12:00:00Z`)) / GUN_MS);
/** 0 pazar … 6 cumartesi. */
export const haftaGunu = gun => new Date(`${gun}T12:00:00Z`).getUTCDay();

/**
 * Aylık tekrar. hedefGun (1-31) kayıtta AYRI saklanır ve her adımda verilir; önceki sonuçtan türetilirse
 * 31 Ocak → 28 Şubat → 28 Mart diye kalıcı kayar. ayEkle('2027-02-28', 1, 31) → '2027-03-31'.
 */
export function ayEkle(gun, n, hedefGun = Number(gun.slice(8, 10))) {
  const toplam = Number(gun.slice(0, 4)) * 12 + Number(gun.slice(5, 7)) - 1 + n, yil = Math.floor(toplam / 12), ay = toplam % 12;
  const son = new Date(Date.UTC(yil, ay + 1, 0)).getUTCDate();
  return `${String(yil).padStart(4, '0')}-${iki(ay + 1)}-${iki(Math.min(hedefGun, son))}`;
}

/**
 * Anın ait olduğu vardiya günü: gün ilk vardiyanın saatinde başlar, gece yarısını aşan vardiya başladığı güne yazılır.
 * vardiyaGunu(24 Kasım 02:30, '07:00') → '…-11-23'.
 */
export function vardiyaGunu(zaman, gunBasi = '07:00') {
  const [s, d] = gunBasi.split(':').map(Number);
  return trGunu(Number(zaman) - (s * 60 + d) * 60_000);
}
/** Zaman penceresi her zaman iki uçludur: bas ≤ t < bit (gelecekteki kayıt "son 30 dakika"ya girmez). */
export const pencerede = (t, bas, bit) => t >= bas && t < bit;
