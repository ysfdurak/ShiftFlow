# Ortak çatı paket 1: içe aktarma (CSV, Excel'den kopyalanan metin). Kaynak: ysfdurak.com/sablonlar/ice-aktarma/ice_aktarma.py
# Projeye `bash sablonlar/ice-aktarma/esitle.sh <proje> <hedef.py>` ile kopyalanır; kopya elle değiştirilmez (haftalık
# taramadaki "kopya-sapma" kuralı kaynaktan ayrılan kopyayı bildirir). JavaScript eşi: ice-aktarma.mjs; iki uygulama
# aynı vakalarla (vakalar.json) sınanır, adlar aynıdır (burada snake_case). Yalnız standart kütüphane. Metin üretmez:
# hata IceAktarmaHatasi.kod, atlanan satır "neden"; proje kendi diliyle yazar (HATA_METINLERI Türkçe varsayılan).
#
# Hata defterinden gelen kurallar (ayrıntı ice-aktarma.mjs başında):
#   (a) kodlama: UTF-8 BOM, UTF-16 BOM, katı UTF-8, Windows-1254; NUL bayt metin değil  (b) başlıkta İ/I önce i olur
#   (c) sayı dilin yazımıyla, iki türlü okunabilen "belirsiz" döner  (d) sessiz atma yok  (e) örnek satır alınmaz
#   (f) ayraç bir kez, bütün tablodan  (g) metin metin kalır  (h) başlık ilk satırda olmayabilir  (i) dışa aktarma geri okunur
# 1.2.0 (27 Aralık 2026 zor veri turu, ortak kural K4): bozuk dosya sessizce okunmaz.
#   (j) ayraç seçiminde üst ve dip satırlar oylanmaz, ondalık virgül ayraç sayılmaz, yakın aday uyarıdır (ayrac_sec)
#   (k) alan sayısı tutmayan satır kaydırılmaz, atlanır ve hücreleriyle döner; çoğu fazla alanlıysa baslik-uyusmuyor
#   (l) kapanmayan tırnak hatadır  (m) hepsi sayı ya da tarih olan ilk satır başlık yapılmaz  (n) yarım UTF-8 1254 diye okunmaz
# 2.0.0 (27 Aralık 2026, denetim sonrası): (o) sonda eksik alan boş hücreyle doldurulur ve sayılır (doldurulanlar), türü uymayan
#   satır atlanır, çoğu kısaysa onay_gerekir  (p) tam liste yazan çağıran yazma_engeli(t) None değilse yazmaz
#   (q) başlık yapılan satır baslik_hucreleri'nde döner; baslik_var=False: ilk satır veridir
# 2.1.0 (27 Aralık 2026, ikinci denetim sonrası): (r) listede olmayanı kapatan akış okuyucuya güvenmez: kapanacaklar() önce gösterilir,
#   onaysız hiçbiri kapanmaz  (s) tırnağın yuttuğu dar ve kısa satır, boş hücreye denk gelen fazla ayraç söylenir
# 2.2.0 (27 Aralık 2026, yarış sonrası): (t) tırnağın yuttuğu satır sayısı söylenir (yutulan)  (u) satır sonunda açılan tırnak da
#   yakalanır (ham hücreye bakılır)  (v) ayraç, seçilen tablonun tam başlığında hiç geçmeyen adayla belirsiz sayılmaz
#   (y) dar tablonun üstündeki bilgi satırı ("Şirket;1000") başlık yapılmaz
# 2.3.0 (27 Aralık 2026, rövanş sonrası): başlık en geniş tutarlı bloktan (bilgi satırı çok olsa da), uzun sıfırlı kod sayı kanıtı değil
# 2.4.0 (27 Aralık 2026, kapanış yarışı sonrası): karışık türlü sütun satır atlatmaz; iki katlı metin başlığın adları alt satırdan
import csv
import io
import itertools
import math
import re
import unicodedata
from decimal import Decimal

SURUM = '2.4.0'
SINIRLAR = {'bayt': 50 * 1024 * 1024, 'satir': 100000, 'hucre': 32767}

# Metinler kipsizdir (okuyana seslenmez): her projede aynen gösterilebilir, kopyada elle değişiklik gerekmez.
HATA_METINLERI = {
    'bos': 'Dosya boş: okunacak satır yok.',
    'xlsx': 'Bu bir Excel çalışma kitabı (.xlsx); CSV olarak kaydedilip yüklenmeli.',
    'xls': 'Eski Excel (.xls) ya da parola korumalı dosya; .xlsx ya da CSV olarak kaydedilip yüklenmeli.',
    'metin-degil': 'Dosya metin değil (program, resim ya da bozuk dosya).',
    'kodlama': 'Dosyanın karakter kodlaması bozuk.',
    'bayt-siniri': 'Dosya çok büyük.',
    'satir-siniri': 'Dosyada sınırdan fazla satır var; hiçbiri alınmadı, dosya bölünmeli.',
    'baslik-yok': 'Başlık satırı bulunamadı.',
    'kapanmayan-tirnak': 'Açılan tırnak dosyanın sonuna kadar kapanmıyor; dosya okunmadı.',
    'baslik-uyusmuyor': 'Başlık satırı veriyle uyuşmuyor: satırların çoğunda başlıktakinden fazla alan var (başlık satırı ya da ayraç yanlış olabilir).',
    # atlanan satır nedenleri
    'bos-satir': 'Boş satır.',
    'ornek': 'Şablondaki örnek satır; silinmeli ya da gerçek veriyle değiştirilmeli.',
    'uzun-hucre': 'Hücre çok uzun; kısaltılmadan alınmadı.',
    'alan-fazla': 'Satırda başlıktakinden fazla alan var; sütunlar kaymasın diye alınmadı.',
    'alan-eksik': 'Satırda ortadan bir alan eksik görünüyor (hücreler sütunların türüne uymuyor); sütunlar kaymasın diye alınmadı.',
    # yalnız yazmaEngeli
    'dolduruldu': 'Satırın sonunda alan eksikti; boş hücreyle dolduruldu.',
    'satir-yutmus': 'Hücre birden çok satıra yayılıyor; yanlış yerdeki bir tırnak sonraki satırları yutmuş olabilir.',
    'kayma-supheli': 'Satırda fazladan bir alan olabilir (fazla ayraç ya da sütunun türüne uymayan hücre); sütunlar kaymış olabilir.',
}
HATA_METINLERI_EN = {
    'bos': 'The file is empty: there are no rows to read.',
    'xlsx': 'This is an Excel workbook (.xlsx); save it as CSV and upload that.',
    'xls': 'This is an old Excel (.xls) or password-protected file; save it as .xlsx or CSV and upload that.',
    'metin-degil': 'The file is not text (a program, an image or a damaged file).',
    'kodlama': 'The character encoding of the file is damaged.',
    'bayt-siniri': 'The file is too large.',
    'satir-siniri': 'The file has more rows than the limit; none were imported. Split the file.',
    'baslik-yok': 'The header row was not found.',
    'kapanmayan-tirnak': 'A quotation mark is opened and never closed before the end of the file; the file was not read.',
    'baslik-uyusmuyor': 'The header row does not match the data: most rows have more fields than the header (the header row or the delimiter may be wrong).',
    'bos-satir': 'Empty row.',
    'ornek': 'Sample row from the template; delete it or replace it with real data.',
    'uzun-hucre': 'A cell is too long; the row was not imported because it would have been cut.',
    'alan-fazla': 'The row has more fields than the header; it was not imported so that columns do not shift.',
    'alan-eksik': 'A field seems to be missing from the middle of the row (cells do not fit the column types); it was not imported so that columns do not shift.',
    'dolduruldu': 'Fields were missing at the end of the row; they were filled with empty cells.',
    'satir-yutmus': 'A cell spans several lines; a misplaced quotation mark may have swallowed the following rows.',
    'kayma-supheli': 'The row may contain an extra field (an extra delimiter, or a cell that does not fit the column type); the columns may have shifted.',
}


def kod_metni(kod, dil='tr'):
    """Hata kodunun ya da satır nedeninin cümlesi (kullanıcıya kod değil bu gösterilir). dil: 'tr' | 'en'."""
    return (HATA_METINLERI_EN if dil == 'en' else HATA_METINLERI).get(kod, kod)


class IceAktarmaHatasi(Exception):
    """Kodlu hata: kod (HATA_METINLERI anahtarı) ve ayrinti (ör. {'sinir': …, 'bulunan': …})."""

    def __init__(self, kod, ayrinti=None):
        super().__init__(HATA_METINLERI.get(kod, kod))
        self.kod = kod
        self.ayrinti = ayrinti or {}


BOSLUK = ' \t\r\n\u00a0'


def _kirp(s):
    return s.strip(BOSLUK)


def _bos_mu(s):
    return _kirp(s) == ''


# ------------------------------------------------------------------ (a) Baytlardan metne

def _cp1254(b):
    # WHATWG windows-1254 tanımsız baytları (0x81, 0x8D…) aynı numaralı denetim karakterine çevirir; Python hata verir.
    s = b.decode('cp1254', errors='surrogateescape')
    return re.sub('[\udc80-\udcff]', lambda m: chr(ord(m.group()) - 0xdc00), s)


def metin_coz(baytlar):
    """Baytları metne çevirir: {'metin', 'kodlama'}; kodlama: utf-8-bom | utf-16le | utf-16be | utf-8 | windows-1254."""
    b = bytes(baytlar)
    if not b:
        raise IceAktarmaHatasi('bos')

    def coz(kod, parca):
        try:
            return parca.decode(kod)
        except UnicodeDecodeError:
            raise IceAktarmaHatasi('kodlama') from None
    if b[:3] == b'\xef\xbb\xbf':
        return {'metin': coz('utf-8', b[3:]), 'kodlama': 'utf-8-bom'}
    if b[:2] == b'\xff\xfe':
        return {'metin': coz('utf-16-le', b[2:]), 'kodlama': 'utf-16le'}
    if b[:2] == b'\xfe\xff':
        return {'metin': coz('utf-16-be', b[2:]), 'kodlama': 'utf-16be'}
    if b[:2] == b'PK':
        raise IceAktarmaHatasi('xlsx')
    if b[:4] == b'\xd0\xcf\x11\xe0':
        raise IceAktarmaHatasi('xls')
    if b'\x00' in b:
        raise IceAktarmaHatasi('metin-degil')
    n = min(len(b), 4096)
    denetim = sum(1 for x in b[:n] if x < 9 or 13 < x < 32)
    if denetim * 20 > n:
        raise IceAktarmaHatasi('metin-degil')
    try:
        return {'metin': b.decode('utf-8'), 'kodlama': 'utf-8'}
    except UnicodeDecodeError:
        if _yuksek_baytlar(b)['utf8']:   # yarım kalmış UTF-8: 1254 diye okumak her Türkçe harfi bozar
            raise IceAktarmaHatasi('kodlama', {'neden': 'utf8-bozuk'}) from None
        return {'metin': _cp1254(b), 'kodlama': 'windows-1254'}


_UTF8_DIZI = re.compile(b'[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3}')
_YUKSEK = re.compile(b'[\x80-\xff]')
_TANIMSIZ_1254 = re.compile(b'[\x81\x8d\x8e\x8f\x90\x9d\x9e]')
_UZUN_DIZI = re.compile(b'[\xc0-\xff]{5}')


def _yuksek_baytlar(b):
    # İlk 256 KB'taki 0x80 üstü baytların dökümü (ice-aktarma.mjs yuksekBaytlar ile aynı sayım)
    p = b[:262144]
    diziler = _UTF8_DIZI.findall(p)
    return {'utf8': len(diziler) >= 2 and sum(map(len, diziler)) * 4 >= len(_YUKSEK.findall(p)) * 3,
            'tanimsiz': _TANIMSIZ_1254.search(p) is not None, 'uzun': _UZUN_DIZI.search(p) is not None}


def kodlama_suphesi(baytlar):
    """Windows-1254 diye okunan dosyada başka kod sayfası izi: 'tanimsiz-bayt', 'baska-kod-sayfasi' ya da None
    (ice-aktarma.mjs kodlamaSuphesi). tablo_oku bunu 'kodlama-supheli' uyarısı olarak verir."""
    b = bytes(baytlar)
    try:
        if metin_coz(b)['kodlama'] != 'windows-1254':
            return None
    except IceAktarmaHatasi:
        return None
    y = _yuksek_baytlar(b)
    return 'tanimsiz-bayt' if y['tanimsiz'] else 'baska-kod-sayfasi' if y['uzun'] else None


# ------------------------------------------------------------------ CSV ayrıştırma ve ayraç

def csv_ayristir(metin, ayrac, en_cok=None):
    """RFC 4180; tırnak yalnız hücre başında açılır ('12" boru' düz metindir). Satır sonu \\r\\n, \\n ya da \\r. Boş satır ['']
    döner. Ayrıştırmayı standart kütüphanenin csv.reader'ı yapar (karakter karakter döngü 100 MB'ta dakikalar sürüyordu)."""
    if en_cok is not None and en_cok <= 0:
        return []
    eski = csv.field_size_limit(max(len(metin), 1))   # hücre sınırını tablo_oku denetler, okuyucu değil
    try:
        okuyucu = csv.reader(io.StringIO(metin, newline=''), delimiter=ayrac)
        return [r or [''] for r in itertools.islice(okuyucu, en_cok)]
    finally:
        csv.field_size_limit(eski)


_NOBETCI = '\ue001'
_SATIR_SONU = re.compile('\r\n|\r|\n')


def _csv_coz(metin, ayrac):
    """csv_ayristir + dosya sonuna kadar kapanmayan tırnak: (satirlar, acik); acik None ya da {'satir', 'dosyaSatiri'}.
    csv.reader kapanmayan tırnağı söylemez: sona bir nöbetçi kayıt eklenir; tırnak açıksa nöbetçi son hücrenin içinde kalır."""
    ek = _NOBETCI if metin[-1:] in ('\r', '\n') else '\n' + _NOBETCI
    eski = csv.field_size_limit(len(metin) + 8)
    try:
        okuyucu = csv.reader(io.StringIO(metin + ek, newline=''), delimiter=ayrac)
        satirlar = [r or [''] for r in okuyucu]
        toplam = okuyucu.line_num
    finally:
        csv.field_size_limit(eski)
    if satirlar[-1] == [_NOBETCI]:
        return satirlar[:-1], None
    son = satirlar[-1][-1]
    satirlar[-1][-1] = son[:-len(ek)]
    return satirlar, {'satir': len(satirlar), 'dosyaSatiri': toplam - len(_SATIR_SONU.findall(son))}


ADAYLAR = [';', '\t', ',', '|']


_SEP = re.compile(r'\ufeff?sep=([^\r\n"])(?=\r|\n|\Z)', re.I)
_YIL_CIFTI = re.compile(r'(19|20)[0-9]{2},(19|20)[0-9]{2}')


_ORNEK_KAYIT, _UST_SINIR, _ALT_SINIR = 100, 10, 5


def _son_dolu(r):
    k = len(r)
    while k > 0 and _bos_mu(r[k - 1]):
        k -= 1
    return k


def _baslik_genisligi(dolu, gen, a):
    # Boş son hücrelerin ayracı yazılmamış tablo: başlıktan sonraki bölünen satırlar ona uyuyor sayılır (açıklaması .mjs'te)
    en = max(gen)
    i = gen.index(en)
    if en < 3 or i > _UST_SINIR or any(g > 1 for g in gen[:i]) or all(g == en for g in gen):
        return gen
    if any(_bos_mu(h) or sayi_coz(h)['durum'] != 'gecersiz' for h in dolu[i][:en]) or (a == ',' and (i > 0 or gen.count(en) == 1)):
        return gen
    return [en if j > i and g > 1 else g for j, g in enumerate(gen)]


def _ayrac_olc(metin, a):
    if a not in metin:
        return None
    kayit = csv_ayristir(metin, a, _ORNEK_KAYIT + 1)
    acik = _csv_coz(metin, a)[1] if len(kayit) <= _ORNEK_KAYIT else None
    kayit = kayit[:_ORNEK_KAYIT]
    if acik:   # kapanmayan tırnağın yuttuğu satırlar oylamada tırnaksız sayılır (açıklaması ice-aktarma.mjs'te)
        kalan = _SATIR_SONU.split(metin)[acik['dosyaSatiri'] - 1:][:_ORNEK_KAYIT - acik['satir'] + 1]
        kayit = kayit[:acik['satir'] - 1] + [x.split(a) for x in kalan]
    dolu = [r for r in kayit if any(not _bos_mu(h) for h in r)]
    if not dolu:
        return None
    gen = [_son_dolu(r) for r in dolu]
    # Seyrek tablo ("İptal,,"): ayraç sayısı her satırda aynıysa o esastır (en çok beşte biri, küçük tabloda bir satır ayrılabilir)
    ayri = sum(1 for r in dolu if len(r) != len(dolu[0]))
    if len(dolu[0]) > 1 and any(g != gen[0] for g in gen) and (not ayri or (len(dolu) > 3 and ayri <= max(1, len(dolu) // 5))):
        gen = [len(r) for r in dolu]
    else:
        gen = _baslik_genisligi(dolu, gen, a)
    say = {}
    for g in gen:
        say[g] = say.get(g, 0) + 1
    mod, mod_say = 0, 0
    for g, n in say.items():
        if n > mod_say or (n == mod_say and g > mod):
            mod, mod_say = g, n
    if mod < 2:
        return None
    bolunen = [a.join(r) for r in dolu if len(r) > 1]
    if not _YIL_CIFTI.fullmatch(_kirp(bolunen[0])) and all(sayi_coz(b)['durum'] != 'gecersiz' for b in bolunen):
        return None
    ilk = gen.index(mod)
    kalan = gen[::-1].index(mod)
    ust = ilk if ilk <= _UST_SINIR else 0
    alt = kalan if len(kayit) < _ORNEK_KAYIT and kalan <= _ALT_SINIR else 0
    if (ust + alt) * 2 > len(gen) - ust - alt:   # "birkaç satır": gövdenin yarısından çoğu dışlanmaz
        ust = alt = 0
    return {'ayrac': a, 'genislik': mod, 'uyan': mod_say, 'govde': len(gen) - ust - alt, 'ust': ust, 'alt': alt,
            'tam': mod_say == len(gen), 'dolu': dolu}


def _ayrac_puan(o, obur):
    # uyan x (genislik - 1) x uyan / govde; karşılaştırma tam sayıyla yapılsın diye öteki adayın gövdesiyle çarpılı
    return o['uyan'] * o['uyan'] * (min(o['genislik'], 50) - 1) * obur['govde']


def _ayrac_iyi(x, y):
    p = _ayrac_puan(x, y) - _ayrac_puan(y, x)
    return p > 0 if p else x['ust'] + x['alt'] < y['ust'] + y['alt']


def _ayrac_yakin(o, en):
    return not (en['tam'] and not o['tam']) and 2 * _ayrac_puan(o, en) >= _ayrac_puan(en, o) and not _baslikta_yok(o, en)


def _baslikta_yok(o, en):
    # Öteki ayraç yalnız veri hücrelerinin içinde ("No: 5, Kat 2, Kadıköy") geçiyorsa rakip değildir (açıklaması ice-aktarma.mjs'te)
    b = en['dolu'][en['ust']]
    return (en['genislik'] >= 3 and en['uyan'] * 5 >= en['govde'] * 4 and _son_dolu(b) == en['genislik']
            and all(not _bos_mu(h) and o['ayrac'] not in h and sayi_coz(h)['durum'] == 'gecersiz' for h in b[:en['genislik']]))


def ayrac_sec(metin):
    """Ayracı bütün tablodan bir kez seçer ve nasıl seçtiğini söyler: {'ayrac', 'kesin', 'diger'?, 'ust', 'alt', 'adaylar'}
    (kurallar ice-aktarma.mjs ayracSec ile aynı; açıklaması orada)."""
    metin = metin[1:] if metin.startswith('\ufeff') else metin
    bildirim = _SEP.match(metin)
    if bildirim:
        return {'ayrac': bildirim.group(1), 'kesin': True, 'ust': 0, 'alt': 0, 'adaylar': []}
    olcum = [o for o in (_ayrac_olc(metin, a) for a in ADAYLAR) if o]
    virgul = next((o for o in olcum if o['ayrac'] == ','), None)
    if virgul:
        once = None
        for o in olcum:
            if o['ayrac'] in (';', '\t') and (once is None or _ayrac_iyi(o, once)):
                once = o

        def ondalik(o):
            if o['uyan'] * 2 <= o['govde']:
                return False
            h = [x for r in o['dolu'][o['ust'] + 1:len(o['dolu']) - o['alt']] for x in r if ',' in x]
            # Tırnağın yuttuğu satır parçalarıyla sayılır (açıklaması ice-aktarma.mjs'te)
            h = [y for x in h for p in _SATIR_SONU.split(x) for y in (p.split(o['ayrac']) if p != x else [x]) if ',' in y]
            return len(h) > 0 and all(sayi_coz(x)['durum'] != 'gecersiz' for x in h) or _tutar_sutunu(o)
        if (once and once['tam']) or any(o is not virgul and ondalik(o) for o in olcum):
            olcum = [o for o in olcum if o is not virgul]
    en = None
    for o in olcum:
        if en is None or _ayrac_iyi(o, en):
            en = o
    if en is None:
        return {'ayrac': ';', 'kesin': True, 'ust': 0, 'alt': 0, 'adaylar': [], **({'tekSutun': True} if _tek_sutun_mu(metin) else {})}
    diger = None
    for o in olcum:
        if o is en or not _ayrac_yakin(o, en):
            continue
        if diger is None or _ayrac_iyi(o, diger):
            diger = o

    def yalin(o):
        return {k: o[k] for k in ('ayrac', 'genislik', 'uyan', 'govde', 'ust', 'alt')}
    sonuc = {'ayrac': en['ayrac'], 'kesin': diger is None, 'ust': en['ust'], 'alt': en['alt'],
             'adaylar': [yalin(en)] + [yalin(o) for o in olcum if o is not en]}
    if diger:
        sonuc['diger'] = diger['ayrac']
    return sonuc


def _tutar_sutunu(o):
    # Virgülsüz tam başlığın altında, dolu hücrelerinin hepsi sayı ve en az yarısı virgüllü bir sütun: virgül ondalıktır (açıklaması .mjs'te)
    b, g = o['dolu'][o['ust']], o['genislik']
    if _son_dolu(b) != g or any(',' in h for h in b):
        return False
    govde = o['dolu'][o['ust'] + 1:len(o['dolu']) - o['alt']]
    for c in range(g):
        h = [_kirp(r[c]) for r in govde if len(r) > c and not _bos_mu(r[c])]
        if len(h) > 1 and sum(',' in x for x in h) * 2 >= len(h) and all(sayi_coz(x)['durum'] != 'gecersiz' for x in h):
            return True
    return False


_TEK_SUTUN = '\ue002'


def _tek_sutun_mu(metin):
    # İlk dolu satırda aday ayraç yok ve ';' hiçbir satırı üç alana bölmüyor: "Somun; paslanmaz" ayraç sayılmaz
    kayit = [r for r in csv_ayristir(metin, ';', _ORNEK_KAYIT) if any(not _bos_mu(h) for h in r)]
    return len(kayit) > 0 and all(_son_dolu(r) <= 2 for r in kayit) and not any(a in ';'.join(kayit[0]) for a in ADAYLAR)


def ayrac_bul(metin):
    """Ayracı bütün tablodan bir kez seçer (ayrac_sec'in yalnız ayracı)."""
    return ayrac_sec(metin)['ayrac']


_KACIS = '\ue000'


def _ayir(metin, a, coz):
    satirlar, acik = coz(metin, a)
    kacis = 0
    if '\\' + a in metin and _KACIS not in metin:   # ters bölüyle kaçırılmış ayraç (açıklaması ice-aktarma.mjs'te)
        diger, diger_acik = coz(metin.replace('\\' + a, _KACIS), a)

        def cesit(tablo):
            return len({len(r) for r in tablo if len(r) > 1})
        if cesit(diger) < cesit(satirlar):
            satirlar, acik, kacis = [[h.replace(_KACIS, a) for h in r] for r in diger], diger_acik, metin.count('\\' + a)
    if _SEP.match(metin):
        satirlar[0] = ['']
    return satirlar, acik, kacis


def satirlara_ayir(metin, ayrac=None):
    """Metin → (satirlar, ayrac): başlık seçmeden bütün satırlar (ice-aktarma.mjs satirlaraAyir). "sep=;" satırı boş olur."""
    metin = metin[1:] if metin.startswith('\ufeff') else metin
    s = {'ayrac': ayrac} if ayrac else ayrac_sec(metin)
    a = s['ayrac']
    return _ayir(metin, _TEK_SUTUN if s.get('tekSutun') else a, lambda m, x: (csv_ayristir(m, x), None))[0], a


def satirlari_oku(metin, ayrac=None):
    """satirlara_ayir'ın sessiz kalmayan hali: {'satirlar', 'ayrac', 'uyarilar'}; kapanmayan tırnakta
    IceAktarmaHatasi('kapanmayan-tirnak', {'satir', 'dosyaSatiri'}) (ice-aktarma.mjs satirlariOku)."""
    metin = metin[1:] if metin.startswith('\ufeff') else metin
    uyarilar, a, tek = [], ayrac, False
    if not a:
        s = ayrac_sec(metin)
        a, tek = s['ayrac'], s.get('tekSutun', False)
        if not s['kesin']:
            uyarilar.append({'kod': 'ayrac-belirsiz', 'ayrac': a, 'diger': s['diger'], 'adaylar': s['adaylar']})
    satirlar, acik, kacis = _ayir(metin, _TEK_SUTUN if tek else a, _csv_coz) if metin else ([], None, 0)
    if acik:
        raise IceAktarmaHatasi('kapanmayan-tirnak', acik)
    if kacis:
        uyarilar.append({'kod': 'ters-bolu-kacis', 'sayi': kacis})
    return {'satirlar': satirlar, 'ayrac': a, 'uyarilar': uyarilar}


def _en_sik(sayilar):
    # En sık sayı (eşitlikte büyük olan; boş listede 0)
    say = {}
    for x in sayilar:
        say[x] = say.get(x, 0) + 1
    return max(say, key=lambda x: (say[x], x)) if say else 0


_RAKAMSIZ = re.compile(r'[^0-9+\-.,%(₺$€]')
_COK_SATIR = re.compile('[\r\n]')


def _saga_kaymis(r, turler, kisa_var):
    """Tam genişlikteki satıra araya bir alan girmiş mi (kural ve gerekçe ice-aktarma.mjs sagaKaymis)."""
    if not any(s and s[0] != 'metin' and _RAKAMSIZ.match(_kirp(h)) for h, s in zip(r, turler)):
        return False
    g = len(turler)
    t = [_hucre_turu(h) for h in r[:g]]
    aykiri = [j for j in range(g) if t[j] and turler[j] and turler[j][0] != t[j]]
    if not aykiri or (len(aykiri) < 2 and not kisa_var):
        return False
    for k in range(g):
        y = t[:k] + t[k + 1:]
        if all(not x or not s or s[0] == x for x, s in zip(y, turler)) \
                and any(j < len(y) and y[j] and y[j] != 'metin' for j in aykiri):
            return True
    return False


def _kalip(s):
    # Yazım kalıbı: harf dizileri A, rakam dizileri 9 ("ZZ-14" → "A-9")
    return re.sub('[^\x00-@\\[-\x60{-\x7f\u00a0]+', 'A', re.sub('[0-9]+', '9', s))


def _ilk_sutun_izi(satirlar, veri):
    degerler, say, n = {_kirp(satirlar[v[0]][0]) for v in veri}, {}, 0
    for i, _, _ in _ornekle(veri):
        h = _kirp(satirlar[i][0])
        if h != '' and not _COK_SATIR.search(h):
            n += 1
            k = _kalip(h)
            say[k] = say.get(k, 0) + 1
    en = max(say, key=say.get) if say else ''
    return degerler, en if n >= 2 and say[en] * 5 >= n * 4 and '9' in en else None


def _satir_yuttu_mu(r, genislik, ayrac, turler, iz):
    """Çok satırlı hücrenin yuttuğu tablo satırı sayısı, yoksa 0 (kural ve gerekçe ice-aktarma.mjs satirYuttuMu)."""
    degerler, kalip = iz
    say = 0
    for j, h in enumerate(r):
        if not _COK_SATIR.search(h):
            continue
        parca = _SATIR_SONU.split(h)
        tam_ilk = j + len(parca[0].split(ayrac)) >= genislik   # tırnağın açıldığı satır kendi başına tam mı
        for n, p in enumerate(parca):
            if not n or _bos_mu(p):
                continue
            oz = p.split(ayrac)
            hucre = oz + r[j + 1:] if n == len(parca) - 1 else oz
            if genislik > 1 and len(hucre) < 2:
                continue
            ilk = _kirp(hucre[0])
            uyan = tam_ilk and len(hucre) == genislik
            sayili = uyan and any(s and s[0] != 'metin' and _hucre_turu(x) == s[0] for x, s in zip(hucre, turler))
            kanit = (tam_ilk and genislik >= 3 and len(oz) == genislik) or (uyan and j < genislik - 1 and (genislik >= 3 or sayili)) or (ilk != '' and ((uyan and ilk in degerler) or ((tam_ilk or len(oz) > 1) and _kalip(ilk) == kalip)))
            if kanit and not any(s and (t := _hucre_turu(x)) and s[0] != t for x, s in zip(hucre[:genislik], turler)):
                say += 1
    return say


def _yutulan_say(r, genislik, ayrac):
    """Alınmayan satırın çok satırlı hücrelerinde kalan dosya satırı sayısı (kural ice-aktarma.mjs yutulanSay)."""
    say = 0
    for j, h in enumerate(r):
        if ayrac is None or not _COK_SATIR.search(h):
            continue
        parca = _SATIR_SONU.split(h)
        tam_ilk = j + len(parca[0].split(ayrac)) >= genislik
        for n, p in enumerate(parca[1:], 1):
            oz = p.split(ayrac)
            hucre = oz + r[j + 1:] if n == len(parca) - 1 else oz
            if any(not _bos_mu(x) for x in hucre) and (tam_ilk and (len(hucre) > 1 or genislik == 1) or len(oz) > 1 and len(oz) * 2 >= genislik):
                say += 1
    return say


def _satir_yutmus(r, genislik, ayrac):
    # Çok satırlı hücredeki ayraçlar eksik alanları karşılıyor: tırnak sonraki satırı yutmuş
    return ayrac is not None and any(_COK_SATIR.search(h) and len(r) + len(h.split(ayrac)) - 1 >= genislik for h in r)


def alan_sayisi_denetle(satirlar, baslik_indeksi=0, ayrac=None, ham=None):
    """Alan sayısı denetimi (K4) → {'genislik', 'atlananlar': [{'satir', 'neden', 'alan', 'beklenen', 'hucreler'}],
    'doldurulanlar': [satir], 'onay_gerekir', 'uyarilar'}. Fazla alanlı ve ortadan alanı düşmüş satır atlanır; sonda eksik alan
    boş hücredir (çağıran doldurur); çoğu kısaysa onay_gerekir; çoğu fazla alanlıysa IceAktarmaHatasi('baslik-uyusmuyor').
    baslik_indeksi -1: başlık yok. ham: hücreleri kırpılmış satirlar'ın kırpılmamış hali (hücre başındaki satır sonu orada görünür).
    Kurallar ve gerekçe ice-aktarma.mjs alanSayisiDenetle'de."""
    ham = satirlar if ham is None else ham
    bas = satirlar[baslik_indeksi] if 0 <= baslik_indeksi < len(satirlar) else []
    b_son, h_son = _son_dolu(bas), len(bas)
    veri = [(i, _son_dolu(satirlar[i]), len(satirlar[i])) for i in range(baslik_indeksi + 1, len(satirlar))]
    veri = [v for v in veri if v[1]]
    genislik = b_son
    if baslik_indeksi < 0:
        genislik = min(_en_sik(v[2] for v in veri), max((v[1] for v in veri), default=0))
    else:
        for g in range(h_son, b_son, -1):
            if sum(1 for v in veri if v[2] >= g) * 2 > len(veri) and any(g <= v[1] <= h_son for v in veri):
                genislik = g
                break
    atlananlar, doldurulanlar, kayma, yutan, yutulanlar, fazla, eksik, turler, iz = [], [], [], [], [], 0, 0, None, None
    # Olağan uzunluk: başlık kadar; satırların çoğu daha uzunsa (her satırın sonunda ayraç) o uzunluk
    olagan = max(genislik, h_son)
    uzun = [v[2] for v in veri if v[2] > olagan]
    if len(uzun) * 2 > len(veri):
        olagan = _en_sik(uzun)
    son_bos, kisa_var = any(v[1] < genislik for v in veri), any(v[2] < genislik for v in veri)
    for i, w, n in veri:
        if w > genislik:
            fazla += 1
            atlananlar.append({'satir': i + 1, 'neden': 'alan-fazla', 'alan': w, 'beklenen': genislik, 'hucreler': satirlar[i]})
        elif n < genislik:
            if turler is None:
                turler = _sutun_turleri(satirlar, veri, genislik)
            if _satir_yutmus(satirlar[i], genislik, ayrac) or _kaymis_mi(satirlar[i], turler):
                eksik += 1
                atlananlar.append({'satir': i + 1, 'neden': 'alan-eksik', 'alan': n, 'beklenen': genislik, 'hucreler': satirlar[i]})
            else:
                doldurulanlar.append(i + 1)
        elif n > olagan:
            kayma.append(i + 1)
        elif son_bos and w == genislik:
            if turler is None:
                turler = _sutun_turleri(satirlar, veri, genislik)
            if _saga_kaymis(satirlar[i], turler, kisa_var):
                kayma.append(i + 1)
    if ayrac is not None:
        atla = {a['satir'] - 1 for a in atlananlar}
        for a in atlananlar:
            if n := _yutulan_say(ham[a['satir'] - 1], genislik, ayrac):
                a['yutulan'] = n
        for i, _, _ in veri:
            if i in atla or not any('\n' in h or '\r' in h for h in ham[i]):
                continue
            if turler is None:
                turler = _sutun_turleri(satirlar, veri, genislik)
            iz = iz or _ilk_sutun_izi(satirlar, veri)
            if n := _satir_yuttu_mu(ham[i], genislik, ayrac, turler, iz):
                yutan.append(i + 1)
                yutulanlar.append(n)
    uyarilar, kisa = [], eksik + len(doldurulanlar)
    onay = kisa * 2 > len(veri)
    ek = {'beklenen': genislik, 'veri': len(veri)}
    if fazla * 2 > len(veri):
        bulunan = _en_sik(x['alan'] for x in atlananlar if x['neden'] == 'alan-fazla')
        raise IceAktarmaHatasi('baslik-uyusmuyor', {**ek, 'bulunan': bulunan, 'sayi': fazla, 'yon': 'fazla'})
    if atlananlar:
        uyarilar.append({'kod': 'alan-sayisi', 'sayi': len(atlananlar), 'fazla': fazla, 'eksik': eksik, 'ilk': atlananlar[0]['satir'], **ek,
                         **({'yutulan': y} if (y := sum(a.get('yutulan', 0) for a in atlananlar)) else {})})
    if doldurulanlar:
        uyarilar.append({'kod': 'alan-dolduruldu', 'sayi': len(doldurulanlar), 'ilk': doldurulanlar[0], **ek})
    if onay:
        uyarilar.append({'kod': 'onay-gerekir', 'sayi': kisa, **ek})
    if kayma:
        uyarilar.append({'kod': 'kayma-supheli', 'sayi': len(kayma), 'ilk': kayma[0], **ek, 'satirlar': kayma})
    if yutan:
        uyarilar.append({'kod': 'cok-satirli-hucre', 'sayi': len(yutan), 'ilk': yutan[0], 'satirlar': yutan, 'yutulan': sum(yutulanlar), 'yutulanlar': yutulanlar})
    return {'genislik': genislik, 'atlananlar': atlananlar, 'doldurulanlar': doldurulanlar, 'onay_gerekir': onay, 'uyarilar': uyarilar}


_SAAT = re.compile(r'[0-9]{1,2}:[0-9]{2}(:[0-9]{2})?')
_UZUN_KOD = re.compile('0[0-9]{11,}')
_YOK = re.compile('[-\u2013\u2014]+|#?n/a|null|none|nan|yok|[?]', re.I | re.A)


_KOD = re.compile(r'\S*[0-9]\S*')   # MAT151, QA.68: boşluksuz ve rakamlı


def _hucre_turu(h):
    # 'tarih' | 'saat' | 'sayi' | 'metin'; boş ve "değer yok" yazımları ("-", NULL, N/A, yok) None (kanıt sayılmaz)
    s = _kirp('' if h is None else str(h))
    if s == '' or _YOK.fullmatch(s) or _UZUN_KOD.fullmatch(s):   # 000000000000024456: SAP kodu, sayı kanıtı değil
        return None
    if _TARIH.fullmatch(s):
        return 'tarih'
    if _SAAT.fullmatch(s):
        return 'saat'
    return 'sayi' if sayi_coz(s)['durum'] != 'gecersiz' else 'metin'


def _ornekle(v):
    return v if len(v) <= 1000 else [v[k * len(v) // 1000] for k in range(1000)]


def _sutun_turleri(satirlar, veri, genislik):
    """Sütunların baskın türü: [(tur, saf, tek, kodsuz)] ya da None (kural ice-aktarma.mjs sutunTurleri). tek: türün payı, bakılan aykırı
    hücre düşülünce en az %80; değilse sütun karışıktır (3268351961, IRS-74586) ve aykırı hücre alan kaydığını göstermez. Yalnız iki dolu
    hücresi olan ve ikisi de aynı türde sütun: (tur, False, False, kodsuz); tür kanıtı değildir, yalnız kayan hücre oraya oturur mu diye bakılır."""
    def say(v):
        t = [{} for _ in range(genislik)]
        for i, _, _ in _ornekle(v):
            for sutun, h in zip(t, satirlar[i]):
                x = _hucre_turu(h)
                if x:
                    sutun[x] = sutun.get(x, 0) + 1
                    if x == 'metin' and _KOD.fullmatch(_kirp(h)):
                        sutun['r'] = sutun.get('r', 0) + 1
        return t

    def baskin(s, tam_mi):
        n = sum(s.values()) - s.get('r', 0)
        if n >= 3:
            for x in ('sayi', 'tarih', 'saat', 'metin'):
                if s.get(x, 0) * 5 >= n * 4 and (not tam_mi or n >= 5 or s[x] == n):
                    return x, s[x] * 20 >= n * 19
        return None
    sonuc = []
    for t, h in zip(say([v for v in veri if v[2] >= genislik]), say(veri)):
        a, b = baskin(t, True), baskin(h, False)
        s = None if a and b and a[0] != b[0] else a or b
        if not s and sum(h.values()) - h.get('r', 0) == 2 and 2 in h.values():
            s = (next(x for x in h if h[x] == 2 and x != 'r'), None)
        sonuc.append(s and (*s, s[1] is not None and h.get(s[0], 0) * 10 >= (sum(h.values()) - h.get('r', 0) - 1) * 8, s[0] == 'metin' and 'r' not in h))
    return sonuc


def _kaymis_mi(r, turler):
    """Kısa satırın alanı ortadan mı düşmüş (kural ve gerekçe ice-aktarma.mjs kaymisMi)."""
    def uyar(j, x):
        return not x or not turler[j] or turler[j][0] == x

    def sigar(j, x, h):
        s = turler[j] or iki[j]
        return not x or not s or (s[0] == x and not (x == 'metin' and s[3] and _KOD.fullmatch(_kirp(h))))
    iki = [s if s and s[1] is None else None for s in turler]
    turler = [s if s and s[2] else None for s in turler]
    if _son_dolu(r) == 1:   # bütün satır tek hücrede: başka ayraçla yazılmış mı
        for a in ADAYLAR:
            p = [_hucre_turu(x) for x in r[0].split(a)]
            if len(p) == len(turler) and all(uyar(j, x) for j, x in enumerate(p)) \
                    and any(x and x != 'metin' and turler[j] for j, x in enumerate(p)):
                return True
    t = [_hucre_turu(h) for h in r]
    aykiri = [s for x, s in zip(t, turler) if x and s and s[0] != x]
    if not aykiri:
        return False
    if any(s[1] and s[0] != 'metin' for s in aykiri):
        if _son_dolu(r) == 1:   # "Rapor sonu, …": tek yazılık satır kayıt değildir
            return True
        j = 0
        for x, h in zip(t[:_son_dolu(r)], r):
            while j < len(turler) and not sigar(j, x, h):
                j += 1
            if j == len(turler):
                return False
            j += 1
        return True
    return any(all(sigar(j if j < k else j + 1, x, r[j]) for j, x in enumerate(t)) for k in range(len(t)))


# ------------------------------------------------------------------ (b) Başlıklar

def baslik_anahtari(b):
    """"Sipariş No." → "siparis_no", "EMAIL" → "email", "ID" → "id", "İl" → "il"."""
    s = '' if b is None else str(b)
    s = s.replace('\ufeff', '').replace('İ', 'i').replace('I', 'i').replace('ı', 'i').lower()
    for k, y in (('ğ', 'g'), ('ü', 'u'), ('ş', 's'), ('ö', 'o'), ('ç', 'c')):
        s = s.replace(k, y)
    s = re.sub('[\u0300-\u036f]', '', unicodedata.normalize('NFKD', s))
    return re.sub('[^a-z0-9]+', '_', s).strip('_')


def basliklari_esle(basliklar, alanlar):
    """Başlıkları alanlara eşler → {'eslesme': {alan: sütun indeksi}, 'eksik': [...], 'eslenmeyenler': [...]}."""
    anahtar = [baslik_anahtari(b) for b in basliklar]
    eslesme, kullanildi = {}, set()
    for onek in (False, True):
        for alan, esler in alanlar.items():
            if alan in eslesme:
                continue
            for es in [baslik_anahtari(x) for x in [alan, *esler]]:
                if not es:
                    continue
                i = next((j for j, k in enumerate(anahtar) if j not in kullanildi
                          and (k == es or (onek and k.startswith(es + '_')))), -1)
                if i >= 0:
                    eslesme[alan] = i
                    kullanildi.add(i)
                    break
    return {'eslesme': {a: eslesme[a] for a in alanlar if a in eslesme},
            'eksik': [a for a in alanlar if a not in eslesme],
            'eslenmeyenler': [b for j, b in enumerate(basliklar) if j not in kullanildi]}


def baslik_satiri_bul(satirlar, alanlar=None):
    """Başlık satırının indeksi (0 tabanlı; yoksa -1). Kural ice-aktarma.mjs baslikSatiriBul ile aynı."""
    bak = satirlar[:20]

    def dolu(r):
        return [h for h in r if not _bos_mu(h)]
    if alanlar:
        en_iyi, en_cok = -1, 0
        for i, r in enumerate(bak):
            k = len(basliklari_esle([_kirp(h) for h in r], alanlar)['eslesme'])
            if k > en_cok:
                en_cok, en_iyi = k, i
        if en_iyi >= 0:
            return en_iyi
    en_genis = max([0] + [len(dolu(r)) for r in bak])
    if not en_genis:
        return -1
    for i, r in enumerate(bak):
        d = dolu(r)
        if d and len(d) * 5 >= en_genis * 3 and any(sayi_coz(h)['durum'] == 'gecersiz' for h in d):
            i = _ustte_baslik(bak, i)
            k = _altta_baslik(bak, i)
            k = k if k != i else _dar_baslik(bak, i)
            # Boşluklu üst satır yeterince doluysa da ("Sevk;;Tutar;Ürün") adlar altındaki tam satırdadır
            return k + 1 if k == i and _grup_satiri(bak, k, k + 1) else k
    return next((i for i, r in enumerate(bak) if dolu(r)), -1)


def _sutun_kaniti(tur, i, c):
    # c sütunu: i. satırda metin, altında hep aynı türde (sayı, tarih, saat) en az iki hücre
    t = [r[c] for r in tur[i + 1:] if len(r) > c and r[c]]
    return len(tur[i]) > c and tur[i][c] == 'metin' and len(t) > 1 and t[0] != 'metin' and all(x == t[0] for x in t)


def _dar_baslik(bak, i):
    # Adsız sütunlu başlığın ("Kod;" altında "C;1") yerine ilk veri satırı başlık yapılmasın (kural ve gerekçe ice-aktarma.mjs darBaslik)
    ust = [k for k in range(i) if _son_dolu(bak[k])]
    if not ust or all(len(bak[k]) < len(bak[i]) for k in ust) or len(ust) < i - ust[0]:
        return i
    tur = [[_hucre_turu(h) for h in r] for r in bak]
    if any(_sutun_kaniti(tur, i, c) for c in range(len(bak[i]))) or _grup_satiri(bak, ust[-1], i):
        return i
    return ust[0]


def _bosluklu(r):
    return any(_bos_mu(h) for h in r[:_son_dolu(r)])


def _grup_satiri(bak, u, i, bos=2):
    # "Sevk;;Tutar;" (birleştirilmiş grup adları) ya da "Rapor;;;" altında dolu, yinelenmeyen, kod gibi durmayan adlar: başlık alttadır.
    # Yalnız son sütunu adsız üst satır (bos=1) başlık olarak kalır, söylenir (baslik_bul).
    # Adı altındaki satırlarda aynı sütunda yineleniyorsa ("Bursa", "gri") o satır veridir.
    adlar = [_kirp(h) for h in bak[i]] if i < len(bak) else []
    return (len(adlar) >= 3 and '' not in adlar and len(set(adlar)) == len(adlar) and (_bosluklu(bak[u]) or _son_dolu(bak[u]) == 1 or len(adlar) - _son_dolu(bak[u]) >= bos)
            and not any(re.match(r'\S*[0-9]', a) for a in adlar)
            and not any(len(r) > c and _kirp(r[c]) == a for r in bak[i + 1:] for c, a in enumerate(adlar)))


def baslik_bul(satirlar, alanlar=None):
    """Başlığın yeri ve emin olunmayan seçimin uyarısı: {'indeks', 'uyarilar'} (indeks 0 tabanlı, boş dosyada -1; kural ice-aktarma.mjs baslikBul)."""
    i = baslik_satiri_bul(satirlar, alanlar)
    if i < 0 or (alanlar and basliklari_esle([_kirp(h) for h in satirlar[i]], alanlar)['eslesme']):
        return {'indeks': i, 'uyarilar': []}
    bak = satirlar[:20]
    # Son sütunu yer yer boş tabloda adsız sütun "not" sütunudur, söylenmez
    if _grup_satiri(bak, i, i + 1, 1) and all(_son_dolu(r) in (0, len(bak[i + 1])) for r in bak[i + 2:]):
        return {'indeks': i, 'uyarilar': [{'kod': 'baslik-iki-katli', 'satir': i + 1, 'alt': i + 2}]}
    ust = next((k for k in range(i - 1, -1, -1) if _son_dolu(bak[k])), -1)
    if ust < 0:
        return {'indeks': i, 'uyarilar': []}
    tur = [[_hucre_turu(h) for h in r] for r in bak]
    if ust < i - 1 or len(bak[ust]) < len(bak[i]) or not _grup_satiri(bak, ust, i) or any(_sutun_kaniti(tur, i, c) for c in range(len(bak[i]))):
        return {'indeks': i, 'uyarilar': []}
    return {'indeks': i, 'uyarilar': [{'kod': 'baslik-iki-katli', 'satir': i + 1, 'ust': ust + 1}]}


_YIL = re.compile('(19|20)[0-9][0-9]')
_RAKAM = re.compile('[0-9]')


def _altta_baslik(bak, i):
    # Dar tabloda üstteki "Şirket;1000" bilgi satırı başlık sanılmasın (kural ve gerekçe ice-aktarma.mjs alttaBaslik)
    dolu = [_son_dolu(r) for r in bak]
    w = [x for x in dolu if x]
    en = max((min(a, b) for a, b in zip(w, w[1:])), default=0)   # en geniş tutarlı blok: art arda en az iki satır
    if en < 2:
        return i
    tur = [[_hucre_turu(h) for h in r[:en]] for r in bak]

    def metin(j):
        return dolu[j] >= en and all(t == 'metin' for t in tur[j])
    k = i if metin(i) else next((j for j in range(i + 1, len(bak)) if metin(j)), i)
    # Seçilen satır sayı ya da tarih taşıyorsa (yıl değilse) adları olan bir başlık değildir: aradaki satırların türü engel sayılmaz
    bilgi = any(t and t != 'metin' and not _YIL.fullmatch(_kirp(h)) for t, h in zip(tur[i], bak[i]))
    for c in range(en) if k > i else ():
        if bilgi:
            alt = [_kirp(r[c]) for r in bak[k + 1:] if len(r) > c and not _bos_mu(r[c])]
            if len(alt) > 1 and not _RAKAM.search(bak[k][c]) and all(_RAKAM.search(h) for h in alt):
                return k
            continue
        if _sutun_kaniti(tur, k, c) and not _KOD.fullmatch(_kirp(bak[k][c])):   # "P/80298" altında sayı: ad değil, karışık kod sütunu
            t = next(r[c] for r in tur[k + 1:] if len(r) > c and r[c])
            if not any(len(r) > c and r[c] == t for r in tur[i:k]):
                return k
    return i


def _ustte_baslik(bak, i):
    # Seçilen satır olağandan genişse (birleşmiş iki satır) üstteki olağan genişlikte dolu satır başlıktır (açıklaması .mjs'te)
    boy = [len(r) for r in bak if any(not _bos_mu(h) for h in r)]
    olagan = _en_sik(boy)
    if olagan < 2 or len(bak[i]) <= olagan or boy.count(olagan) * 2 < len(boy):
        return i
    if len(next((r for r in bak[i + 1:] if _son_dolu(r)), [])) > olagan:   # altı da geniş: birleşmiş satır değil, tablonun kendisi
        return i
    return next((k for k, r in enumerate(bak[:i]) if len(r) == olagan and not any(_bos_mu(h) for h in r)
                 and any(sayi_coz(h)['durum'] == 'gecersiz' for h in r)), i)


_TARIH = re.compile(r'[0-9]{1,4}[./-][0-9]{1,2}[./-][0-9]{1,4}([ T][0-9]{1,2}:[0-9]{2}(:[0-9]{2})?)?')


def veri_satiri_mi(hucreler):
    """Satır veri gibi mi görünüyor: dolu hücrelerinin hepsi sayı ya da tarih (başlık olamaz). Boş satırda False."""
    dolu = [h for h in (_kirp('' if h is None else str(h)) for h in hucreler) if h != '']
    return len(dolu) > 0 and all(_TARIH.fullmatch(h) is not None or sayi_coz(h)['durum'] != 'gecersiz' for h in dolu)


# ------------------------------------------------------------------ (c) Sayılar

PARA = re.compile(r'^(₺|TL|TRY|\$|€|USD|EUR)|(₺|TL|TRY|\$|€|USD|EUR)$', re.I)


def _sayi_degeri(t, eksi):
    n = float(t)
    if not math.isfinite(n):
        return None
    d = -n if eksi else n
    return 0 if d == 0 else d


# Boş yerine tek başına yazılan tire ("-", "₺ -"; muhasebe biçiminde sıfır ya da boş) boş sayılır.
TEK_TIRE = re.compile(r'(?:₺|TL|TRY|\$|€|USD|EUR)?\s*[-\u2010-\u2015\u2212]\s*(?:₺|TL|TRY|\$|€|USD|EUR)?', re.I)


def _eksi_duzle(s):
    """Eksi yazımları (K3 eki): −250 (U+2212) ve bitişik –250 düz eksi olur; tire yalnız başta ya da sondaysa eksidir."""
    s = re.sub(r'(?i)^(\(?\s*(?:₺|TL|TRY|\$|€|USD|EUR)?\s*)(?:[\u2010\u2011\u2212\ufe63\uff0d]|[\u2012\u2013](?=\S))', r'\1-', s)
    return re.sub(r'(\S)(\s*)(?:[\u2010\u2011\u2212\ufe63\uff0d]|(?<!\s)[\u2012\u2013])\Z', r'\1\2-', s)


def sayi_coz(v, dil=None):
    """Metinden sayı, nasıl okunduğuyla: {'deger', 'durum', 'adaylar'?, 'yuzde'?}. Kural ice-aktarma.mjs sayiCoz ile aynı:
    tek okumaya izin veren yazım okunur; tek ayraç + 3 rakam, ayraç dilin binlik ayracı değilse 'belirsiz' döner."""
    gecersiz = {'deger': None, 'durum': 'gecersiz'}
    if isinstance(v, bool):
        return gecersiz
    if isinstance(v, (int, float)):
        return {'deger': 0 if v == 0 else v, 'durum': 'sayi'} if math.isfinite(v) else gecersiz
    if v is None:
        return {'deger': None, 'durum': 'bos'}
    s = _kirp(str(v))
    if not s:
        return {'deger': None, 'durum': 'bos'}
    if TEK_TIRE.fullmatch(s):
        return {'deger': None, 'durum': 'bos'}
    eksi = yuzde = False
    if len(s) > 2 and s[0] == '(' and s[-1] == ')':
        eksi, s = True, s[1:-1]
    s = PARA.sub('', re.sub('[ \u00a0\u2009\u202f]', '', _eksi_duzle(s)))
    if s.startswith('%'):
        yuzde, s = True, s[1:]
    elif s.endswith('%'):
        yuzde, s = True, s[:-1]
    if s[:1] in ('-', '+'):
        eksi = eksi or s[0] == '-'
        s = s[1:]
    elif not eksi and s.endswith('-'):
        eksi, s = True, s[:-1]
    s = PARA.sub('', s)
    ek = {'yuzde': True} if yuzde else {}

    def sonuc(t):
        d = _sayi_degeri(t, eksi)
        return gecersiz if d is None else {'deger': d, 'durum': 'sayi', **ek}
    if re.fullmatch(r'\d+(\.\d+)?[eE][-+]?\d+', s, re.A):
        return sonuc(s)
    if not re.fullmatch(r'\d[\d.,]*\d|\d|[.,]\d+', s, re.A):
        return gecersiz
    nokta, virgul = s.count('.'), s.count(',')
    if not nokta and not virgul:
        return sonuc(s)
    if nokta and virgul:
        ond = '.' if s.rfind('.') > s.rfind(',') else ','
        binl = ',' if ond == '.' else '.'
        if (nokta if ond == '.' else virgul) != 1:
            return gecersiz
        tam, kesir = s.split(ond)
        if not re.fullmatch(r'\d{1,3}(' + re.escape(binl) + r'\d{3})+', tam, re.A):
            return gecersiz
        return sonuc(tam.replace(binl, '') + '.' + kesir)
    c = '.' if nokta else ','
    if (nokta or virgul) > 1:
        return sonuc(s.replace(c, '')) if re.fullmatch(r'\d{1,3}(' + re.escape(c) + r'\d{3})+', s, re.A) else gecersiz
    a, b = s.split(c)
    if not (len(b) == 3 and 1 <= len(a) <= 3 and a[0] != '0'):
        return sonuc((a or '0') + '.' + b)
    if dil and c == {'tr': '.', 'en': ','}.get(dil):
        return sonuc(a + b)
    return {'deger': None, 'durum': 'belirsiz', 'adaylar': [_sayi_degeri(a + '.' + b, eksi), _sayi_degeri(a + b, eksi)], **ek}


def sayi_oku(v, dil=None):
    """Kısa yol: sayı ya da None (boş, geçersiz ve belirsiz None)."""
    r = sayi_coz(v, dil)
    return r['deger'] if r['durum'] == 'sayi' else None


def sutunu_coz(degerler, dil=None):
    """Bir sütunun değerleri: belirsiz hücre sütundaki tek okunuşlu hücrelerin kanıtıyla çözülür ("1,125" yanında "2,5"
    varsa virgül ondalık). Çözülende 'sutundan': True; kanıt yoksa ya da çelişiyorsa belirsiz kalır (kural .mjs ile aynı)."""
    sonuclar = [sayi_coz(v, dil) for v in degerler]
    rol = {'.': set(), ',': set()}
    for v, r in zip(degerler, sonuclar):
        if r['durum'] != 'sayi' or not isinstance(v, str):
            continue
        t = re.sub(r'[^0-9.,]', '', v)
        n, v2 = t.count('.'), t.count(',')
        if n and v2:
            o = '.' if t.rfind('.') > t.rfind(',') else ','
            rol[o].add('ondalik')
            rol[',' if o == '.' else '.'].add('binlik')
        elif n + v2 > 1:
            rol['.' if n else ','].add('binlik')
        elif n + v2 == 1:
            a, b = t.split('.' if n else ',')
            if not (len(b) == 3 and 1 <= len(a) <= 3 and a[0] != '0'):
                rol['.' if n else ','].add('ondalik')
    cikti = []
    for v, r in zip(degerler, sonuclar):
        k = rol[',' if ',' in str(v) else '.'] if r['durum'] == 'belirsiz' else None
        if not k or len(k) != 1:
            cikti.append(r)
            continue
        ek = {x: y for x, y in r.items() if x not in ('adaylar', 'durum')}
        cikti.append({**ek, 'deger': r['adaylar'][0 if 'ondalik' in k else 1], 'durum': 'sayi', 'sutundan': True})
    return cikti


# ------------------------------------------------------------------ (e) Örnek satır

def ornek_satir_mi(hucreler):
    """Bir hücre tam "ÖRNEK", "ÖRNEK-1", "sample_2" ya da ilk dolu hücre "Örnek …" ile başlıyor."""
    anahtar = [baslik_anahtari(h) for h in hucreler]
    if any(re.fullmatch(r'(ornek|sample)(_?\d+)?', k) for k in anahtar):
        return True
    ilk = next((k for k in anahtar if k), None)
    return ilk is not None and re.match(r'(ornek|sample)(_?\d+)?_', ilk) is not None


# ------------------------------------------------------------------ (i) Dışa aktarma

TEHLIKELI = re.compile(r'[=+\-@\t\r]')
SAYI_METNI = re.compile(r'[-+]?\d[\d.,]*', re.A)


def _korunur_mu(s):
    return TEHLIKELI.match(s) is not None and SAYI_METNI.fullmatch(s) is None


def _js_sayi(v):
    """JavaScript String(sayı) ile aynı yazım (iki uygulamanın dışa aktarması aynı kalsın)."""
    f = float(v)
    if f == 0:
        return '0'
    isaret, rakamlar, us = Decimal(repr(f)).normalize().as_tuple()
    r = ''.join(map(str, rakamlar))
    k, n = len(r), len(r) + us
    on = '-' if isaret else ''
    if 0 < n <= 21:
        return on + (r + '0' * (n - k) if k <= n else r[:n] + '.' + r[n:])
    if -6 < n <= 0:
        return on + '0.' + '0' * -n + r
    e = n - 1
    return on + r[0] + ('.' + r[1:] if k > 1 else '') + 'e' + ('+' if e >= 0 else '-') + str(abs(e))


def csv_hucre(v, ayrac=';', dil='tr'):
    """Tek CSV hücresi: formül sayılacak metne ' konur ("-5" gibi sayı metni hariç), sayı dilin ondalık ayracıyla yazılır."""
    if v is None:
        s = ''
    elif isinstance(v, bool):
        s = ('evet' if v else 'hayır') if dil == 'tr' else ('yes' if v else 'no')
    elif isinstance(v, (int, float)):
        s = '' if not math.isfinite(v) else _js_sayi(v).replace('.', ',', 1) if dil == 'tr' else _js_sayi(v)
    else:
        s = str(v)
        if _korunur_mu(s):
            s = "'" + s
    return '"' + s.replace('"', '""') + '"' if ayrac in s or re.search('["\r\n]', s) else s


def csv_yaz(satirlar, ayrac=';', dil='tr', bom=True):
    """Satırlar (ilk satır başlık) → BOM'lu, CRLF'li CSV metni."""
    return ('\ufeff' if bom else '') + '\r\n'.join(ayrac.join(csv_hucre(h, ayrac, dil) for h in r) for r in satirlar) + '\r\n'


def _koruma_al(s):
    return s[1:] if s[:1] == "'" and _korunur_mu(s[1:]) else None


# ------------------------------------------------------------------ Bütün tablo

def _sutun_harfi(i):
    return (_sutun_harfi(i // 26 - 1) if i >= 26 else '') + chr(65 + i % 26)


def uyari_metni(u, dil='tr'):
    """Uyarının cümlesi: dil 'tr' (varsayılan) ya da 'en' (ice-aktarma.mjs uyariMetni ile aynı metin)."""
    en = dil == 'en'

    def ad(a):
        return ('tab' if en else 'sekme') if a == '\t' else f'"{a}"'
    kod, y = u['kod'], u.get('yutulan', 0)
    if kod == 'ayrac-belirsiz':
        return (f"The delimiter {ad(u['ayrac'])} was chosen, but {ad(u['diger'])} also splits the file consistently; if "
                "the columns look wrong, the delimiter must be chosen by hand."
                if en else
                f"Ayraç {ad(u['ayrac'])} seçildi, ama dosya {ad(u['diger'])} ile de tutarlı bölünüyor; sütunlar yanlışsa "
                "ayraç elle seçilmeli.")
    if kod == 'alan-sayisi':
        return (f"{u['sayi']} row(s) were not imported because their number of fields does not match the header (header: "
                f"{u['beklenen']} fields; too many in {u['fazla']}, missing in {u['eksik']}); first one: row {u['ilk']}. "
                + (f"A misplaced quotation mark left {y} more row(s) inside these cells; {u['sayi'] + y} rows are missing in total. " if y else '')
                + "Totals may be incomplete."
                if en else
                f"{u['sayi']} satırın alan sayısı başlıkla tutmuyor (başlıkta {u['beklenen']} alan; {u['fazla']} satırda "
                f"fazla, {u['eksik']} satırda eksik); ilk örnek: satır {u['ilk']}. "
                + (f"Yanlış yerdeki tırnak yüzünden {y} satır daha bu hücrelerin içinde kaldı; alınmayan toplam {u['sayi'] + y} satır. " if y else '')
                + "Bu satırlar alınmadı: toplamlar eksik olabilir.")
    if kod == 'alan-dolduruldu':
        return (f"Fields were missing at the end of {u['sayi']} row(s); they were read as empty cells (header: "
                f"{u['beklenen']} fields; first one: row {u['ilk']}). These rows must be checked in the preview."
                if en else
                f"{u['sayi']} satırın sonunda alan eksikti, boş hücre sayıldı (başlıkta {u['beklenen']} alan; ilk örnek: "
                f"satır {u['ilk']}). Bu satırlar önizlemede kontrol edilmeli.")
    if kod == 'onay-gerekir':
        return (f"Most rows ({u['sayi']} of {u['veri']}) have fewer fields than the header. Either the empty last columns "
                "were not written, or a column is missing from the middle; the file alone cannot tell. Nothing should be "
                "saved until the columns are checked in the preview and confirmed."
                if en else
                f"Satırların çoğunda ({u['veri']} satırın {u['sayi']} tanesi) başlıktakinden az alan var. Boş son sütunlar "
                "yazılmamış ya da ortadan bir sütun düşmüş olabilir; dosyadan anlaşılmıyor. Sütunlar önizlemede kontrol "
                "edilip onaylanmadan kaydedilmemeli.")
    if kod == 'baslik-yok-gibi':
        return (f"There seems to be no header: every cell in row {u['satir']} is a number or a date. The columns were "
                "numbered and this row was read as data."
                if en else
                f"Başlık yok gibi görünüyor: {u['satir']}. satırın bütün hücreleri sayı ya da tarih. Sütunlar numaralandı, "
                "bu satır veri olarak alındı.")
    if kod == 'baslik-iki-katli' and 'alt' in u:
        return (f"The column names were taken from row {u['satir']}, but row {u['alt']} below it also looks like a header. If row {u['alt']} is the header, "
                "it must be chosen by hand."
                if en else
                f"Sütun adları {u['satir']}. satırdan alındı, ama altındaki {u['alt']}. satır da başlığa benziyor. Başlık {u['alt']}. satırsa elle "
                "seçilmeli.")
    if kod == 'baslik-iki-katli':
        return (f"The column names were taken from row {u['satir']}; row {u['ust']} above it was treated as group names. If row {u['ust']} is "
                "the header, it must be chosen by hand."
                if en else
                f"Sütun adları {u['satir']}. satırdan alındı; üstündeki {u['ust']}. satır grup adı sayıldı. Başlık {u['ust']}. satırsa elle "
                "seçilmeli.")
    if kod == 'kodlama-supheli':
        return ('The character encoding of the file was not recognised (it does not look like UTF-8, UTF-16 or '
                'Windows-1254); letters may be garbled. If so, the file must be saved as UTF-8 and uploaded again.'
                if en else
                'Dosyanın karakter kodlaması tanınmadı (UTF-8, UTF-16 ya da Windows-1254 gibi durmuyor); harfler bozuk '
                'görünebilir. Bozuksa dosya UTF-8 olarak kaydedilip yeniden yüklenmeli.')
    if kod == 'ters-bolu-kacis':
        return (f"A delimiter written with a backslash was read as part of the cell in {u['sayi']} place(s)."
                if en else
                f"{u['sayi']} yerde ters bölüyle yazılmış ayraç hücrenin içinde sayıldı.")
    if kod == 'cok-satirli-hucre':
        return (f"In {u['sayi']} row(s) a cell spans several lines that look like table rows (first one: row {u['ilk']}); a "
                f"misplaced quotation mark may have swallowed {y} row(s). The number of rows must be compared with the source."
                if en else
                f"{u['sayi']} satırda bir hücre birden çok satıra yayılıyor ve içindekiler tablo satırına benziyor (ilk örnek: "
                f"satır {u['ilk']}); yanlış yerdeki bir tırnak {y} satırı yutmuş olabilir, satır sayısı kaynakla "
                "karşılaştırılmalı.")
    if kod == 'kayma-supheli':
        return (f"{u['sayi']} row(s) may contain an extra field, so their columns may have shifted (header: {u['beklenen']} "
                f"fields; first one: row {u['ilk']}). These rows must be checked in the preview."
                if en else
                f"{u['sayi']} satırda fazladan bir alan olabilir, sütunları kaymış olabilir (başlıkta {u['beklenen']} alan; ilk "
                f"örnek: satır {u['ilk']}). Bu satırlar önizlemede kontrol edilmeli.")
    return kod


def yazma_engeli(t):
    """Tam liste yazan akış (listede olmayanı pasife alan, hurdaya ayıran, silen) yazmadan ÖNCE çağırır. None: yazılabilir;
    değilse yazma durur: {'onay_gerekir', 'satirlar': [{'satir', 'neden'}]} (ice-aktarma.mjs yazmaEngeli; cümlesi kod_metni)."""
    satirlar = [{'satir': a['satir'], 'neden': a['neden']} for a in t.get('atlananlar') or [] if a['neden'] != 'bos-satir']
    satirlar += [{'satir': n, 'neden': 'dolduruldu'} for n in t.get('doldurulanlar') or []]
    for kod, neden in (('cok-satirli-hucre', 'satir-yutmus'), ('kayma-supheli', 'kayma-supheli')):
        satirlar += [{'satir': n, 'neden': neden} for u in t.get('uyarilar') or [] if u['kod'] == kod for n in u['satirlar']]
    satirlar.sort(key=lambda x: x['satir'])
    onay = bool(t.get('onay_gerekir'))
    return {'onay_gerekir': onay, 'satirlar': satirlar} if satirlar or onay else None


def kapanacaklar(mevcut_anahtarlar, gelen_anahtarlar, satirlar=None, onaylanan=None):
    """Listede olmadığı için kapanacak (silinecek, pasife alınacak, hurdaya ayrılacak) kayıtlar: yazmadan ÖNCE hesaplanır ve
    gösterilir; yalnız dönüşteki 'kapat' kapatılır. gelen_anahtarlar: dosyadaki HER veri satırının anahtarı, uygulamanın
    reddettikleri dahil. satirlar: aynı sırada Excel satır numaraları. onaylanan: kullanıcının gördüğü ve onayladığı anahtarlar.
    → {'kapanacak', 'sayi', 'mevcut', 'oran', 'bos_anahtarlar', 'onay_gerekir', 'kapat'}. Kapanacak yoksa onay istenmez; anahtarı
    boş satır varsa 'kapat' hep boştur (kural ve gerekçe ice-aktarma.mjs kapanacaklar)."""
    def yaz(a):
        return _kirp('' if a is None else str(a))
    gelen, bos = set(), []
    for i, a in enumerate(gelen_anahtarlar):
        k = yaz(a)
        if k == '':
            bos.append(satirlar[i] if satirlar else i + 1)
        else:
            gelen.add(k)
    mevcut = list(dict.fromkeys(k for k in map(yaz, mevcut_anahtarlar) if k != ''))
    kapanacak = [k for k in mevcut if k not in gelen]
    onay = set(map(yaz, onaylanan or []))
    kapat = [] if bos else [k for k in kapanacak if k in onay]
    return {'kapanacak': kapanacak, 'sayi': len(kapanacak), 'mevcut': len(mevcut), 'oran': len(kapanacak) / len(mevcut) if mevcut else 0,
            'bos_anahtarlar': bos, 'onay_gerekir': len(kapat) < len(kapanacak), 'kapat': kapat}


def kapanacak_metni(k, dil='tr'):
    """kapanacaklar sonucunun cümlesi ('': söylenecek bir şey yok). Anahtar listesini çağıran, sayının yanında tam gösterir."""
    if not k['sayi']:
        return ''
    en, sayi, mevcut, b = dil == 'en', k['sayi'], k['mevcut'], k['bos_anahtarlar']
    y = '<1' if k['oran'] * 100 < 1 else str(math.floor(k['oran'] * 100))
    if b:
        return (f'{sayi} current record(s) are not in the list, but {len(b)} row(s) in the file have no key (first one: row {b[0]}), '
                'so it is not known which record they belong to. Nothing was closed; the file must be corrected.'
                if en else
                f'Mevcut {sayi} kayıt listede yok, ama dosyada {len(b)} satırın anahtarı boş (ilk örnek: satır {b[0]}); hangi kayda '
                'ait oldukları bilinmiyor. Hiçbir kayıt kapatılmadı; dosya düzeltilmeli.')
    if not k['onay_gerekir']:
        return ''
    return (f'{sayi} of {mevcut} current record(s) ({y}%) are not in the list and will be closed. None of them is closed until '
            'the list is checked and confirmed.'
            if en else
            f'Mevcut {mevcut} kaydın {sayi} tanesi (%{y}) listede yok ve kapanacak. Liste kontrol edilip onaylanmadan hiçbiri '
            'kapatılmaz.')


def tablo_oku(girdi, ayrac=None, alanlar=None, baslik_satiri=None, en_cok_satir=SINIRLAR['satir'],
              en_cok_bayt=SINIRLAR['bayt'], en_uzun_hucre=SINIRLAR['hucre'], ornek_denetimi=True, bos_baslik='Sütun {harf}', baslik_var=None):
    """Dosya baytlarını ya da yapıştırılan metni tabloya çevirir; hücreler metin kalır.
    → {'basliklar', 'anahtarlar', 'satirlar': [{'satir', 'hucreler', 'kayit'?}], 'atlananlar': [{'satir', 'neden', 'sutun'?,
       'alan'?, 'beklenen'?, 'hucreler'?}], 'doldurulanlar': [satir], 'onay_gerekir', 'uyarilar': [{'kod', …}],
       'ozet': {'veri', 'okunan', 'atlanan', 'doldurulan'}, 'kodlama', 'ayrac', 'baslik_satiri', 'baslik_hucreleri', 'eslesme'?, 'eksik'?, 'eslenmeyenler'?}; satir Excel satır numarasıdır, baslik_satiri 0: başlık yok.
    Fazla alanlı ve ortadan alanı düşmüş satır kaydırılmaz, atlananlar'a hücreleriyle girer; sonda eksik alan boş hücredir
    (doldurulanlar). onay_gerekir: kullanıcı önizlemeyi onaylamadan kaydetme. baslik_var False: ilk satır veri, True: ilk satır
    sayı da olsa başlık (ayrıntı ice-aktarma.mjs tabloOku)."""
    uyarilar = []
    if isinstance(girdi, str):
        if len(girdi) > en_cok_bayt:
            raise IceAktarmaHatasi('bayt-siniri', {'sinir': en_cok_bayt, 'bulunan': len(girdi)})
        if '\x00' in girdi:
            raise IceAktarmaHatasi('metin-degil')
        metin, kodlama = girdi[1:] if girdi.startswith('\ufeff') else girdi, 'metin'
    else:
        if len(girdi) > en_cok_bayt:
            raise IceAktarmaHatasi('bayt-siniri', {'sinir': en_cok_bayt, 'bulunan': len(girdi)})
        c = metin_coz(girdi)
        metin, kodlama = c['metin'], c['kodlama']
        suphe = kodlama_suphesi(girdi) if kodlama == 'windows-1254' else None
        if suphe:
            uyarilar.append({'kod': 'kodlama-supheli', 'neden': suphe})
    if _bos_mu(metin):
        raise IceAktarmaHatasi('bos')
    oku = satirlari_oku(metin, ayrac)
    ham, ayrac = oku['satirlar'], oku['ayrac']
    uyarilar.extend(oku['uyarilar'])
    basliksiz = False
    if baslik_var is False:
        bi, basliksiz = next((i for i, r in enumerate(ham) if any(not _bos_mu(h) for h in r)), -1), True
        if bi < 0:
            raise IceAktarmaHatasi('bos')
    elif baslik_satiri:
        bi = baslik_satiri - 1
        if bi >= len(ham):
            raise IceAktarmaHatasi('baslik-yok')
    else:
        yer = baslik_bul(ham, alanlar)
        bi = yer['indeks']
        uyarilar.extend(yer['uyarilar'])
        if bi < 0:
            raise IceAktarmaHatasi('bos')
        basliksiz = baslik_var is not True and veri_satiri_mi(ham[bi]) and not (alanlar and basliklari_esle([_kirp(h) for h in ham[bi]], alanlar)['eslesme'])

    def temiz(r):
        return [k if (k := _koruma_al(h)) is not None else _kirp(h) for h in r]
    bas = [] if basliksiz else temiz(ham[bi])
    ilk_veri = bi if basliksiz else bi + 1
    govde = [temiz(r) for r in ham[ilk_veri:]]
    while govde and all(h == '' for h in govde[-1]):
        govde.pop()
    if len(govde) > en_cok_satir:
        raise IceAktarmaHatasi('satir-siniri', {'sinir': en_cok_satir, 'bulunan': len(govde)})
    denetim = alan_sayisi_denetle(govde, -1, ayrac, ham[ilk_veri:]) if basliksiz else alan_sayisi_denetle([bas, *govde], 0, ayrac, ham[bi:])
    genislik = denetim['genislik']
    kaydir = ilk_veri + (0 if basliksiz else -1)   # denetimin satır numarası + kaydir = Excel satırı
    tutmayan = {a['satir'] + kaydir: a for a in denetim['atlananlar']}
    kisa = {n + kaydir for n in denetim['doldurulanlar']}
    goruldu, basliklar = {}, []
    for i in range(genislik):
        t = (bas[i] if i < len(bas) else '') or bos_baslik.replace('{harf}', _sutun_harfi(i))
        goruldu[t] = goruldu.get(t, 0) + 1
        basliklar.append(f'{t} ({goruldu[t]})' if goruldu[t] > 1 else t)
    sonuc = {'basliklar': basliklar, 'anahtarlar': [baslik_anahtari(b) for b in basliklar], 'satirlar': [],
             'atlananlar': [], 'doldurulanlar': [], 'onay_gerekir': denetim['onay_gerekir'], 'kodlama': kodlama, 'ayrac': ayrac,
             'baslik_satiri': 0 if basliksiz else bi + 1, 'baslik_hucreleri': bas}
    esle = None
    if alanlar is not None:
        esle = basliklari_esle(basliklar, alanlar)
        sonuc.update(esle)
    if basliksiz and baslik_var is not False:
        uyarilar.append({'kod': 'baslik-yok-gibi', 'satir': bi + 1})
    for u in denetim['uyarilar']:
        u = {**u, 'ilk': u['ilk'] + kaydir} if 'ilk' in u else u
        uyarilar.append({**u, 'satirlar': [n + kaydir for n in u['satirlar']]} if 'satirlar' in u else u)
    for j, r in enumerate(govde):
        satir = ilk_veri + 1 + j
        hucreler = [r[i] if i < len(r) else '' for i in range(genislik)]
        if all(h == '' for h in r):
            sonuc['atlananlar'].append({'satir': satir, 'neden': 'bos-satir'})
            continue
        t = tutmayan.get(satir)
        if t:
            sonuc['atlananlar'].append({'satir': satir, 'neden': t['neden'], 'alan': t['alan'], 'beklenen': t['beklenen'], 'hucreler': r,
                                        **({'yutulan': t['yutulan']} if 'yutulan' in t else {})})
            continue
        uzun = next((i for i, h in enumerate(hucreler) if len(h) > en_uzun_hucre), -1)
        if uzun >= 0:
            sonuc['atlananlar'].append({'satir': satir, 'neden': 'uzun-hucre', 'sutun': basliklar[uzun]})
            continue
        if ornek_denetimi and ornek_satir_mi(hucreler):
            sonuc['atlananlar'].append({'satir': satir, 'neden': 'ornek'})
            continue
        if satir in kisa:
            sonuc['doldurulanlar'].append(satir)
        kayit = {a: hucreler[i] for a, i in esle['eslesme'].items()} if esle else None
        sonuc['satirlar'].append({'satir': satir, 'hucreler': hucreler, 'kayit': kayit} if esle else {'satir': satir, 'hucreler': hucreler})
    if any('satirlar' in u for u in uyarilar):   # başka nedenle atlanan satır yalnız o nedenle sayılır
        atlanan = {a['satir'] for a in sonuc['atlananlar']}

        def suz(u):
            kal = [i for i, n in enumerate(u['satirlar']) if n not in atlanan]
            u = {**u, 'satirlar': [u['satirlar'][i] for i in kal]}
            if 'yutulanlar' in u:
                y = [u['yutulanlar'][i] for i in kal]
                u.update(yutulan=sum(y), yutulanlar=y)
            return u
        yeni = [suz(u) if 'satirlar' in u else u for u in uyarilar]
        uyarilar = [{**u, 'sayi': len(u['satirlar']), 'ilk': u['satirlar'][0]} if 'satirlar' in u else u for u in yeni if u.get('satirlar', 1)]
    dolan = sonuc['doldurulanlar']   # başka nedenle atlanan (örnek satır, uzun hücre) dolduruldu sayılmaz
    sonuc['uyarilar'] = [{**u, 'sayi': len(dolan), 'ilk': dolan[0]} if u['kod'] == 'alan-dolduruldu' else u
                         for u in uyarilar if u['kod'] != 'alan-dolduruldu' or dolan]
    sonuc['ozet'] = {'veri': len(govde), 'okunan': len(sonuc['satirlar']), 'atlanan': len(sonuc['atlananlar']),
                     'doldurulan': len(dolan)}
    if y := sum(u.get('yutulan', 0) for u in sonuc['uyarilar']):   # hücrelerin içinde kalan dosya satırı: 'veri' bunları içermez
        sonuc['ozet']['yutulan'] = y
    return sonuc
