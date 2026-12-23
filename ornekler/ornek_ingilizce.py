"""Hazır örneğin İngilizcesini Türkçesinden üretir: ornekler/en/ (İngilizce arayüzde "Örneği aç" bunu yükler).

    python ornekler/ornek_ingilizce.py            -> yazar
    python ornekler/ornek_ingilizce.py kontrol    -> depodaki güncel mi, içinde Türkçe kaldı mı (test de bunu çağırır)

Türkçe örnek tek kaynaktır: sütun, sayfa, değer ve metinler SOZLUK'le, kişi adları demo evrenindeki `ad_en` ile çevrilir;
sayılar, tarihler ve bilerek konan sorunlar aynıdır. Karşılığı yazılmamış metin hata verir (yarısı Türkçe örnek çıkmasın)."""

from __future__ import annotations

import json
import os
import re
import sys

from openpyxl import Workbook, load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))
SOZLUK = {
    # sütunlar
    "Tarih": "Date", "İşlem Zamanı": "Time Stamp", "Personel No": "Staff No", "Bölge": "Zone", "Sipariş No": "Order No",
    "Toplanan Adet": "Units Picked", "Hedef Adet": "Target Units", "Süre (dk)": "Time (min)", "Hatalı Toplama": "Picking Errors",
    "Ad Soyad": "Name", "Vardiya": "Shift", "Ekip Lideri": "Team Leader", "Gerçekleşme %": "Attainment %",
    "Performans": "Performance", "Toplanan": "Picked", "Hedef": "Target", "Hatalı": "Errors", "Not": "Note",
    # tablolar, sayfalar, rapor adları
    "Toplama": "Picking", "Personel": "Staff", "Bilgi": "Info", "Ekip Özeti": "Team Summary", "Detay": "Detail",
    "Performans Dağılımı": "Performance Breakdown", "Ekiplere göre toplama": "Picking by team",
    "Vardiya sonu raporu": "End of shift report", "Vardiya sonu / Ekip Özeti": "End of shift / Team Summary",
    "WMS Toplama Performans Raporu": "WMS Picking Performance Report", "Personel Listesi": "Staff List",
    "Örnek: WMS > Raporlar > Toplama Performansı (sentetik)": "Sample: WMS > Reports > Picking Performance (synthetic)",
    # değerler
    "A Blok": "Block A", "B Blok": "Block B", "C Blok": "Block C", "Soğuk Oda": "Cold Room",
    "Gündüz": "Day", "Akşam": "Evening", "Gece": "Night", "Tanımsız": "Not listed", "Hedef yok": "No target",
    "Yüksek": "High", "Kontrol et": "Check", "Normal": "Normal", "WMS çıktısı (sentetik)": "WMS export (synthetic)",
    # formül, posta, dosya
    "EĞERHATA(YUVARLA([Toplanan Adet] / [Hedef Adet] * 100; 1); 0)": "IFERROR(ROUND([Units Picked] / [Target Units] * 100; 1); 0)",
    "EĞERHATA(YUVARLA([Toplanan] / [Hedef] * 100; 1); 0)": "IFERROR(ROUND([Picked] / [Target] * 100; 1); 0)",
    "Merhaba,\n\n{donem} vardiya sonu raporu ektedir.\n\nİyi çalışmalar.":
        "Hello,\n\nPlease find attached the end of shift report for {period}.\n\nBest regards,",
    "vardiya.amiri@example.com; depo.mudur@example.com": "shift.supervisor@example.com; warehouse.manager@example.com",
    "gece.lideri@example.com": "night.lead@example.com",
    "veri/toplama_raporu_gun1.xlsx": "data/picking_report_day1.xlsx", "veri/personel_listesi.xlsx": "data/staff_list.xlsx",
}
sys.path.insert(0, os.path.dirname(HERE))
from shiftflow.engine.excel_out import fields_en  # noqa: E402

KISILER = {k["ad"]: k["ad_en"] for k in json.load(open(os.path.join(HERE, "evren", "evren.json"), encoding="utf-8"))["kisiler"]}
# Çevrilmeyen teknik metin: işlem adları, kodlar, tarih ve sayılar
TEKNIK = re.compile(r"^(?:[a-z0-9_-]*|[PS]?\d[\d.: T-]*|r_[0-9a-f]+|WMS|)$")
DOSYALAR = {"toplama_raporu_gun1.xlsx": "picking_report_day1.xlsx", "personel_listesi.xlsx": "staff_list.xlsx"}


def ceviri(metin: str) -> str:
    if metin in SOZLUK:
        return SOZLUK[metin]
    if metin in KISILER:
        return KISILER[metin]
    if metin.startswith("{akis}"):
        return fields_en(metin)
    if TEKNIK.match(metin):
        # Rapor kimliği ayrı: iki örneği de açan kullanıcının kütüphanesinde tanımlar birbirini ezmesin.
        return re.sub(r"^r_", "r_e", metin) if metin.startswith("r_") else metin
    raise SystemExit(f"Örnekte İngilizcesi yazılmamış metin: {metin!r} (ornekler/ornek_ingilizce.py SOZLUK)")


def akis() -> str:
    def gez(o, yol=()):
        if isinstance(o, dict):
            # Vardiya adı program ayarıdır (posta alıcısı "Gece" vardiyasına bağlanır); anahtar olarak çevrilmez.
            return {k if yol[-1:] == ("per_shift",) or TEKNIK.match(k) else ceviri(k): gez(v, yol + (k,)) for k, v in o.items()}
        if isinstance(o, list):
            return [gez(v, yol) for v in o]
        return ceviri(o) if isinstance(o, str) else o

    with open(os.path.join(HERE, "ornek_vardiya_akisi.json"), encoding="utf-8") as f:
        return json.dumps(gez(json.load(f)), ensure_ascii=False, indent=2) + "\n"


def tablo(ad: str) -> list[tuple[str, list[list]]]:
    kitap = load_workbook(os.path.join(HERE, "veri", ad), read_only=True)
    return [(ceviri(s.title), [[ceviri(v) if isinstance(v, str) else v for v in satir] for satir in s.iter_rows(values_only=True)])
            for s in kitap.worksheets]


def main() -> int:
    en = os.path.join(HERE, "en")
    sorun = []
    if "kontrol" in sys.argv[1:]:
        yol = os.path.join(en, "shift_report_flow.json")
        if not os.path.exists(yol) or open(yol, encoding="utf-8").read() != akis():
            sorun.append("ornekler/en/shift_report_flow.json güncel değil")
        for tr, ing in DOSYALAR.items():
            yol = os.path.join(en, "data", ing)
            if not os.path.exists(yol) or [(s.title, [list(r) for r in s.iter_rows(values_only=True)])
                                           for s in load_workbook(yol, read_only=True).worksheets] != tablo(tr):
                sorun.append(f"ornekler/en/data/{ing} güncel değil")
        print("\n".join(sorun) + "\nÇözüm: python ornekler/ornek_ingilizce.py" if sorun else "İngilizce örnek güncel.")
        return bool(sorun)
    os.makedirs(os.path.join(en, "data"), exist_ok=True)
    with open(os.path.join(en, "shift_report_flow.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(akis())
    for tr, ing in DOSYALAR.items():
        kitap = Workbook()
        kitap.remove(kitap.active)
        for ad, satirlar in tablo(tr):
            s = kitap.create_sheet(ad)
            for satir in satirlar:
                s.append(satir)
        kitap.save(os.path.join(en, "data", ing))
    print("Yazıldı: ornekler/en/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
