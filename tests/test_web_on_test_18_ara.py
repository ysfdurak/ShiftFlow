"""Tarayıcı demosu: ön test (18 Aralık 2026) bulguları. Düzeltme olmadan düşer."""

from test_web_klavye import tarayici  # noqa: F401 - pytest fikstürü
from test_web_sayfa_cikis import adres, sync_api  # noqa: F401 - pytest fikstürü


def test_genis_ekranda_tasma_yokken_kaydirma_ipucu_cikmaz(tarayici, adres):  # noqa: F811
    """Tablo sayfanın sağ sütunundayken ipucu sütunların sayfa kenarına uzaklığını ölçüp hepsini gizli sayıyordu."""
    pg = tarayici.new_page(viewport={"width": 1350, "height": 900})
    pg.goto(adres + "?dev=1&lang=tr")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    pg.click("[data-act=demo]")
    pg.wait_for_selector(".step")
    pg.wait_for_selector("#grid thead th")
    tasma = pg.eval_on_selector(".table-wrap", "e => e.scrollWidth - e.clientWidth")
    assert tasma <= 1, tasma  # örnek pivot (5 sütun) geniş ekrana sığar
    assert not pg.is_visible("#scroll-hint"), pg.inner_text("#scroll-hint")


def test_telefonda_ipucu_gercekten_gizli_sutun_sayisini_soyler(tarayici, adres):  # noqa: F811
    pg = tarayici.new_page(viewport={"width": 390, "height": 844})
    pg.goto(adres + "?dev=1&lang=tr")
    pg.evaluate("() => window.__sfStart()")
    pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
    pg.click("[data-act=demo]")
    pg.wait_for_selector(".step")
    gizli = pg.evaluate("""() => { const w = document.querySelector('.table-wrap').getBoundingClientRect().right;
        return [...document.querySelectorAll('#grid thead th')].filter(t => { const r = t.getBoundingClientRect();
        return r.left + r.width / 2 > w; }).length; }""")
    assert gizli > 0
    assert pg.inner_text("#scroll-hint").startswith(f"→ {gizli} sütun daha")
