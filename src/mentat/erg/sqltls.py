"""Which certificate a SQL Server shows, before anybody signs in.

The computer's own list of certificates decides, or the fingerprint of the one certificate that the person accepted for this server. The driver then
gets that one certificate and takes no other."""
from __future__ import annotations

import hashlib
import socket
import ssl
import struct

from .. import trust
from .address import PORT, Address
from .readonly import ReadError

_PRELOGIN = 18  # the kind of packet that carries the handshake
EXPIRED, OTHER_NAME = "has expired", "was made for another name"


class Unknown(ReadError):
    """A certificate that nobody vouches for. With its fingerprint the person can accept it for this server."""
    def __init__(self, server: str, certificate: bytes, changed: bool, wrong: str = ""):
        thumbprint = hashlib.sha1(certificate, usedforsecurity=False).hexdigest().upper()  # what Windows shows for a certificate
        own = b"SSL_Self_Signed_Fallback" in certificate  # the one that SQL Server makes itself when it was given none
        if changed:
            why = f"{server} shows another certificate than the one accepted before. " + ("That is normal after a restart of this server. If it wasn't restarted, ask its owner before you sign in."
                                                                                           if own else "Ask its owner before you sign in.")
        elif own:
            why = f"{server} makes itself a new certificate at each start, so it can't prove that it is {server}. Accept it only on your company's network."
        elif wrong:
            why = f"The certificate that {server} shows {wrong}. {'Check the address, or ask' if wrong == OTHER_NAME else 'Ask'} the server's owner and compare its thumbprint: {thumbprint}"
        else:
            why = f"This computer doesn't know the certificate of {server}. Compare its thumbprint with the server's owner: {thumbprint}"
        super().__init__(why)
        self.server, self.certificate, self.fingerprint = server, certificate, hashlib.sha256(certificate).hexdigest()


class NoAnswer(OSError):
    """Nobody is there, or nobody who speaks as a SQL Server does."""


def server(address: Address, accepted: str = "", timeout: float = 15) -> tuple[int, bytes]:
    """The port of the server and the certificate that it shows, which this computer trusts or the person accepted by its fingerprint. Otherwise Unknown. Nothing about the person is sent."""
    try:
        port = address.port or (_port(address, timeout) if address.instance else PORT)
        context = trust.context()
        if not accepted:
            try:
                return port, _shown(address.host, port, context, timeout)
            except ssl.SSLCertVerificationError as e:
                why = {10: EXPIRED, 62: OTHER_NAME, 64: OTHER_NAME}.get(e.verify_code, "")  # OpenSSL's numbers
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        shown = _shown(address.host, port, context, timeout)
    except ssl.SSLError:
        raise
    except (OSError, ValueError, IndexError, struct.error) as e:
        raise NoAnswer(str(e)) from None
    if not accepted or hashlib.sha256(shown).hexdigest() != accepted.lower():
        raise Unknown(address.server, shown, bool(accepted), "" if accepted else why)
    return port, shown


def _port(address: Address, timeout: float) -> int:
    """The port of a named instance, from the SQL Server Browser on that computer."""
    family, kind, _, _, where = socket.getaddrinfo(address.host, 1434, type=socket.SOCK_DGRAM)[0]
    with socket.socket(family, kind) as s:
        s.settimeout(timeout)
        s.connect(where)
        s.send(b"\x04" + address.instance.encode() + b"\0")
        said = s.recv(65536)[3:].decode("ascii", "replace").split(";")
    return int(said[[word.lower() for word in said].index("tcp") + 1])


def _shown(host: str, port: int, context: ssl.SSLContext, timeout: float) -> bytes:
    """The certificate from a handshake that SQL Server wants wrapped in its own packets. Then this connection ends, before any sign-in."""
    context.maximum_version = ssl.TLSVersion.TLSv1_2  # inside this protocol there is no later one
    with socket.create_connection((host, port), timeout) as s:
        def send(body: bytes) -> None:
            s.sendall(struct.pack(">BBHHBB", _PRELOGIN, 1, len(body) + 8, 0, 1, 0) + body)

        def get() -> bytes:
            body, last = b"", False
            while not last:
                head = _exactly(s, 8)
                body, last = body + _exactly(s, struct.unpack(">H", head[2:4])[0] - 8), bool(head[1] & 1)
            return body
        send(struct.pack(">BHHBHHB", 0, 11, 6, 1, 17, 1, 255) + bytes(6) + b"\1")  # two options, each with where it stands: our version, and that we want encryption
        options = said = get()
        while options[0] != 1:
            if options[0] == 255:
                raise ValueError("no word on encryption")
            options = options[5:]
        if said[struct.unpack(">H", options[1:3])[0]] not in (1, 3):
            raise ssl.SSLError(0, "it offers none")
        got, out = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = context.wrap_bio(got, out, server_hostname=host)
        while True:
            try:
                tls.do_handshake()
                return tls.getpeercert(binary_form=True)
            except ssl.SSLWantReadError:
                send(out.read())
                got.write(get())


def _exactly(s: socket.socket, size: int) -> bytes:
    body = b""
    while len(body) < size:
        if not (more := s.recv(size - len(body))):
            raise ValueError("it hung up")
        body += more
    return body
