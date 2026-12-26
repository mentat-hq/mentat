"""The encrypted connection to a SQL Server (src/mentat/erg/sqltls.py)."""
import hashlib
import shutil
import socket
import ssl
import subprocess
import threading
from types import SimpleNamespace

import pytest

from mentat.erg import sqltls
from mentat.erg.sqltls import Unknown


class Wire:
    """pytds' packets, without the packets."""
    def __init__(self, sock):
        self.sock, self._transport, self.buf = sock, sock, b""

    def begin_packet(self, kind):
        self.buf = b""

    def write(self, data):
        self.buf += data

    def flush(self):
        self.sock.sendall(self.buf)

    def begin_response(self):
        self.buf = self.sock.recv(65536)

    def stream_finished(self):
        return not self.buf

    def recv(self, n):
        out, self.buf = self.buf[:n], self.buf[n:]
        return out


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl to make a certificate")
def test_an_unknown_certificate_stops_before_anything_is_sent(tmp_path):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=sql01", "-days", "2", "-keyout", tmp_path / "key", "-out", tmp_path / "cert"], check=True, capture_output=True)
    mark = hashlib.sha256(ssl.PEM_cert_to_DER_cert((tmp_path / "cert").read_text())).hexdigest()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "cert", tmp_path / "key")

    def answer(sock, got):
        try:
            with context.wrap_socket(sock, server_side=True) as s:
                got.append(s.recv(100))
                s.sendall(b"x" * 100_000)
        except OSError:
            got.append(b"")

    def go(which):
        ours, theirs = socket.socketpair()
        got = []
        thread = threading.Thread(target=answer, args=(theirs, got))
        thread.start()
        session = SimpleNamespace(conn=SimpleNamespace(_login=SimpleNamespace(tls_ctx=sqltls.Trust(which), server_name="sql01"), sock=ours), _writer=Wire(ours), _reader=Wire(ours))
        try:
            sqltls.encrypt(session)
            session._writer._transport.sendall(b"password")
            buffer, n = bytearray(100_000), 0
            while n < len(buffer) and (more := session._reader._transport.recv_into(memoryview(buffer)[n:])):
                n += more
            assert bytes(buffer) == b"x" * 100_000
        finally:
            ours.close()
            thread.join(10)
            theirs.close()
            assert b"".join(got) == (b"password" if which == f"sql01 {mark}" else b"")

    go(f"sql01 {mark}")
    for which, words in (("sql01 ", "doesn't know"), ("sql01 " + "0" * 64, "another certificate")):
        with pytest.raises(Unknown, match=words) as e:
            go(which)
        assert e.value.fingerprint == mark
    with pytest.raises(ssl.SSLCertVerificationError):
        go("known")


def test_what_a_certificate_says_to_the_person():
    assert "at each start" in str(Unknown("sql01", b"..SSL_Self_Signed_Fallback..", False)) and "after a restart" in str(Unknown("sql01", b"SSL_Self_Signed_Fallback", True)) and "another certificate" in str(Unknown("sql01", b"x", True))
    assert hashlib.sha1(b"x").hexdigest().upper() in str(Unknown("sql01", b"x", False))
    sqltls.Trust("sql01 " + hashlib.sha256(b"x").hexdigest().upper()).check(b"x")
