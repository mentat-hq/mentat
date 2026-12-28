"""What may publish a release, and what may not (.github/workflows/release.yml)."""
import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / ".github"
TEXT = (FOLDER / "workflows/release.yml").read_text(encoding="utf-8")
JOBS = dict(re.findall(r"^  (\w+):.*\n((?:(?:    .*)?\n)+)", TEXT.split("\njobs:\n", 1)[1] + "\n", re.M))


def test_every_action_is_fixed_to_a_commit():
    """A tag of someone else's action can move. The comment says which version it is."""
    loose = [f"{path.name}: {used}" for path in sorted(FOLDER.rglob("*.yml")) for used in re.findall(r"uses: (.+)", path.read_text(encoding="utf-8"))
             if not used.startswith("./") and not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}  # v[\d.]+", used)]
    assert not loose


def test_what_tests_or_builds_can_not_write():
    assert set(JOBS) == {"tests", "build", "notes", "publish", "page"}
    assert re.search(r"^permissions:\n  contents: read\n\n", TEXT, re.M)
    assert "permissions:" not in JOBS["tests"] + JOBS["build"]
    for job in ("notes", "publish"):
        assert "contents: write" in JOBS[job] and "ci_pytest" not in JOBS[job] and "setup-uv" not in JOBS[job]
    assert "actions/checkout" not in JOBS["publish"]


def test_only_a_pushed_tag_publishes_and_only_after_the_tests():
    assert "needs: [tests, build, notes]\n    if: github.event_name == 'push'" in JOBS["publish"]
    assert "needs: publish\n    if: github.event_name == 'push'" in JOBS["page"]
    assert [job for job, text in JOBS.items() if "gh release create" in text] == ["publish"]
