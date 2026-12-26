"""A finished page reaches the browser through 127.0.0.1."""
import threading
import time
import urllib.error
import urllib.request

import pytest

from mentat.erg import look


def test_the_browser_gets_the_page_once(tmp_path, monkeypatch):
    page, got = tmp_path / "a.html", []
    done = threading.Event()
    page.write_text("<p>chart")

    def browse(url):  # comes back only when it has the page, as a browser named in BROWSER may
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url[:-3])
        got.append(urllib.request.urlopen(url).read())
        done.set()
    monkeypatch.setattr(look.system, "detect_os", lambda: "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(look.webbrowser, "open", browse)
    assert look.show(page) and done.wait(5) and got == [b"<p>chart"]
    monkeypatch.setattr(look.webbrowser, "open", lambda url: True)
    assert not look.show(page, wait=0.1)
    monkeypatch.setattr(look.webbrowser, "open", lambda url: False)
    began = time.monotonic()
    assert not look.show(page) and time.monotonic() - began < 5  # no browser there: no waiting for one
    for v in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER"):
        monkeypatch.delenv(v, raising=False)
    assert not look.show(page)
