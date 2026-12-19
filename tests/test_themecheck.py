"""The theme rule: UI code takes its colours from the palette (src/mentat/themecheck.py, .mentat/theme.json)."""

from __future__ import annotations

import json
from pathlib import Path

from mentat import themecheck as tc

ROOT = Path(__file__).resolve().parent.parent
CFG = {"files": ["ui/*.css", "ui/*.js"], "palette": ["ui/palette.css"], "pinned": {"--m-spice": "--mode-accent"},
       "hint": "use a palette token"}
# Old colours still in the panel when the rule arrived (Dec 18). This number only goes down: lower it when you
# clean some up (`uv run python -m mentat.themecheck --shrink-baseline`), never raise it.
BASELINE_MAX = 49


def toks(text):
    return [t for _n, t, _h in tc.violations(CFG, text)]


def test_literal_colours_are_found():
    assert toks("a { color: #C96A2B; }") == ["#c96a2b"]
    assert toks("a { background: rgba(127, 127, 127, 0.14); border-color: hsl(20 50% 50%); }") == \
        ["rgba(127,127,127,0.14)", "hsl(2050%50%)"]
    assert toks('el.style.color = "#fff";') == ["#fff"]


def test_what_is_not_a_colour():
    assert toks('document.querySelector("#hostsQ"); x = "&#10003;"; y = "#cxBtn"') == []
    assert toks("a { color: var(--m-sand); background: color-mix(in srgb, var(--mode-accent) 16%, transparent); }") == []
    assert toks("a { color: #c96a2b; }  /* theme-ok: the brand mark is always this orange */") == []


def test_pinned_token_must_go_through_the_mode_accent():
    assert toks("a { color: var(--m-spice); }") == ["var(--m-spice)"]
    assert toks("a { color: var(--mode-accent, var(--m-spice)); }") == []          # the fallback is fine
    assert toks("body.m-auto { --mode-accent: var(--m-spice); }") == []            # so is defining the accent
    assert tc.violations(CFG, "a { color: var(--m-spice); }")[0][2] == "use var(--mode-accent)"


def test_only_new_colours_count_in_an_edit():
    before = "a { color: #111; }\nb { color: var(--m-sand); }\n"
    moved = "b { color: var(--m-sand); }\n\na { color: #111; }\n"
    assert tc.new_violations(CFG, before, moved) == []
    added = before + "c { color: #222; background: #111; }\n"
    assert [(n, t) for n, t, _h in tc.new_violations(CFG, before, added)] == [(3, "#222"), (3, "#111")]


def test_edit_note_names_the_line_and_the_fix(tmp_path):
    (tmp_path / ".mentat").mkdir()
    (tmp_path / ".mentat" / "theme.json").write_text(json.dumps(CFG))
    (tmp_path / "ui").mkdir()
    css = tmp_path / "ui" / "panel.css"
    note = tc.edit_note(tmp_path, css, "a { color: var(--m-sand); }", "a { color: var(--m-sand); }\nb { color: #c96a2b; }")
    assert note.startswith("\nTHEME: this edit to ui/panel.css added 1 hard-coded colour.")
    assert "line 2 uses #c96a2b: use a palette token" in note
    assert tc.edit_note(tmp_path, css, None, "a { color: var(--m-sand); }") == ""
    assert tc.edit_note(tmp_path, tmp_path / "ui" / "palette.css", None, "body { --m-sand: #d9b36c; }") == ""   # the palette
    assert tc.edit_note(tmp_path, tmp_path / "src" / "x.py", None, 'c = "#c96a2b"') == ""                       # not UI
    (tmp_path / ".mentat" / "theme.json").unlink()
    assert tc.edit_note(tmp_path, css, None, "b { color: #c96a2b; }") == ""                                     # no rule here


def test_the_agent_tells_the_model_when_an_edit_adds_a_colour(tmp_path):
    from mentat import agent as a
    (tmp_path / ".mentat").mkdir()
    (tmp_path / ".mentat" / "theme.json").write_text(json.dumps(CFG))
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "panel.css").write_text("a { color: var(--m-sand); }\n")
    from mentat import workspace as w
    src = Path(w.__file__).read_text()
    assert "themecheck.edit_note(self.root, p, old, new)" in src   # wired into every write


def test_mentats_own_panel_has_no_new_hard_coded_colour():
    problems = tc.check_project(ROOT)
    assert problems == [], "hard-coded colours outside palette.css (use a token):\n" + "\n".join(problems[:20])


def test_the_baseline_only_shrinks():
    cfg = tc.load_config(ROOT)
    base = tc.load_baseline(ROOT, cfg)
    total = sum(sum(t.values()) for t in base.values())
    assert total <= BASELINE_MAX, f"the theme baseline grew to {total}: fix the colour instead of listing it"
    stale = tc.baseline_growth(tc.counts(ROOT, cfg), base)   # listed, but no longer in the code
    assert len(stale) <= 40, "many baseline entries are gone from the code: run python -m mentat.themecheck --shrink-baseline"
