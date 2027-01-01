"""Which certificate a SQL Server shows (src/mentat/erg/sqltls.py), asked of a small server that speaks just that much."""
import hashlib
import shutil
import socket
import ssl
import struct
import subprocess
import threading

import pytest

from mentat.erg import sqltls
from mentat.erg.address import Address
from mentat.erg.sqltls import NoAnswer, Unknown


def _get(sock):
    """The body of one packet, or nothing once the other side is gone."""
    head = sock.recv(8, socket.MSG_WAITALL)
    return sock.recv(struct.unpack(">H", head[2:4])[0] - 8, socket.MSG_WAITALL) if len(head) == 8 else b""


def _send(sock, body):
    half = len(body) // 2  # in two packets, as a long list of certificates comes
    for last, part in enumerate((body[:half], body[half:])):
        sock.sendall(struct.pack(">BBHHBB", 4, last, len(part) + 8, 0, 1, 0) + part)


class Server:
    """Goes through the handshake and keeps what came after it."""
    def __init__(self, context=None, encrypts=1):
        self.context, self.encrypts, self.after, self.asked = context, encrypts, [], 0
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                sock, _ = self.sock.accept()
            except OSError:
                return
            with sock:
                sock.settimeout(10)
                self.asked += 1
                _get(sock)
                _send(sock, struct.pack(">BHHBHHB", 0, 11, 6, 1, 17, 1, 255) + bytes(6) + bytes([self.encrypts]))
                if not self.context:
                    self.after.append(_get(sock))
                    continue
                got, out = ssl.MemoryBIO(), ssl.MemoryBIO()
                tls = self.context.wrap_bio(got, out, server_side=True)
                try:
                    while True:
                        try:
                            tls.do_handshake()
                            _send(sock, out.read())
                            self.after.append(_get(sock))
                            break
                        except ssl.SSLWantReadError:
                            if out.pending:
                                _send(sock, out.read())
                            if not (more := _get(sock)):
                                break
                            got.write(more)
                except OSError:
                    pass


@pytest.fixture
def own(tmp_path):
    """A server with a certificate that only it vouches for, and the fingerprint."""
    if not shutil.which("openssl"):
        pytest.skip("needs openssl to make a certificate")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=sql01", "-addext", "subjectAltName=DNS:localhost", "-days", "2", "-keyout", tmp_path / "key", "-out", tmp_path / "cert"], check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "cert", tmp_path / "key")
    server = Server(context)
    yield server, ssl.PEM_cert_to_DER_cert((tmp_path / "cert").read_text())
    server.sock.close()


def test_only_a_certificate_that_was_accepted_or_is_trusted_counts(own, tmp_path, monkeypatch):
    server, der = own
    at, mark = Address("sqlserver", "localhost", "Fab", port=server.port), hashlib.sha256(der).hexdigest()
    for accepted, words in (("", "doesn't know"), ("0" * 64, "another certificate")):
        with pytest.raises(Unknown, match=words) as e:
            sqltls.server(at, accepted)
        assert e.value.fingerprint == mark and e.value.__context__ is None or not accepted
    assert sqltls.server(at, mark.upper()) == (server.port, der)
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "cert"))  # now this computer trusts it
    assert sqltls.server(at) == (server.port, der)
    with pytest.raises(Unknown, match="another name"):
        sqltls.server(Address("sqlserver", "127.0.0.1", "Fab", port=server.port))
    assert not any(server.after)


def test_a_server_without_encryption_is_refused():
    server = Server(encrypts=2)
    with pytest.raises(ssl.SSLError, match="offers none"):
        sqltls.server(Address("sqlserver", "127.0.0.1", "Fab", port=server.port), "0" * 64)
    with socket.create_server(("127.0.0.1", 0)) as gone:
        port = gone.getsockname()[1]
    with pytest.raises(NoAnswer):
        sqltls.server(Address("sqlserver", "127.0.0.1", "Fab", port=port))


def test_the_port_of_a_named_instance(monkeypatch):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as browser:
        browser.bind(("127.0.0.1", 0))
        real = socket.getaddrinfo
        monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **more: real("127.0.0.1", browser.getsockname()[1], **more))
        got = []

        def answer(said):
            data, who = browser.recvfrom(100)
            got.append(data)
            browser.sendto(b"\x05" + struct.pack("<H", len(said)) + said, who)
        for said, port in ((b"ServerName;SQL01;InstanceName;FAB;IsClustered;No;Version;16.0.1000.6;tcp;50123;np;x;;", 50123), (b"ServerName;SQL01;;", None)):
            threading.Thread(target=answer, args=(said,), daemon=True).start()
            if port:
                assert sqltls._port(Address("sqlserver", "sql01", "Fab", instance="FAB"), 5) == port
            else:
                with pytest.raises(NoAnswer):
                    sqltls.server(Address("sqlserver", "sql01", "Fab", instance="FAB"), timeout=5)
        assert got[0] == b"\x04FAB\0"


def test_what_a_certificate_says_to_the_person():
    assert "at each start" in str(Unknown("sql01", b"..SSL_Self_Signed_Fallback..", False)) and "after a restart" in str(Unknown("sql01", b"SSL_Self_Signed_Fallback", True)) and "another certificate" in str(Unknown("sql01", b"x", True))
    assert hashlib.sha1(b"x").hexdigest().upper() in str(Unknown("sql01", b"x", False))


@pytest.mark.parametrize("code, words", [(62, "another name"), (64, "another name"), (10, "has expired"), (18, "doesn't know")])
def test_what_is_wrong_with_a_certificate_is_said(monkeypatch, code, words):
    def shown(host, port, context, timeout):
        if context.verify_mode == ssl.CERT_REQUIRED:
            e = ssl.SSLCertVerificationError("no")
            e.verify_code = code
            raise e
        return b"certificate"
    monkeypatch.setattr(sqltls, "_shown", shown)
    with pytest.raises(Unknown, match=words) as e:
        sqltls.server(Address("sqlserver", "sql01", "Factory"))
    assert e.value.fingerprint == hashlib.sha256(b"certificate").hexdigest()
