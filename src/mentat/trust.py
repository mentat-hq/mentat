"""Which certificates mentat's own connections take: those that this computer trusts."""

from __future__ import annotations

import ssl


def context() -> ssl.SSLContext:
    """Who issued the certificate, the host name and the date are checked. erg/snowdriver.py runs alone and says the same there."""
    c = ssl.create_default_context()
    # Python 3.13 and newer also refuse a trusted root, or a certificate under it, that doesn't follow RFC 5280 to the letter, as many companies' own don't
    c.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return c


def web() -> ssl.SSLContext:
    """The same for https. It names the protocol, as Python does only for a context of its own."""
    c = context()
    c.set_alpn_protocols(["http/1.1"])
    return c
