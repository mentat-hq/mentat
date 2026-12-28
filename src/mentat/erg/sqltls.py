"""The encrypted connection to a SQL Server, with Python's own TLS in the place of the one in pytds.

pytds needs pyOpenSSL for it and checks names by itself. Here the computer's own list of certificates decides, or the fingerprint of the one
certificate that the person accepted for this server."""
from __future__ import annotations

import hashlib
import ssl

from .readonly import ReadError

_PRELOGIN = 18  # the kind of packet that carries the handshake
EXPIRED, OTHER_NAME = "has run out", "was made for another name"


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


class Trust:
    """Stands where pytds has its TLS settings. "known": a certificate that this computer trusts. "server fingerprint": just that one."""
    def __init__(self, which: str):
        self.known = which == "known"
        self.server, _, self.fingerprint = which.rpartition(" ")
        self.context = ssl.create_default_context()
        self.context.maximum_version = ssl.TLSVersion.TLSv1_2  # inside this protocol there is no later one
        if not self.known:
            self.context.check_hostname, self.context.verify_mode = False, ssl.CERT_NONE

    def check(self, certificate: bytes) -> None:
        if not self.known and hashlib.sha256(certificate).hexdigest() != self.fingerprint.lower():
            raise Unknown(self.server, certificate, bool(self.fingerprint))


def encrypt(session) -> None:
    """The handshake, which SQL Server wants wrapped in its own packets, and then the socket behind it."""
    trust, writer, reader = session.conn._login.tls_ctx, session._writer, session._reader
    got, out = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = trust.context.wrap_bio(got, out, server_hostname=session.conn._login.server_name)
    while True:
        try:
            tls.do_handshake()
            break
        except ssl.SSLWantReadError:
            writer.begin_packet(_PRELOGIN)
            writer.write(out.read())
            writer.flush()
            reader.begin_response()
            while not reader.stream_finished():
                got.write(reader.recv(4096))
    trust.check(tls.getpeercert(binary_form=True))
    session.conn.sock = writer._transport = reader._transport = _Socket(session.conn.sock, tls, got, out)


class _Socket:
    def __init__(self, sock, tls: ssl.SSLObject, got: ssl.MemoryBIO, out: ssl.MemoryBIO):
        self.sock, self.tls, self.got, self.out = sock, tls, got, out
        self.gettimeout, self.settimeout, self.shutdown, self.close = sock.gettimeout, sock.settimeout, sock.shutdown, sock.close

    def sendall(self, data, flags: int = 0) -> None:
        self.tls.write(data)
        self.sock.sendall(self.out.read())

    def recv(self, size: int, flags: int = 0) -> bytes:
        while True:
            try:
                return self.tls.read(size)
            except ssl.SSLWantReadError:
                if not (more := self.sock.recv(65536)):
                    return b""
                self.got.write(more)

    def recv_into(self, buffer, size: int = 0, flags: int = 0) -> int:
        data = self.recv(size or len(buffer))
        buffer[:len(data)] = data
        return len(data)
