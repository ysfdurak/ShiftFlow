"""Dosya seçiciyi açan eylem ve seçilen dosya: tarayıcı testlerinin ortak yolu."""


def dosya_sec(pg, eylem, *yollar):
    """`with pg.expect_file_chooser(): eylem()` yarışa açıktır: Playwright seçiciyi yakalama isteğini yanıtını beklemeden yollar, yüklü
    makinede tıklama ondan önce işlenir; düğme tıklanır ama olay hiç gelmez (en küçük sayfada 25 denemede 3, 27 Aralık 2026).
    Dinleyici önce kurulur, etkisi görülene kadar beklenir, sonra eylem yapılır."""
    gelen = []

    def dinle(secici):
        gelen.append(secici)
    pg.on("filechooser", dinle)
    # Yakalama açıldı mı: sayfaya eklenen deneme girdisi seçiciyi açana kadar yinelenir
    for _ in range(100):
        pg.evaluate("() => { const i = document.createElement('input'); i.type = 'file'; i.click(); }")
        pg.wait_for_timeout(20)
        if gelen:
            break
    assert gelen, "dosya seçici yakalanamıyor"
    pg.wait_for_timeout(50)
    gelen.clear()
    eylem()
    for _ in range(500):
        if gelen:
            break
        pg.wait_for_timeout(20)
    assert gelen, "eylem dosya seçiciyi açmadı"
    if yollar:
        gelen[0].set_files([str(y) for y in yollar])
    pg.remove_listener("filechooser", dinle)
    return gelen[0]
