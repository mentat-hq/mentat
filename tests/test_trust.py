"""mentat's own connections behind a company's proxy (src/mentat/trust.py): each against a small server whose certificate comes from a made-up company."""
import hashlib
import http.server
import re
import shutil
import ssl
import subprocess
import threading
import urllib.request
from pathlib import Path

import pytest
from test_erg_sqltls import Server

from mentat import devchannel, dockerhub, enginebuild, release, trust
from mentat.erg import sqltls
from mentat.erg.address import Address

TOKEN = dockerhub.token  # conftest.py puts another in its place for each test
SAID = b'{"token": "t"}'


class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(SAID)))
        self.end_headers()
        self.wfile.write(SAID)

    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """A company's root with no key usage in it, which Python 3.13 and newer refuse by default, and two certificates under it: one good, one expired."""
    if not shutil.which("openssl"):
        pytest.skip("needs openssl to make a certificate")
    at = tmp_path_factory.mktemp("company")

    def run(*words):
        subprocess.run(["openssl", *words], cwd=at, check=True, capture_output=True)
    (at / "bare").write_text("[req]\ndistinguished_name = name\nx509_extensions = root\n[name]\n[root]\nbasicConstraints = critical, CA:TRUE\n")  # not the computer's own, which may add key usage
    for root in ("root", "other"):
        run("req", "-config", "bare", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", f"{root}.key", "-out", f"{root}.pem", "-days", "2", "-subj", f"/CN=Company {root}")
    run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "key.pem", "-out", "csr.pem", "-subj", "/CN=localhost")
    (at / "ext").write_text("subjectAltName=DNS:localhost\n")
    run("x509", "-req", "-in", "csr.pem", "-CA", "root.pem", "-CAkey", "root.key", "-CAcreateserial", "-out", "good.pem", "-days", "2", "-extfile", "ext")
    # by `ca`: a newer openssl takes no days below 0 elsewhere
    (at / "index").touch()
    (at / "serial").write_text("07")
    (at / "ca").write_text("[ca]\ndefault_ca = old\n[old]\ndatabase = index\nserial = serial\nnew_certs_dir = .\ndefault_md = sha256\npolicy = any\n[any]\ncommonName = supplied\n")
    run("ca", "-batch", "-config", "ca", "-in", "csr.pem", "-cert", "root.pem", "-keyfile", "root.key", "-startdate", "20250101000000Z", "-enddate", "20250102000000Z",
        "-extfile", "ext", "-out", "expired.pem", "-notext")
    return at


@pytest.fixture
def company(made, monkeypatch):
    """Starts a server with one of them, on a computer that trusts the root."""
    monkeypatch.setenv("SSL_CERT_FILE", str(made / "root.pem"))
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1")
    started = []

    def shows(name="good"):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(made / f"{name}.pem", made / "key.pem")
        return context

    def serve(name="good"):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        server.handle_error = lambda *_: None  # a refused handshake is what a test wants
        server.socket = shows(name).wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        started.append(server)
        return f"https://localhost:{server.server_port}"
    serve.shows = shows
    yield serve
    for server in started:
        server.shutdown()
        server.server_close()


def _pull_request(at, monkeypatch):
    real = urllib.request.Request
    monkeypatch.setattr(devchannel.shutil, "which", lambda name: None)  # no gh
    monkeypatch.setattr(devchannel.urllib.request, "Request", lambda url, **more: real(url.replace("https://api.github.com", at), **more))
    devchannel._api("x")


def _sign_in(at, monkeypatch):
    monkeypatch.setattr(dockerhub, "AUTH", at + "/{repo}")
    for h in dockerhub._opener.handlers:  # it read the computer's roots when mentat started
        if isinstance(h, urllib.request.HTTPSHandler):
            monkeypatch.setattr(h, "_context", trust.web())
    assert TOKEN("a") == "t"


CALLS = {
    "release": lambda at, _, __: release._get(at + "/x", 100),
    "pull requests": lambda at, patch, _: _pull_request(at, patch),
    "Docker Hub's sign-in": lambda at, patch, _: _sign_in(at, patch),
    "engine": lambda at, _, tmp: enginebuild.fetch(at + "/x", hashlib.sha256(SAID).hexdigest(), len(SAID), tmp / "x"),
}


@pytest.mark.parametrize("call", CALLS)
def test_a_companys_root_is_enough(company, monkeypatch, tmp_path, call):
    CALLS[call](company(), monkeypatch, tmp_path)


def test_sql_server_under_a_companys_root(company):
    server = Server(company.shows())
    try:
        assert sqltls.server(Address("sqlserver", "localhost", "Fab", port=server.port))[0] == server.port
        with pytest.raises(sqltls.Unknown, match="another name"):
            sqltls.server(Address("sqlserver", "127.0.0.1", "Fab", port=server.port))
    finally:
        server.sock.close()


def test_everything_else_stays_refused(company, made, monkeypatch):
    def get(at):
        return urllib.request.urlopen(at, timeout=10, context=trust.web()).read()
    good = company()
    assert get(good) == SAID
    assert trust.context().verify_mode == ssl.CERT_REQUIRED and trust.context().check_hostname
    for at, words in ((company("expired"), "expired"), (good.replace("localhost", "127.0.0.1"), "IP address mismatch")):
        with pytest.raises(OSError, match=words):
            get(at)
    monkeypatch.setenv("SSL_CERT_FILE", str(made / "other.pem"))
    with pytest.raises(OSError, match="unable to get local issuer"):
        get(good)


def test_every_connection_to_the_internet_asks_trust():
    """Python's own default would refuse a company's root again. ollama.py and the openers without a proxy reach this computer only, snowdriver.py runs alone."""
    left = [f"{p.name}: {line.strip()}" for p in Path(trust.__file__).parent.rglob("*.py") if p.name not in ("trust.py", "ollama.py", "snowdriver.py")
            for line in p.read_text().splitlines()
            if re.search(r"\burlopen\(|build_opener\(|create_default_context\(|HTTPSConnection\(|SSLContext\(|urlretrieve\(", line) and not re.search(r"trust\.(web|context)\(\)|ProxyHandler\(\{\}\)", line)]
    assert not left
    assert any(h._context.verify_flags & ssl.VERIFY_X509_STRICT == 0 for h in dockerhub._opener.handlers if isinstance(h, urllib.request.HTTPSHandler))
