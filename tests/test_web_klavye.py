"""Tarayıcı demosu: klavye erişimi, adım menüsü, diyaloglar ve akış yükleme (çok gözlü tarama, 15 Aralık 2026).

Geliştirme sunucusu (Pyodide'siz) + Playwright Chromium. Sunucu ve sayfa `test_web_sayfa_cikis.py`
ile aynı fikstürlerden gelir. Her test düzeltme olmadan düşer; adındaki M numarası bulgudur.
"""
import json

import pytest

from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü


@pytest.fixture()
def tarayici():
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(args=["--no-sandbox"])
        except Exception as exc:  # noqa: BLE001 - tarayıcı kurulu değilse atla
            pytest.skip(f"Chromium açılamadı: {exc}")
        yield b
        b.close()


def _ac(tarayici, adres, w=1350, h=900):  # noqa: F811
    pg = tarayici.new_page(viewport={"width": w, "height": h}, accept_downloads=True)
    pg.goto(adres + "?dev=1&lang=tr")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    return pg


def _odak(pg):
    return pg.evaluate("""() => { const a = document.activeElement;
        return a.tagName + ':' + (a.className || '') + ':' + (a.textContent || '').trim().slice(0, 40); }""")


def _demo(pg):
    pg.click("[data-act=demo]")
    pg.wait_for_selector(".step")


def _kume(pg, ad):
    pg.click(f"#ds-list .ds-pick:has-text('{ad}')")
    pg.wait_for_selector(f"#steps-title:has-text('{ad}')")


# ---------------------------------------------------------------- M1
def test_veri_kumesi_listesinde_tab_ilerler(tarayici, adres):  # noqa: F811
    """M1: Tab veri kümesi satırında kilitlenmez; listeden çıkıp sonraki denetimlere gider."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    pg.focus("#ds-list .ds-pick")
    gorulen = [_odak(pg)]
    for _ in range(8):
        pg.keyboard.press("Tab")
        gorulen.append(_odak(pg))
    assert len(set(gorulen)) >= 6, gorulen
    assert any("+ Dosya" in g for g in gorulen), gorulen
    # Enter seçer, odak seçilen satırda kalır
    pg.focus("#ds-list li:nth-child(2) .ds-pick")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#steps-title:has-text('Personel listesi')")
    assert "Personel listesi" in _odak(pg)


# ---------------------------------------------------------------- M4
def test_dosya_yukleme_klavyeyle_acilir(tarayici, adres, tmp_path):  # noqa: F811
    """M4: 'Kendi dosyanı yükle' klavyeyle odaklanır ve Enter dosya seçiciyi açar."""
    pg = _ac(tarayici, adres)
    pg.focus("[data-act=sample]")
    pg.keyboard.press("Tab")
    assert "Kendi dosyanı yükle" in _odak(pg)
    p = tmp_path / "k.csv"
    p.write_text("Ürün;Adet\nKalem;10\n", encoding="utf-8")
    with pg.expect_file_chooser() as fc:
        pg.keyboard.press("Enter")
    fc.value.set_files(str(p))
    pg.wait_for_selector("#ds-list .ds-pick:has-text('k')")


# ---------------------------------------------------------------- M6
def test_indirilen_akis_geri_yuklenir(tarayici, adres, tmp_path):  # noqa: F811
    """M6: 'Akışı indir' ile alınan JSON 'Akışı yükle' ile geri gelir; kaynak verisi bağlanınca hesaplanır."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    with pg.expect_download() as dl:
        pg.click("[data-act=flow-json]")
    js = tmp_path / "akis.json"
    dl.value.save_as(js)
    assert json.loads(js.read_text(encoding="utf-8"))["datasets"]
    pg.on("dialog", lambda d: d.accept())
    pg.click("[data-act=sample]")  # akışı silen başka bir iş
    pg.wait_for_function("() => document.querySelectorAll('#ds-list li').length === 2")
    with pg.expect_file_chooser() as fc:
        pg.click("#work [data-act=flow-load]")
    fc.value.set_files(str(js))
    pg.wait_for_selector("text=Akış yüklendi; kaynak verisi bekleniyor.")
    assert pg.locator("#ds-list li").count() == 4
    pg.click("[data-x=bind-sample]")
    pg.wait_for_function("() => !document.querySelector('[data-x=bind-sample]')")
    _kume(pg, "Vardiya verisi")
    assert pg.locator("#step-list .step").count() == 7
    assert pg.locator("#step-list .st-err").count() == 0


# ---------------------------------------------------------------- M35
def test_adim_menusu_ekrana_sigar(tarayici, adres):  # noqa: F811
    """M35: 1366x800'de yalnız kaynak adımıyla '+ Adım ekle' menüsü ekran dışına taşmaz."""
    pg = _ac(tarayici, adres, 1366, 800)
    pg.click("[data-act=sample]")
    pg.wait_for_selector(".step")
    pg.click("[data-act=add-menu]")
    r = pg.evaluate("""() => { const b = document.querySelector('#add-menu').getBoundingClientRect();
                              return [b.top, b.bottom, innerHeight]; }""")
    assert r[0] >= 0 and r[1] <= r[2], r
    pg.click("#add-menu button:has-text('Filtre')", timeout=3000)
    pg.wait_for_selector("#modal:not([hidden])")


# ---------------------------------------------------------------- M36
def test_adimlar_klavyeyle_secilir(tarayici, adres):  # noqa: F811
    """M36: adımlara Tab ile gelinir, Enter ara adımı önizler."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    _kume(pg, "Vardiya verisi")
    pg.focus("#step-list .step-pick[data-i='-1']")
    pg.keyboard.press("Tab")
    while "step-pick" not in _odak(pg):
        pg.keyboard.press("Tab")
    assert "2." in _odak(pg) or "1." in _odak(pg)
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#preview-title:has-text('adımdan sonra')")
    assert pg.locator("#step-list .step-pick[aria-current]").count() == 1


# ---------------------------------------------------------------- M37
def test_diyalog_odagi_icinde_tutar_ve_escape_ile_geri_verir(tarayici, adres):  # noqa: F811
    """M37: adım diyaloğunda Tab dışarı çıkmaz; Escape odağı '+ Adım ekle'ye geri verir."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    _kume(pg, "Vardiya verisi")
    pg.focus("[data-act=add-menu]")
    pg.keyboard.press("Enter")
    pg.click("#add-menu button:has-text('Hesaplanan sütun')")
    pg.wait_for_selector("#modal:not([hidden])")
    for i in range(25):
        pg.keyboard.press("Shift+Tab" if i % 7 == 6 else "Tab")
        assert pg.evaluate("() => document.querySelector('#modal-form').contains(document.activeElement)"), _odak(pg)
    pg.keyboard.press("Escape")
    assert pg.locator("#modal").is_hidden()
    assert "+ Adım ekle" in _odak(pg)


# ---------------------------------------------------------------- M14 (ekran)
def test_sorma_denince_adim_temiz_gorunmez(tarayici, adres):  # noqa: F811
    """M14: 'Bu adım için sorma' sonrası pivot adımı ✓ değil; 'uyarı yok sayıldı' görünür."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    pg.click("[data-x=ignore]")
    pg.wait_for_selector(".step-msg.ignored")
    assert pg.locator("#step-list .st-ok").count() == 0
    assert pg.locator("#step-list .st-ignored").count() == 1
    assert "yok sayıldı" in pg.inner_text(".step-msg.ignored")


# ---------------------------------------------------------------- M25 + M26 + M27
def _form_ac(pg, ad):
    pg.click("[data-act=add-menu]")
    pg.click(f"#add-menu button:has-text('{ad}')")
    pg.wait_for_selector("#modal:not([hidden])")


def test_eslestir_anahtari_varsayilani_ortak_adli_sutun(tarayici, adres):  # noqa: F811
    """M27: Eşleştir'de 'Bu tablodaki anahtar' iki tabloda ortak olan Personel ID'dir, ilk sütun Tarih değil."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    _kume(pg, "Vardiya verisi")
    _form_ac(pg, "Eşleştir")
    assert pg.input_value("#f_key") == "Personel ID"
    assert pg.input_value("#f_key2") == "Personel ID"


def test_ad_cakismasinda_uzerine_yaz_secenegi_var(tarayici, adres):  # noqa: F811
    """M25, M26: hata iletisinin önerdiği 'üzerine yaz' kutusu Hesaplanan sütun ve Eşleştir'de var ve işe yarar."""
    pg = _ac(tarayici, adres)
    _demo(pg)
    _kume(pg, "Vardiya verisi")
    ac = lambda ad: _form_ac(pg, ad)  # noqa: E731

    ac("Hesaplanan sütun")
    pg.fill("#f_name", "Adet/Saat")
    pg.fill("#f_formula", "1")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal-error:not([hidden])")
    assert "üzerine yaz" in pg.inner_text("#modal-error")
    pg.check("#f_replace")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal", state="hidden")

    ac("Eşleştir")
    pg.select_option("#f_key", "Personel ID")
    pg.check("[data-multi=bring][value='Ekip']")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal-error:not([hidden])")
    pg.check("#f_replace")
    pg.click("#modal-form button[type=submit]")
    pg.wait_for_selector("#modal", state="hidden")
