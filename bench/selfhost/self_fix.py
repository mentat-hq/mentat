"""The self-fix pilot's tasks (issue 297): three of mentat's own open bugs, each from the same commit of main.

Rule, tries and ending: bench/ladder/self-fix.py. Run by id only, never in a scored suite."""
from pathlib import Path

HIDDEN = Path(__file__).with_name("hidden")
BASE = "19842588d3f39b00dbd4ac35166018893a9897a9"  # main, Dec 24 2026, before any of these was fixed


def task(name: str, scope: list[str], prompt: str, reference: list[tuple[str, str, str]]) -> dict:
    test = f"test_self_{name}.py"
    return {"id": f"self-{name}", "kind": "bug", "base": BASE, "scope": scope, "prompt": prompt, "reference": reference,
            "hidden": {f"tests/{test}": (HIDDEN / test).read_text()},
            "check": [f"uv run --group dev pytest -q -p no:cacheprovider tests/{test}"]}


_NO_MARKER = '''class NoMarker:
    """Takes gemma's thinking marker out of a streamed reply, also when it is split over two chunks."""
    mark, held = "<|channel>thought", ""

    def chunk(self, msg: dict) -> dict:
        if not msg.get("content"):
            return msg
        text = (self.held + msg["content"]).replace(self.mark, "")
        keep = next((n for n in range(min(len(self.mark) - 1, len(text)), 0, -1) if self.mark.startswith(text[-n:])), 0)
        self.held = text[len(text) - keep:]
        return {**msg, "content": text[:len(text) - keep]}

    def rest(self, conn, ui) -> str:
        conn.close()
        if ui and self.held:
            ui.say(self.held)
        return self.held


'''

SELF_FIX = [
    task("marker", ["src/mentat/agent.py", "src/mentat/toolfmt.py", "tests/test_agent.py"],
         "gemma's own thinking marker can show up in a reply. One of four runs printed a stray `<|channel>thought` in the "
         "answer, just before it called read_file. The person should never see it.\n\n"
         "The saved reply only loses `<|channel>`, the word `thought` stays, and the panel gets the whole marker while the "
         "reply streams.\n\n"
         "Done when `<|channel>thought` never reaches the panel or the saved chat, also when it arrives split over two "
         "chunks, and every other text stays as it is, such as `a < b` or a reply that ends with `<`. Add a test. "
         "src/mentat/agent.py is at its size limit (tests/test_agent_size.py), so put new code in another module.",
         [("src/mentat/agent.py", '            msg = chunk.get("message") or {}\n', '            msg = clean.chunk(chunk.get("message") or {})\n'),
          ("src/mentat/agent.py", '        content, thinking, calls, thought, done_reason = "", "", [], False, ""\n        capped',
           '        content, thinking, calls, thought, done_reason, clean = "", "", [], False, "", NoMarker()\n        capped'),
          ("src/mentat/agent.py", '        conn.close()\n        if content or thinking:',
           '        content += clean.rest(conn, None if quiet else self.ui)\n        if content or thinking:'),
          ("src/mentat/agent.py", "after_stream,", "NoMarker, after_stream,"),
          ("src/mentat/toolfmt.py", "def think_cap() -> int:", _NO_MARKER + "def think_cap() -> int:")]),
    task("deselect", ["src/mentat/focused.py", "tests/test_focused.py"],
         "When a test already failed before the change, mentat leaves it out and runs the rest again (src/mentat/focused.py). "
         "It uses pytest's `--deselect`, which matches by the start of the name: leaving out `test_x.py::test_old` also leaves "
         "out `test_x.py::test_older`. If the change broke test_older, mentat says the suite passes.\n\n"
         "Done when only the tests that failed before are left out, a new failure in a test with a longer name sends the "
         "worker back as any other failure does, and an old failure alone is still left out. Add a test.",
         [("src/mentat/focused.py", '[x for t in sorted(skip) for x in ("--deselect", t)]', "[]"),
          ("src/mentat/focused.py", "            if rest.ok is True:", "            if rest.ok is True or (rest.failed and skip.issuperset(rest.failed)):")]),
    task("bullets", ["vscode-extension/media/markdown.js", "tests/test_agent.py"],
         "In the panel, the first item of a list right under a heading shows as `- a` instead of a bullet. The other items are "
         "fine. It happens with and without an empty line between them, and with numbered lists too:\n\n"
         "```\n## Plan\n- a\n- b\n```\n\n"
         "The text is turned into HTML in vscode-extension/media/markdown.js. Done when every item under a heading has its "
         "bullet or number, and no empty line appears between a heading and what follows it. Add a test.",
         [("vscode-extension/media/markdown.js", '        .replace(/<\\/h([1-6])>\\n+/g, "</h$1>")\n', ""),
          ("vscode-extension/media/markdown.js", '        .replace(/\\n*\\x00HR',
           '        .replace(/<\\/h([1-6])>\\n+/g, "</h$1>")\n        .replace(/\\n*\\x00HR')]),
]
