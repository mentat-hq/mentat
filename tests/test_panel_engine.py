"""vscode-extension/engine.js: the panel's model list, loaded status, Unload and Remove, on both engines."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).parents[1] / "vscode-extension" / "engine.js"
MODELS = [{"name": "gemma4:12b", "bytes": 7.6e9, "loaded": True}, {"name": "nemotron-3-nano:4b", "bytes": 2.8e9, "loaded": False}]
MENTAT = f"""#!/bin/sh
echo "$@" >> "$HOME/calls"
case "$2" in
  models) echo '{json.dumps(MODELS)}' ;;
  status) printf 'engine: llamacpp\\nllama.cpp: running on http://127.0.0.1:11435\\n  gemma4:12b  (loaded)\\n  nemotron-3-nano:4b\\n' ;;
  unload) echo 'unloaded gemma4:12b' ;;
  remove) echo '  [fail] no model x'; exit 1 ;;
esac
"""
OLLAMA = """#!/bin/sh
echo "ollama $@" >> "$HOME/calls"
case "$1" in
  list) printf 'NAME          ID      SIZE      MODIFIED\\ngemma4:12b    abc     8.0 GB    2 days ago\\n' ;;
  ps) printf 'NAME          ID     SIZE      PROCESSOR    CONTEXT    UNTIL\\ngemma4:12b    abc    9.1 GB    100%% GPU     32768      4 minutes from now\\n' ;;
esac
"""


@pytest.fixture
def ask(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    for name, text in (("mentat", MENTAT), ("ollama", OLLAMA)):
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)

    def run(js: str, choice: str):
        (tmp_path / ".config" / "mentat").mkdir(parents=True, exist_ok=True)
        (tmp_path / ".config" / "mentat" / "engine").write_text(choice + "\n")
        env = {k: v for k, v in os.environ.items() if k != "MENTAT_ENGINE"}
        env |= {"HOME": str(tmp_path), "PATH": f"{tmp_path}{os.pathsep}{env['PATH']}"}
        out = subprocess.run(["node", "-e", f"const e = require({json.dumps(str(ENGINE))}); (async () => {js})()"
                              ".then((r) => console.log(JSON.stringify(r)), (x) => console.log(JSON.stringify(x.message)))"],
                             env=env, capture_output=True, text=True, timeout=60)
        return json.loads(out.stdout)
    run.calls = tmp_path / "calls"
    return run


def test_llamacpp_goes_through_mentat_only(ask):
    got = ask("({ l: e.label(), a: await e.list(), b: await e.loaded(), s: await e.status(), u: await e.unload('gemma4:12b') })", "ollama")  # an old choice
    assert got["l"] == "llama.cpp" and [m["name"] for m in got["a"]] == ["gemma4:12b", "nemotron-3-nano:4b"]
    assert got["b"] == [{"name": "gemma4:12b", "size": "7.6 GB", "processor": "", "until": ""}]
    assert got["s"] == {"known": True, "running": True, "loaded": ["gemma4:12b"]}
    assert ask("e.remove('x')", "llamacpp") == "no model x"  # the reason, without mentat's [fail] mark
    calls = ask.calls.read_text()
    assert got["u"] == "gemma4:12b" and "engine unload\n" in calls and "ollama" not in calls


def offer(home, answer, pressed):
    """Run the offer with a mentat that answers `answer`; return what was asked and opened, and mentat's calls."""
    (home / "bin" / "mentat").write_text(f"#!/bin/sh\necho \"$@\" >> \"$HOME/calls\"\n[ \"$3\" = --json ] && echo '{answer}'\nexit 0\n")
    (home / "bin" / "mentat").chmod(0o755)
    js = (f"const e = require({json.dumps(str(ENGINE))}); const log = [];"
          f"e.offerOllamaRemoval(async (t, ...b) => {{ log.push(t, b); return {pressed}; }}, (c, a) => log.push(a)).then(() => console.log(JSON.stringify(log)));")
    env = {**os.environ, "HOME": str(home), "PATH": f"{home / 'bin'}:{os.environ['PATH']}"}
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, env=env, check=True).stdout
    return json.loads(out), (home / "calls").read_text().splitlines()


def test_ollama_removal_is_asked_and_runs_in_a_terminal(tmp_path):
    (tmp_path / "bin").mkdir()
    log, calls = offer(tmp_path, '{"ask": true, "bytes": 31500000000}', '"Remove Ollama"')
    assert "31.5 GB" in log[0] and "Other apps" in log[0] and log[1:] == [["Remove Ollama", "Keep it"], ["uninstall", "--ollama"]]
    assert calls == ["uninstall --ollama --json"]  # nothing is removed outside the terminal


@pytest.mark.parametrize("pressed", ['"Keep it"', "undefined"])
def test_a_no_or_a_closed_question_is_remembered(tmp_path, pressed):
    (tmp_path / "bin").mkdir()
    log, calls = offer(tmp_path, '{"ask": true, "bytes": 1}', pressed)
    assert len(log) == 2 and calls[-1] == "uninstall --keep-ollama"


@pytest.mark.parametrize("answer", ['{"ask": false, "bytes": 0}', "usage: mentat"])
def test_nothing_is_asked_when_there_is_nothing_to_offer(tmp_path, answer):
    (tmp_path / "bin").mkdir()
    assert offer(tmp_path, answer, "1")[0] == []
