"""The dashboard build: the lock really encrypts, and the page data is embedded safely."""
import base64
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "dashboard"))
import build  # noqa: E402


def _open(page, passphrase):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    box = json.loads(re.search(r"const BOX = (\{.*?\}), KEY", page, re.S).group(1))
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=base64.b64decode(box["salt"]), iterations=box["rounds"]).derive(passphrase.encode())
    return AESGCM(key).decrypt(base64.b64decode(box["iv"]), base64.b64decode(box["ct"]), None).decode()


def test_encrypted_page_hides_the_data_and_opens_only_with_the_passphrase():
    from cryptography.exceptions import InvalidTag
    secret = "<html>Kohl's 500255AN4 $905,555</html>"
    page = build.encrypt(secret, "a long enough passphrase")
    assert "Kohl" not in page and "905,555" not in page and "500255AN4" not in page
    assert _open(page, "a long enough passphrase") == secret
    with pytest.raises(InvalidTag):
        _open(page, "a long enough passphrasE")
    assert build.encrypt(secret, "a long enough passphrase") != page   # fresh salt and nonce every build


def test_render_embeds_data_without_letting_it_close_the_script():
    page = build.render({"meta": {"x": "</script><b>"}})
    assert "</script><b>" not in page and '<\\/script><b>' in page
    assert "/*__DATA__*/null" not in page


def test_main_refuses_to_publish_without_a_real_passphrase(monkeypatch, tmp_path):
    monkeypatch.setattr(build, "collect", lambda: {"meta": {}, "alerts": [], "problems": []})
    monkeypatch.setenv("DASHBOARD_PASSPHRASE", "too short")
    monkeypatch.setattr(sys, "argv", ["build.py", "--out", str(tmp_path / "index.html")])
    with pytest.raises(SystemExit):
        build.main()
    assert not (tmp_path / "index.html").exists()
