"""Cookies must never leave the Blackboard host."""
import json
import tempfile
from pathlib import Path

import httpx
import pytest

from blackboard_mcp.bb import Blackboard, body_links  # noqa: E402
from blackboard_mcp.config import Settings  # noqa: E402


def settings():
    home = Path(tempfile.mkdtemp()) / "home"
    home.mkdir(mode=0o700)
    return Settings(base_url="https://kozminski.blackboard.com", download_dir=home / "dl", home=home)


def make():
    s = settings()
    s.cookies_path.write_text(json.dumps({"cookies": [{"name": "BbRouter", "value": "SECRET"}]}))
    seen = []

    def handler(req):
        seen.append((req.url.host, req.headers.get("cookie")))
        return httpx.Response(200, json={})

    return Blackboard(s, transport=httpx.MockTransport(handler), refresher=None), seen


def test_cookie_sent_to_blackboard_only():
    bb, seen = make()
    bb.get("/learn/api/public/v1/users/me")
    assert seen == [("kozminski.blackboard.com", "BbRouter=SECRET")]


def test_other_hosts_are_refused_and_get_nothing():
    bb, seen = make()
    with pytest.raises(ValueError):
        bb.get("https://evil.example.net/bbcswebdav/x.pdf")
    assert seen == []


def test_lookalike_links_are_not_blackboard_files():
    html = ('<a href="https://evil.example.net/bbcswebdav/x.pdf">a</a>'
            '<a href="https://kozminski.blackboard.com/bbcswebdav/y.pdf">b</a>'
            '<a href="https://kozminski.blackboard.com.evil.net/bbcswebdav/z.pdf">c</a>')
    flags = {l["url"].split("/")[2]: l["blackboard_file"] for l in body_links(html, "https://kozminski.blackboard.com")}
    assert flags == {"evil.example.net": False, "kozminski.blackboard.com": True,
                     "kozminski.blackboard.com.evil.net": False}


def test_private_permissions():
    s = settings()
    from blackboard_mcp.auth import save_cookies
    save_cookies(s, [{"name": "BbRouter", "value": "x"}])
    assert oct(s.cookies_path.stat().st_mode & 0o777) == "0o600"
    assert oct(s.home.stat().st_mode & 0o777) == "0o700"
