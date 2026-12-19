"""Geliştirme sunucusu (web/dev_server.py): tur 2 kötü niyet testi (19 Aralık 2026).

Yalnız 127.0.0.1'i dinler ve yayına konmaz; ama geliştirici açıkken başka bir web sayfası
ön uçuşsuz (text/plain) POST ile komut çalıştırabiliyor, /get kardeş klasörü okuyabiliyordu.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def _bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def sunucu(tmp_path_factory):
    kok = tmp_path_factory.mktemp("tur2")
    sfweb = kok / "sfweb"; sfweb.mkdir()
    kardes = kok / "sfwebx"; kardes.mkdir(); (kardes / "gizli.txt").write_text("gizli", encoding="utf-8")
    port = _bos_port()
    p = subprocess.Popen([sys.executable, os.path.join(WEB, "dev_server.py"), str(port)], env=dict(os.environ, SFWEB_DIR=str(sfweb)),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    son = time.time() + 15
    while time.time() < son:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    yield f"http://127.0.0.1:{port}", kardes / "gizli.txt"
    p.terminate()
    p.wait(10)


def _kod(istek):
    try:
        with urllib.request.urlopen(istek, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_get_kardes_klasoru_okumaz(sunucu):
    adres, gizli = sunucu
    assert _kod(f"{adres}/get?path={gizli}") == 403


def test_baska_kokenden_komut_reddedilir(sunucu):
    adres, _ = sunucu
    govde = json.dumps({"name": "state", "args": {}}).encode()
    yabanci = urllib.request.Request(f"{adres}/api", data=govde, headers={"Origin": "https://kotu.example", "Content-Type": "text/plain"})
    assert _kod(yabanci) == 403
    kendi = urllib.request.Request(f"{adres}/api", data=govde, headers={"Origin": adres, "Content-Type": "text/plain"})
    assert _kod(kendi) == 200
