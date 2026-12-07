"""İngilizce arayüzde yeni bir Türkçe metin kalmasın (Windows denemesinde 7 Aralık 2026 kaçanlar için koruma).

tools/dil_tarama.py bütün pencereleri İngilizce açar; çıkan her metin tests/dil_izinli.txt'te olmalı.
Listeler (.list) ve formül penceresindeki sütun listesi kullanıcı verisi olduğu için sayılmaz."""
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.mark.skipif(sys.platform == "win32", reason="Ekransız Qt Windows'ta süreç kapanırken çöküyor; Linux işi yeterli")
def test_no_new_turkish_left_in_english_ui():
    pytest.importorskip("PySide6")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "dil_tarama.py")], capture_output=True, text=True,
                         encoding="utf-8", env=env, timeout=600, cwd=ROOT)
    assert out.returncode == 0, out.stderr[-2000:]
    allowed = {line for line in (ROOT / "tests" / "dil_izinli.txt").read_text(encoding="utf-8").splitlines()
               if line and not line.startswith("#")}
    found = {line.split(" :: ", 1)[1] for line in out.stdout.splitlines()
             if " :: " in line and ".list ::" not in line}
    new = sorted(found - allowed)
    assert not new, "İngilizce arayüzde Türkçe kaldı (dil_en.tsv'ye ekleyin ya da veri ise dil_izinli.txt'e):\n" + "\n".join(new)
