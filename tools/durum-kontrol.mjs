// Proje durum belgesi denetimi (denetim GH-038). Kaynak: ysfdurak.com/sablonlar/durum — her depoda aynı kopya.
// Kontroller: DURUM.md var ve yedi alan dolu; sürüm package.json / sürüm notlarıyla aynı; son doğrulama 180 günden
// eski değil; dokümanlarda "henüz kurulmadı / gönderilmedi / açılmadı" gibi eskimiş durum işareti yok.
// Kullanım: node tools/durum-kontrol.mjs   (kök klasörde)
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

const GUN = 180;
const ALANLAR = ['Sürüm', 'Son doğrulama', 'Test', 'Demo', 'Yayın', 'Bilinen sınır', 'Sonraki adım'];
const hata = [];
const oku = (p) => (existsSync(p) ? readFileSync(p, 'utf8') : null);

const durum = oku('DURUM.md');
if (!durum) {
  console.log('HATA: DURUM.md yok (şablon: https://github.com/ysfdurak/ysfdurak.com/tree/main/sablonlar/durum)');
  process.exit(1);
}
const alan = {};
for (const m of durum.matchAll(/^\|\s*\*\*([^*|]+)\*\*\s*\|\s*(.*?)\s*\|\s*$/gm)) alan[m[1].trim()] = m[2].trim();
for (const a of ALANLAR) if (!alan[a] || /^(-|—|\?|TODO)$/i.test(alan[a])) hata.push(`DURUM.md: "${a}" alanı boş`);

// Sürüm: package.json > sürüm notları ilk başlığı (varsa) ile aynı olmalı
const surum = (alan['Sürüm'] || '').match(/\d+\.\d+(?:\.\d+)?/)?.[0];
const pkg = oku('package.json');
let beklenen = pkg ? JSON.parse(pkg).version : null;
if (!beklenen) {
  for (const f of ['CHANGELOG.md', 'RELEASE_NOTES.md', 'SURUM_NOTLARI.md', 'docs/SURUM_NOTLARI.md']) {
    const t = oku(f);
    const v = t?.match(/^#{1,3}\s.*?v?(\d+\.\d+(?:\.\d+)?)/m)?.[1];
    if (v) { beklenen = v; break; }
  }
}
if (beklenen && surum !== beklenen && !/sürüm numarası yok/i.test(alan['Sürüm'] || ''))
  hata.push(`DURUM.md sürümü ${surum ?? '(yok)'}, depodaki sürüm ${beklenen}: belgeyi güncelle`);

// Son doğrulama tarihi
const tarih = (alan['Son doğrulama'] || '').match(/\d{4}-\d{2}-\d{2}/)?.[0];
if (!tarih) hata.push('DURUM.md: "Son doğrulama" YYYY-AA-GG biçiminde tarih içermeli');
else {
  const yas = (Date.now() - Date.parse(tarih + 'T00:00:00Z')) / 864e5;
  if (yas > GUN) hata.push(`Son doğrulama ${tarih} (${Math.round(yas)} gün önce): yeniden doğrula, tarihi güncelle`);
  if (yas < -1) hata.push(`Son doğrulama tarihi gelecekte: ${tarih}`);
}

// Eskimiş durum işaretleri (yayımlanmış depoda "henüz gönderilmedi" yazması yanıltır)
const ESKI = /\[doğrulanacak:\s*henüz (?:kurulmadı|gönderilmedi|açılmadı)\]/i;
const tara = (d) => {
  if (!existsSync(d)) return;
  for (const f of readdirSync(d, { withFileTypes: true })) {
    const p = join(d, f.name);
    if (f.isDirectory() && !['node_modules', '.git', 'dist'].includes(f.name)) tara(p);
    else if (f.name.endsWith('.md')) readFileSync(p, 'utf8').split('\n').forEach((s, i) => { if (ESKI.test(s)) hata.push(`${p}:${i + 1} eskimiş durum işareti: ${s.trim().slice(0, 90)}`); });
  }
};
tara('docs');
for (const f of ['README.md', 'DURUM.md']) if (ESKI.test(oku(f) || '')) hata.push(`${f}: eskimiş durum işareti`);

console.log(`DURUM.md: sürüm ${surum ?? '-'}${beklenen ? ` (depo ${beklenen})` : ''}, son doğrulama ${tarih ?? '-'}`);
for (const h of hata) console.log('HATA:', h);
process.exit(hata.length ? 1 : 0);
