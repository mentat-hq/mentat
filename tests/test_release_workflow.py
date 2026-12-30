"""What may publish a release, and what may not (.github/workflows/release.yml)."""
import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / ".github"
TEXT = (FOLDER / "workflows/release.yml").read_text(encoding="utf-8")
JOBS = dict(re.findall(r"^  ([\w-]+):.*\n((?:(?:    .*)?\n)+)", TEXT.split("\njobs:\n", 1)[1] + "\n", re.M))


def test_every_action_is_fixed_to_a_commit():
    """A tag of someone else's action can move. The comment says which version it is."""
    loose = [f"{path.name}: {used}" for path in sorted(FOLDER.rglob("*.yml")) for used in re.findall(r"uses: (.+)", path.read_text(encoding="utf-8"))
             if not used.startswith("./") and not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}  # v[\d.]+", used)]
    assert not loose


def test_what_tests_or_builds_can_not_write():
    assert set(JOBS) == {"due", "tests", "film", "build", "notes", "windows-page", "windows-setup", "sandbox", "trial-release", "tell", "publish", "page"}
    assert [job for job, text in JOBS.items() if "contents: write" in text] == ["notes", "trial-release", "publish", "page"]
    assert re.search(r"^permissions:\n  contents: read\n\n", TEXT, re.M)
    assert "permissions:" not in JOBS["tests"] + JOBS["build"] + JOBS["film"]
    for job in ("notes", "publish"):
        assert "contents: write" in JOBS[job] and "ci_pytest" not in JOBS[job] and "setup-uv" not in JOBS[job]
    assert "actions/checkout" not in JOBS["publish"]


def test_only_a_pushed_tag_publishes_and_only_after_the_tests():
    assert "needs: [tests, build, notes]\n    if: github.event_name == 'push'" in JOBS["publish"]
    assert "needs: publish\n    if: github.event_name == 'push'" in JOBS["page"]
    assert TEXT.count("continue-on-error") == 2 and "\n    continue-on-error: true\n" in JOBS["film"] and "# v4\n        continue-on-error: true\n        timeout-minutes: 2\n        with:\n          pattern: films" in JOBS["build"]  # the films may fail, nothing else
    assert [job for job, text in JOBS.items() if "gh release create" in text] == ["trial-release", "publish"]
    trial = JOBS["trial-release"]  # once, never the latest, never a version's name, and always removed
    assert "if: github.event.schedule == '0 14 31 12 *'" in trial and "TAG: trial-" in trial and "--prerelease --latest=false" in trial
    assert "actions/checkout" not in trial and "if: always()" in trial and 'startswith("trial-")' in trial and "trial-release]" in JOBS["tell"]


def test_what_is_published_is_what_was_built_and_tagged():
    publish = JOBS["publish"]
    assert "\n    environment: release\n" in publish
    order = [publish.index(x) for x in ('"$SUMS" dist/SHA256SUMS "$NOTES" notes.md | sha256sum --strict -c\n', "\n          sha256sum --strict -c SHA256SUMS\n",
                                        'commits/tags/$TAG" --jq .sha)" = "$GITHUB_SHA" ]', "gh release create")]
    assert order == sorted(order)
    assert "SUMS: ${{ needs.build.outputs.sums }}" in publish and "NOTES: ${{ needs.notes.outputs.sum }}" in publish
    assert '[ "$GITHUB_REF_NAME" != "$v" ]' in JOBS["build"] and "merge-base --is-ancestor HEAD origin/main" in JOBS["build"]


def test_the_words_go_out_beside_the_wheel_and_are_checked():
    """A mentat that isn't updated yet shows them (updates.py `coming`), so no release may miss the file."""
    assert 'cp src/mentat/news.json dist/ || echo "{}" >dist/news.json' in JOBS["build"]
    assert re.search(r"sha256sum mentat-\*\.whl .* news\.json \| tee SHA256SUMS", JOBS["build"]) and "            dist/news.json\n" in JOBS["build"]
    assert re.search(r"files=\(.* news\.json SHA256SUMS\)\n.* = 6 \] && \[ \"\$\{#files\[@\]\}\" = 6 \]", JOBS["publish"])


def test_a_scheduled_run_makes_every_check_and_publishes_nothing():
    """The trial of releases that go out by themselves. A pushed tag, tested by hand, doesn't wait for these checks."""
    checks = ("windows-page", "windows-setup", "sandbox")
    for job in checks:
        assert "github.event_name != 'push'" in JOBS[job]
        assert job in JOBS["tell"] and job not in JOBS["publish"]
    for job in ("tests", "film", "build", "sandbox"):
        assert re.search(r"needs: (due|\[due, film\])\n    if: needs.due.outputs.go == 'true'", JOBS[job])


def test_the_films_never_stop_a_release():
    """The job's own time limit would end it as cancelled, which no `continue-on-error` covers: its steps end before."""
    film = JOBS["film"]
    whole = int(re.search(r"^    timeout-minutes: (\d+)", film, re.M)[1])
    limits = [int(n) for n in re.findall(r"^        timeout-minutes: (\d+)", film, re.M)]
    assert len(limits) == len(re.findall(r"^      - ", film, re.M)) and sum(limits) < whole
    assert "          pattern: films" in JOBS["build"] and "name: films" not in JOBS["build"]
    assert 'pack src/mentat/news.json "$RUNNER_TEMP/films" >>"$GITHUB_STEP_SUMMARY" || echo' in JOBS["build"]


def test_a_called_check_takes_the_built_wheel_and_asks_for_no_more_rights():
    """One that asks for more than its caller gives stops every release before it starts."""
    for name in ("wsl-page", "wsl-setup"):
        text = (FOLDER / f"workflows/{name}.yml").read_text(encoding="utf-8")
        assert f"uses: ./.github/workflows/{name}.yml\n    with:\n      wheel: true" in TEXT
        assert re.search(r"^  workflow_call:", text, re.M) and "name: release-files" in text
        assert re.findall(r"^ *permissions:\n(.*)\n", text, re.M) == ["  contents: read"]
        assert "|| github.run_id }}" in text  # a run by hand on main would else cancel the release's


def test_a_second_try_is_only_for_a_scheduled_run_and_only_once():
    text = (FOLDER / "workflows/release-again.yml").read_text(encoding="utf-8")
    assert f'workflows: ["{re.match(r"name: (.+)", TEXT)[1]}"]' in text
    assert "run.event == 'schedule'" in text and "run_attempt == 1" in text and "uses:" not in text
