"""The panel's Solid views (ui/src, compiled into views.js): the UI guards read the TSX, and every page loads the result."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


@pytest.fixture
def repo(tmp_path):
    shutil.copytree(ROOT / "vscode-extension", tmp_path / "vscode-extension")
    shutil.copytree(ROOT / "ui/src", tmp_path / "ui/src")
    return tmp_path


def webcheck(repo):
    r = subprocess.run(["node", ROOT / "scripts/webcheck.mjs", repo / "vscode-extension/extension.js"], capture_output=True, text=True)
    return r.returncode, r.stdout


GOOD = '''import { For } from "solid-js";
export const Good = (p) => <section id="goodBox" class={p.title} once={() => 1}>
  <button id={p.open ? "idA" : `idB`} type="button" data-tip={p.open ? "Close steps" : "Open steps"} onClick={() => go({ title: 1 })}>x</button>
  <For each={[{ id: "idC" }]}>{(t) => <i id={t.id} data-tip="All done">{t.title}</i>}</For>
</section>;
'''


@pytest.mark.parametrize("folder", ["panel", "settings", "shared"])
def test_a_good_view_passes(repo, folder):
    (repo / f"ui/src/{folder}/good.tsx").write_text(GOOD)
    code, out = webcheck(repo)
    assert code == 0, out


@pytest.mark.parametrize("bad, why", [
    ('<b title="Old tooltip" />', "title= is the native tooltip"),
    ("<b class='x' title={p.t} />", "title= is the native tooltip"),
    ('<b>{((title = "x") => title)()}</b>', "call a prop or variable heading"),
    ('<input type="checkbox" />', "native form control"),
    ('<input type={p.many ? "checkbox" : "radio"} />', "native form control"),
    ("<select><option /></select>", "native form control"),
    ('<b data-tip="one two three four five six seven" />', "tooltip over 6 words"),
    ("<b data-tip={`Open ${n()} of the steps right now please`} />", "tooltip over 6 words"),
    ("<b data-tip={on() ? 'Stop it now.' : \"Go\"} />", "trailing period"),
    ('<b onclick={() => x()} />', "write onClick"),
])
def test_a_bad_view_fails(repo, bad, why):
    (repo / "ui/src/panel/bad.tsx").write_text(f"export const Bad = (p) =>\n  {bad};\n")
    code, out = webcheck(repo)
    assert code == 1 and any("ui/src/panel/bad.tsx:2 " in line and why in line for line in out.splitlines()), out


def test_ids_drawn_by_a_view_count_for_the_picture_gate(repo):
    def ids():
        js = 'const { idsIn } = await import(process.argv[1]); console.log(JSON.stringify([...idsIn(process.argv[2])]));'
        r = subprocess.run(["node", "--input-type=module", "-e", js, ROOT / "scripts/mockups/views.mjs", repo], capture_output=True, text=True, check=True)
        return set(json.loads(r.stdout))
    before = ids()
    assert {"input", "ovBtn"} <= before
    (repo / "ui/src/settings/good.tsx").write_text(GOOD)
    assert ids() == before  # the gate covers the chat panel only
    (repo / "ui/src/panel/good.tsx").write_text(GOOD)
    assert ids() - before == {"goodBox", "idA", "idB", "idC"}


def test_every_page_loads_its_views_last():
    ext = ROOT / "vscode-extension"
    for page, key in [("media/panel.html", "viewsJsUri"), ("media/worker.html", "workerViewsJsUri"), ("settings/settings.html", "viewsJs")]:
        assert re.findall(r'<script nonce="{{nonce}}" src="{{(\w+)}}">', (ext / page).read_text())[-1] == key, page
    host = (ext / "extension.js").read_text()
    assert ' viewsJsUri: media("views.js")' in host and 'workerViewsJsUri: media("worker/views.js")' in host
    assert 'replace(/\\{\\{viewsJs\\}\\}/g, uri("views.js"))' in (ext / "settings/panel.js").read_text()


def test_settings_views_have_no_inline_style():
    """Its page allows no inline style, and Solid writes a fixed style={{...}} into the markup: only real VS Code drops it."""
    code = (ROOT / "vscode-extension/settings/views.js").read_text()
    assert not re.search(r"template\(`[^`]*\sstyle=", code)


def test_the_theme_check_skips_only_the_compiled_views():
    """.mentat/theme.json says [!v]*.js to leave out views.js, whose comments hold "#4834"."""
    assert {p.name for p in (ROOT / "vscode-extension").glob("*/v*.js")} == {"views.js"}


needs_tools = pytest.mark.skipif(not (ROOT / "ui/node_modules").is_dir(), reason="needs npm ci --prefix ui")


@needs_tools
def test_the_types_hold_and_the_committed_views_match_their_source():
    r = subprocess.run(["npm", "run", "check", "--prefix", ROOT / "ui"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@needs_tools
@pytest.mark.parametrize("line, why", [
    ("export const x: any = 1;", "no any"),
    ("export const f = (a: string, b: any) => a + b;", "no any"),
    ("// @ts-ignore\nexport const x = 1;", "no @ts-ignore"),
    ("export const x = document.body as HTMLDivElement;", "only in host.ts"),
])
def test_a_source_cant_escape_the_types(tmp_path, line, why):
    shutil.copytree(ROOT / "ui", tmp_path / "ui", ignore=shutil.ignore_patterns("node_modules"))
    (tmp_path / "ui/node_modules").symlink_to(ROOT / "ui/node_modules")
    (tmp_path / "ui/src/shared/bad.ts").write_text(line + "\n")
    (tmp_path / "ui/src/host.ts").write_text("export const x = document.body as HTMLDivElement;\nexport const y = [1] as const;\n")
    r = subprocess.run(["node", tmp_path / "ui/build.mjs", "--check"], capture_output=True, text=True)
    assert r.returncode == 1 and "ui/src/shared/bad.ts:" in r.stderr and why in r.stderr and "src/host.ts:" not in r.stderr, r.stderr


@needs_tools
def test_the_development_build_warns_and_the_shipped_one_is_silent(tmp_path):
    subprocess.run(["node", ROOT / "ui/build.mjs", "--dev", tmp_path], check=True)
    assert "STRICT_READ_UNTRACKED" in (tmp_path / "views.js").read_text()
    assert "STRICT_READ_UNTRACKED" not in (ROOT / "vscode-extension/media/views.js").read_text()
