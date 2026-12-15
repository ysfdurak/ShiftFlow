"""Tarayıcı demosunda masaüstünün adımları (eşitleme, 15 Aralık 2026). Playwright, örnek veri.

Her yeni form gerçek tıklamayla doldurulur ve adımın hatasız eklendiği adım listesinden okunur."""
import re

from test_web_ciddiyet1 import _ac
from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü


def _ornek(pg):
    pg.click("[data-act=sample]")
    pg.wait_for_selector("#grid tbody tr")


def _ac_form(pg, ad):
    pg.click("[data-act=add-menu]")
    # Ad başta eşleşir: "Birleştir" "Yazımı birleştir"i seçmesin.
    pg.locator("#add-menu button", has_text=re.compile("^" + re.escape(ad))).first.click()
    pg.wait_for_selector("#modal:not([hidden])")


def _gonder(pg):
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal", state="hidden")


def _son_adim(pg):
    pg.wait_for_function("() => !document.querySelector('#modal') || document.querySelector('#modal').hidden")
    return pg.locator(".step").last


def _hatasiz(pg, metin):
    adim = pg.locator(".step", has_text=metin).last
    adim.wait_for()
    assert "err" not in (adim.get_attribute("class") or ""), adim.inner_text()


def test_menude_motorun_butun_adimlari(tarayici, adres):  # noqa: F811
    pg = _ac(tarayici, adres)
    _ornek(pg)
    pg.click("[data-act=add-menu]")
    menu = pg.locator("#add-menu button").all_inner_texts()
    for ad in ("Sütun seç", "Yeniden adlandır", "Tip dönüştür", "Bul ve değiştir", "Boş satırları kaldır", "Aşağı doldur",
               "Boşları doldur", "Sütunlara böl", "Sütunları satırlara çevir", "Dönem filtresi", "Kural tablosu",
               "Excel'de hesaplanacak sütun", "Kopya", "Birleştir", "Alt alta ekle"):
        assert any(t.startswith(ad) for t in menu), ad


def test_cok_kosullu_filtre_ve_kural_tablosu(tarayici, adres):  # noqa: F811
    pg = _ac(tarayici, adres)
    _ornek(pg)
    once = pg.locator("#grid tbody tr").count()
    _ac_form(pg, "Filtre")
    pg.select_option("[data-cs=conds][data-ci='0'][data-part=column]", "Vardiya")
    pg.fill("[data-cs=conds][data-ci='0'][data-part=value]", "Gece")
    pg.click("[data-cs-add=conds]")
    pg.select_option("[data-cs=conds][data-ci='1'][data-part=column]", "Vardiya")
    pg.fill("[data-cs=conds][data-ci='1'][data-part=value]", "Sabah")
    pg.select_option("[data-cs-mode=conds]", "or")
    _gonder(pg)
    _hatasiz(pg, "VEYA")
    assert 0 < pg.locator("#grid tbody tr").count() <= once

    _ac_form(pg, "Kural tablosu")
    pg.fill("[data-k=name]", "Sınıf")
    pg.select_option("[data-cs='rules.0'][data-ci='0'][data-part=column]", "Toplanan Adet")
    pg.select_option("[data-cs='rules.0'][data-ci='0'][data-part=op]", "ge")
    pg.fill("[data-cs='rules.0'][data-ci='0'][data-part=value]", "100")
    pg.fill("[data-rule='0']", "Yüksek")
    pg.click("[data-rule-add=rules]")
    pg.select_option("[data-cs='rules.1'][data-ci='0'][data-part=column]", "Toplanan Adet")
    pg.select_option("[data-cs='rules.1'][data-ci='0'][data-part=op]", "ge")
    pg.fill("[data-cs='rules.1'][data-ci='0'][data-part=value]", "50")
    pg.fill("[data-rule='1']", "Orta")
    pg.fill("[data-k=default]", "Düşük")
    _gonder(pg)
    _hatasiz(pg, "Kurallar: Sınıf (2 kural)")
    assert pg.locator("#grid thead th", has_text="Sınıf").count() == 1


def test_temizleme_adimlari(tarayici, adres):  # noqa: F811
    pg = _ac(tarayici, adres)
    _ornek(pg)
    _ac_form(pg, "Yeniden adlandır")
    pg.fill("[data-ren='Bölge']", "Alan")
    _gonder(pg)
    _hatasiz(pg, "Yeniden adlandır: Bölge → Alan")

    _ac_form(pg, "Tip dönüştür")
    pg.select_option("[data-k=column]", "Toplanan Adet")
    pg.select_option("[data-k=to]", "integer")
    _gonder(pg)
    _hatasiz(pg, "Tip dönüştür: Toplanan Adet")

    _ac_form(pg, "Bul ve değiştir")
    pg.select_option("[data-k=column]", "Vardiya")
    pg.fill("[data-k=find]", "Gece")
    pg.fill("[data-k=replace]", "Gece vardiyası")
    _gonder(pg)
    _hatasiz(pg, "Bul/değiştir")

    _ac_form(pg, "Boşları doldur")
    pg.check("[data-multi=columns][value='Hatalı Adet']")
    pg.fill("[data-k=value]", "0")
    _gonder(pg)
    _hatasiz(pg, "Boşları doldur")

    _ac_form(pg, "Aşağı doldur")
    pg.check("[data-multi=columns][value='Vardiya']")
    _gonder(pg)
    _hatasiz(pg, "Aşağı doldur")

    _ac_form(pg, "Boş satırları kaldır")
    _gonder(pg)
    _hatasiz(pg, "Boş satırları kaldır")

    _ac_form(pg, "Sütunlara böl")
    pg.select_option("[data-k=column]", "Personel ID")
    pg.select_option("[data-k=mode]", "positions")
    pg.fill("[data-k=positions]", "1,3")
    pg.fill("[data-k=names]", "Harf, Numara")
    pg.check("[data-check=keep]")
    _gonder(pg)
    _hatasiz(pg, "Sütunlara böl")
    assert pg.locator("#grid thead th", has_text="Numara").count() == 1

    _ac_form(pg, "Sütun seç")
    for c in ("Tarih", "Personel ID", "Toplanan Adet", "Süre (dk)"):
        pg.check(f"[data-multi=columns][value='{c}']")
    _gonder(pg)
    _hatasiz(pg, "Sütun seç: 4 sütun")

    _ac_form(pg, "Sütunları satırlara çevir")
    pg.check("[data-multi=columns][value='Toplanan Adet']")
    pg.check("[data-multi=columns][value='Süre (dk)']")
    pg.fill("[data-k=name_column]", "Ölçü")
    _gonder(pg)
    _hatasiz(pg, "Satırlara çevir")
    assert pg.locator("#grid thead th", has_text="Ölçü").count() == 1


def test_donem_filtresi_excel_formulu_kopya_birlestir_alt_alta(tarayici, adres):  # noqa: F811
    pg = _ac(tarayici, adres)
    _ornek(pg)
    _ac_form(pg, "Excel'de hesaplanacak sütun")
    pg.fill("[data-k=name]", "Dakikada")
    pg.fill("[data-k=excel]", "=F2/H2")
    _gonder(pg)
    _hatasiz(pg, "Excel formülü: Dakikada")

    _ac_form(pg, "Dönem filtresi")
    pg.select_option("[data-k=column]", "Tarih")
    pg.fill("[data-k=pdate]", "2026-11-02")
    pg.select_option("[data-k=scope]", "day")
    pg.check("[data-check=shift_day]")
    _gonder(pg)
    _hatasiz(pg, "Dönem filtresi: Tarih seçili gün")

    _ac_form(pg, "Kopya")
    _gonder(pg)
    pg.wait_for_selector("#ds-list .ds-pick:has-text('Vardiya verisi kopya')")

    pg.click("#ds-list .ds-pick:has-text('Vardiya verisi')")
    _ac_form(pg, "Birleştir")
    pg.select_option("[data-k=table]", "Personel listesi")
    pg.wait_for_selector("[data-key='0'][data-side='1']")
    _gonder(pg)
    pg.wait_for_selector("#ds-list .ds-pick:has-text('Vardiya verisi birleşik')")

    pg.click("#ds-list .ds-pick:has-text('Vardiya verisi')")
    _ac_form(pg, "Alt alta ekle")
    pg.check("[data-multi=others][value='Vardiya verisi kopya']")
    pg.fill("[data-k=source_column]", "Kaynak")
    _gonder(pg)
    pg.wait_for_selector("#ds-list .ds-pick:has-text('birleşik liste')")
    assert pg.locator("#grid thead th", has_text="Kaynak").count() == 1


_GORUNEN_TURKCE = """(root) => {
  const out = [];
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const n = w.currentNode, t = n.textContent.trim();
    if (!t || n.parentElement.closest('[translate=no], option[translate=no]')) continue;
    if (/[çğışöüÇĞİŞÖÜ]/.test(t)) out.push(t);
  }
  root.querySelectorAll('[aria-label], [placeholder], [title]').forEach((el) => {
    if (el.closest('[translate=no]')) return;
    for (const a of ['aria-label', 'placeholder', 'title']) {
      const v = el.getAttribute(a);
      // Tırnak içindeki ad kullanıcının sütun adıdır ("New name for 'Bölge'"), çevrilmez.
      if (v && /[çğışöüÇĞİŞÖÜ]/.test(v.replace(/'[^']*'/g, ''))) out.push(a + ': ' + v);
    }
  });
  return out;
}"""


def test_ingilizce_formlarda_turkce_kalmaz(tarayici, adres):  # noqa: F811
    """Yeni formlar İngilizce arayüzde Türkçe metin bırakmaz (sütun adları ve örnek veri hariç: translate=no)."""
    pg = _ac(tarayici, adres, lang="en")
    _ornek(pg)
    izin = set()
    for ad in ("Select columns", "Rename", "Convert type", "Find and replace", "Remove empty rows", "Fill down",
               "Fill empty cells", "Split into columns", "Unpivot columns", "Period filter", "Rule table",
               "Column calculated in Excel", "Copy", "Join", "Append", "Filter"):
        _ac_form(pg, ad)
        kalan = [t for t in pg.eval_on_selector("#modal", _GORUNEN_TURKCE) if t not in izin and "Öznitelik" not in t]
        assert not kalan, (ad, kalan)
        pg.keyboard.press("Escape")
        pg.wait_for_selector("#modal", state="hidden")
