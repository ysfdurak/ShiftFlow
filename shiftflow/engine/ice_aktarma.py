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
import csv
import io
import itertools
import math
import re
import unicodedata
from decimal import Decimal

SURUM = '1.1.0'
SINIRLAR = {'bayt': 50 * 1024 * 1024, 'satir': 100000, 'hucre': 32767}

HATA_METINLERI = {
    'bos': 'Dosya boş: okunacak satır yok.',
    'xlsx': 'Bu bir Excel çalışma kitabı (.xlsx); CSV olarak kaydedip yükleyin.',
    'xls': 'Eski Excel (.xls) ya da parola korumalı dosya; .xlsx ya da CSV olarak kaydedip yükleyin.',
    'metin-degil': 'Dosya metin değil (program, resim ya da bozuk dosya).',
    'kodlama': 'Dosyanın karakter kodlaması bozuk.',
    'bayt-siniri': 'Dosya çok büyük.',
    'satir-siniri': 'Dosyada sınırdan fazla satır var; hiçbiri alınmadı, dosyayı bölün.',
    'baslik-yok': 'Başlık satırı bulunamadı.',
    'bos-satir': 'Boş satır.',
    'ornek': 'Şablondaki örnek satır; silin ya da kendi verinizle değiştirin.',
    'uzun-hucre': 'Hücre çok uzun; kısaltılmadan alınmadı.',
}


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
        return {'metin': _cp1254(b), 'kodlama': 'windows-1254'}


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


ADAYLAR = [';', '\t', ',', '|']


_SEP = re.compile(r'\ufeff?sep=([^\r\n"])(?=\r|\n|\Z)', re.I)
_YIL_CIFTI = re.compile(r'(19|20)[0-9]{2},(19|20)[0-9]{2}')


def ayrac_bul(metin):
    """Ayracı bütün tablodan bir kez seçer (ice-aktarma.mjs ayracBul ile aynı kurallar; açıklaması orada)."""
    bildirim = _SEP.match(metin)
    if bildirim:
        return bildirim.group(1)
    en_iyi, puan, tam = None, -1, False
    for a in ADAYLAR:
        if a not in metin or (tam and a == ','):
            continue
        dolu = [r for r in csv_ayristir(metin, a, 100) if any(not _bos_mu(h) for h in r)]
        if not dolu:
            continue
        gen = []
        for r in dolu:
            k = len(r)
            while k > 0 and _bos_mu(r[k - 1]):
                k -= 1
            gen.append(k)
        say = {}
        for g in gen:
            say[g] = say.get(g, 0) + 1
        mod, mod_say = 0, 0
        for g, s in say.items():
            if s > mod_say or (s == mod_say and g > mod):
                mod, mod_say = g, s
        if mod < 2:
            continue
        bolunen = [a.join(r) for r in dolu if len(r) > 1]
        if not _YIL_CIFTI.fullmatch(_kirp(bolunen[0])) and all(sayi_coz(b)['durum'] != 'gecersiz' for b in bolunen):
            continue
        p = mod_say / len(dolu) * 10 + min(mod, 50) / 50
        if p > puan:
            puan, en_iyi, tam = p, a, mod_say == len(dolu)
    return en_iyi if en_iyi is not None else ';'


_KACIS = '\ue000'


def satirlara_ayir(metin, ayrac=None):
    """Metin → (satirlar, ayrac): başlık seçmeden bütün satırlar (ice-aktarma.mjs satirlaraAyir). "sep=;" satırı boş olur."""
    metin = metin[1:] if metin.startswith('\ufeff') else metin
    a = ayrac or ayrac_bul(metin)
    satirlar = csv_ayristir(metin, a)
    if '\\' + a in metin and _KACIS not in metin:   # ters bölüyle kaçırılmış ayraç (açıklaması ice-aktarma.mjs'te)
        diger = csv_ayristir(metin.replace('\\' + a, _KACIS), a)

        def cesit(tablo):
            return len({len(r) for r in tablo if len(r) > 1})
        if cesit(diger) < cesit(satirlar):
            satirlar = [[h.replace(_KACIS, a) for h in r] for r in diger]
    if _SEP.match(metin):
        satirlar[0] = ['']
    return satirlar, a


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
            return i
    return next((i for i, r in enumerate(bak) if dolu(r)), -1)


# ------------------------------------------------------------------ (c) Sayılar

PARA = re.compile(r'^(₺|TL|TRY|\$|€|USD|EUR)|(₺|TL|TRY|\$|€|USD|EUR)$', re.I)


def _sayi_degeri(t, eksi):
    n = float(t)
    if not math.isfinite(n):
        return None
    d = -n if eksi else n
    return 0 if d == 0 else d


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
    eksi = yuzde = False
    if len(s) > 2 and s[0] == '(' and s[-1] == ')':
        eksi, s = True, s[1:-1]
    s = PARA.sub('', re.sub('[ \u00a0\u2009\u202f]', '', s))
    if s.startswith('%'):
        yuzde, s = True, s[1:]
    elif s.endswith('%'):
        yuzde, s = True, s[:-1]
    if s[:1] in ('-', '+'):
        if s[0] == '-':
            if eksi:
                return gecersiz
            eksi = True
        s = s[1:]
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


def tablo_oku(girdi, ayrac=None, alanlar=None, baslik_satiri=None, en_cok_satir=SINIRLAR['satir'],
              en_cok_bayt=SINIRLAR['bayt'], en_uzun_hucre=SINIRLAR['hucre'], ornek_denetimi=True, bos_baslik='Sütun {harf}'):
    """Dosya baytlarını ya da yapıştırılan metni tabloya çevirir; hücreler metin kalır.
    → {'basliklar', 'anahtarlar', 'satirlar': [{'satir', 'hucreler', 'kayit'?}], 'atlananlar': [{'satir', 'neden', 'sutun'?}],
       'kodlama', 'ayrac', 'baslik_satiri', 'eslesme'?, 'eksik'?, 'eslenmeyenler'?}; satir Excel satır numarasıdır."""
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
    if _bos_mu(metin):
        raise IceAktarmaHatasi('bos')
    ham, ayrac = satirlara_ayir(metin, ayrac)
    if baslik_satiri:
        bi = baslik_satiri - 1
        if bi >= len(ham):
            raise IceAktarmaHatasi('baslik-yok')
    else:
        bi = baslik_satiri_bul(ham, alanlar)
    if bi < 0:
        raise IceAktarmaHatasi('bos')

    def temiz(r):
        return [k if (k := _koruma_al(h)) is not None else _kirp(h) for h in r]
    govde = [temiz(r) for r in ham[bi + 1:]]
    while govde and all(h == '' for h in govde[-1]):
        govde.pop()
    if len(govde) > en_cok_satir:
        raise IceAktarmaHatasi('satir-siniri', {'sinir': en_cok_satir, 'bulunan': len(govde)})
    bas = temiz(ham[bi])

    def son_dolu(r):
        k = len(r)
        while k > 0 and r[k - 1] == '':
            k -= 1
        return k
    genislik = max([son_dolu(bas)] + [son_dolu(r) for r in govde])
    goruldu, basliklar = {}, []
    for i in range(genislik):
        t = (bas[i] if i < len(bas) else '') or bos_baslik.replace('{harf}', _sutun_harfi(i))
        goruldu[t] = goruldu.get(t, 0) + 1
        basliklar.append(f'{t} ({goruldu[t]})' if goruldu[t] > 1 else t)
    sonuc = {'basliklar': basliklar, 'anahtarlar': [baslik_anahtari(b) for b in basliklar], 'satirlar': [],
             'atlananlar': [], 'kodlama': kodlama, 'ayrac': ayrac, 'baslik_satiri': bi + 1}
    esle = None
    if alanlar is not None:
        esle = basliklari_esle(basliklar, alanlar)
        sonuc.update(esle)
    for j, r in enumerate(govde):
        satir = bi + 2 + j
        hucreler = [r[i] if i < len(r) else '' for i in range(genislik)]
        if all(h == '' for h in hucreler):
            sonuc['atlananlar'].append({'satir': satir, 'neden': 'bos-satir'})
            continue
        uzun = next((i for i, h in enumerate(hucreler) if len(h) > en_uzun_hucre), -1)
        if uzun >= 0:
            sonuc['atlananlar'].append({'satir': satir, 'neden': 'uzun-hucre', 'sutun': basliklar[uzun]})
            continue
        if ornek_denetimi and ornek_satir_mi(hucreler):
            sonuc['atlananlar'].append({'satir': satir, 'neden': 'ornek'})
            continue
        kayit = {a: hucreler[i] for a, i in esle['eslesme'].items()} if esle else None
        sonuc['satirlar'].append({'satir': satir, 'hucreler': hucreler, 'kayit': kayit} if esle else {'satir': satir, 'hucreler': hucreler})
    return sonuc
