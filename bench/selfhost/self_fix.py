"""The two bugs that mentat's first self-fix trial left open (issue 297), from a commit that still has them.

Rule, tries and ending: bench/ladder/self-fix-check.py. Run by id only, never in a scored suite.
FRESH holds the three newer ones for bench/ladder/second-try.py, which also says how they were picked."""
import subprocess
from pathlib import Path

HIDDEN = Path(__file__).with_name("hidden")
BASE = "19842588d3f39b00dbd4ac35166018893a9897a9"  # main, Dec 24 2026, before either was fixed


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
]


def fresh(name: str, fix: str, file: str, test: str, scope: list[str], prompt: str, changed: tuple[str, ...] = ()) -> dict:
    """A bug from the parent of the pull request that fixed it. The hidden test is that pull request's own, read from git under a name of
    its own. changed: tests that the pull request rewrote, since their old text asks for the old behaviour."""
    hidden = f"tests/test_self_{name.replace('-', '_')}.py"

    def show() -> str:
        return subprocess.run(["git", "show", f"{fix}:{file}"], cwd=HIDDEN.parent, capture_output=True, text=True, check=True).stdout

    return {"id": f"self-{name}", "kind": "bug", "base": f"{fix}^", "scope": scope, "prompt": prompt, "reference_commit": fix,
            "hidden": {hidden: show}, "fail_to_pass": [f"{file}::{t}" for t in changed],
            "check": [f"uv run --group dev pytest -q -p no:cacheprovider {hidden}::{test}"]}


FRESH = [
    fresh("way-back", "d83e12088e981981fbf4cf04b1ac5270cb1d08df", "tests/test_release.py",
          "test_the_first_update_of_0_2_1184_knows_the_way_back", ["src/mentat/cli.py", "tests/test_release.py"],
          "Someone installs mentat 0.2.1184 fresh and later updates it for the first time. The new version then doesn't know which release "
          "it replaced: it doesn't say what is new, and `mentat update --back` finds nothing to go back to.\n\n"
          "Releases after 0.2.1184 tell the new version what they were (`release.FROM`). 0.2.1184 is the last one that doesn't, and a fresh "
          "install leaves no stamp (`daemons.read_installed_stamp()` gives nothing). `_replaced()` in src/mentat/cli.py then notes nothing. The "
          "one trace of such an update is the new version's wheel: it is downloaded into `release.folder()` and stays there.\n\n"
          "Done when, after the first update of a fresh 0.2.1184, `release.before()` gives 0.2.1184 for the new version. After a plain new "
          "install, where someone runs `mentat update --ext-only` by hand and nothing was updated, it must still give nothing. Add a test."),
    fresh("uv-path", "f76e31ef5fceca05a1b9c8c49c1cc2b7ab17e108", "tests/test_release.py",
          "test_an_update_in_a_terminal_without_uvs_folder_on_its_path",
          ["src/mentat/cli.py", "src/mentat/offline.py", "tests/test_engine.py", "tests/test_release.py", "tests/test_setup_app.py"],
          "`mentat update` stops with \"uv not found; install uv first\" in a terminal whose PATH lacks the folder that uv installs into, "
          "although uv is there: by default it lies in the same folder as the mentat command. The last step has the same problem: the update "
          "starts the new mentat by its bare name, which such a terminal doesn't find either.\n\n"
          "Done when `mentat update` works in such a terminal, for uv and for the start of the new mentat, also when UV_TOOL_BIN_DIR names "
          "the folder. Both are then started by their full path in that folder, and the PATH stays as it is. In the tests `shutil.which` is "
          "replaced by one that takes a name and finds nothing. When uv is in neither place, the message and the exit code stay as they are. Add a test.",
          changed=("test_update_installs_the_newest_release", "test_back_installs_the_release_that_was_here_before")),
    fresh("saved-file", "5544b6f6f46444b3294602bf5c1daa6483e8bfd9", "tests/test_lineends.py",
          "test_a_file_saved_before_the_worktree_is_made_is_read_again_in_it", ["src/mentat/workspace.py", "tests/test_lineends.py"],
          "When the person saves a file in their editor (`Workspace.person_saved`), mentat has to read it again before write_file may replace "
          "it: \"Read it with read_file first\". That gets lost when the worker's own copy of the project, its worktree, is made after the "
          "save. The person's text is in the copy, but write_file there replaces it without a word.\n\n"
          "Done when a file saved just before the worktree is made must be read again in the worktree too. That holds for a project that is a "
          "whole repository, for one that is a subfolder of a repository, and for a chat over several projects (src/mentat/links.py), where "
          "each project gets its worktree when mentat first writes there. A file that mentat wrote itself must not need a new read when "
          "another project gets its worktree. Add a test."),
]
