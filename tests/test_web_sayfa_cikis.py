"""Tarayıcı demosu: akış varken sayfadan çıkış (çok gözlü tarama M29, M30).

Akış yalnız sekmenin belleğinde yaşar; yenileme ya da dil değiştirme (tam sayfa
gezinmesi) uyarısız silmemeli. Geliştirme sunucusu (Pyodide'siz) + Playwright Chromium.
"""
import os
import socket
import subprocess
import sys
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def _bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def adres(tmp_path_factory):
    port = _bos_port()
    env = dict(os.environ, SFWEB_DIR=str(tmp_path_factory.mktemp("sfweb")))
    p = subprocess.Popen([sys.executable, os.path.join(WEB, "dev_server.py"), str(port)], env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    son = time.time() + 15
    while time.time() < son:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    yield f"http://127.0.0.1:{port}/"
    p.terminate()
    p.wait(10)


@pytest.fixture()
def sayfa(adres):
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(args=["--no-sandbox"])
        except Exception as exc:  # noqa: BLE001 - tarayıcı kurulu değilse atla
            pytest.skip(f"Chromium açılamadı: {exc}")
        pg = b.new_page()
        pg.goto(adres + "?dev=1&lang=tr")
        pg.wait_for_function("() => window.__sfReady === true", timeout=15000)
        yield pg
        b.close()


def _cikis_engellenir(pg):
    return pg.evaluate("""() => { const e = new Event('beforeunload', {cancelable: true});
                                  window.dispatchEvent(e); return e.defaultPrevented; }""")


def test_akis_varken_yenileme_uyarir(sayfa):
    assert not _cikis_engellenir(sayfa)  # boş sayfada sormaz
    sayfa.click("[data-act=demo]")
    sayfa.wait_for_selector(".step")
    # Ekransız Chromium "sayfadan ayrıl" kutusunu göstermez; tarayıcının baktığı şey olay
    # işleyicisinin preventDefault çağırmasıdır.
    assert _cikis_engellenir(sayfa)
    # Dil değişimi onaylanınca ikinci kez sorulmaz
    sayfa.evaluate("() => { window.SF_LEAVE_OK = true; }")
    assert not _cikis_engellenir(sayfa)


def test_dil_degisimi_onay_ister_ve_vazgecilince_akis_kalir(sayfa):
    sayfa.click("[data-act=demo]")
    sayfa.wait_for_selector(".step")
    iletiler = []

    def vazgec(d):
        iletiler.append((d.type, d.message))
        d.dismiss()
    sayfa.on("dialog", vazgec)
    sayfa.click("a.lang-switch")
    sayfa.wait_for_timeout(300)
    assert iletiler and iletiler[0][0] == "confirm" and "silinir" in iletiler[0][1]
    assert "lang=en" not in sayfa.url
    assert sayfa.locator(".ds-list li").count() >= 2

    sayfa.remove_listener("dialog", vazgec)
    sonra = []
    sayfa.on("dialog", lambda d: (sonra.append(d.type), d.accept()))
    with sayfa.expect_navigation():
        sayfa.click("a.lang-switch")
    assert "lang=en" in sayfa.url
    assert sonra == ["confirm"]
