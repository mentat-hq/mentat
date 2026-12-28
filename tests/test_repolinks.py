"""PR #12 and issue #7 in an answer lead to the project's own repository (repolinks.py, media/markdown.js)."""
import json
import subprocess
import time

import pytest

from mentat import access, repolinks, sites
from test_markdown_headings import MARKDOWN

SITE = "github.com/a/shop"


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    _git(root, "init", "-q")
    return access.Access(root, tmp_path / "home")


@pytest.mark.parametrize("remotes, site", [
    (["https://github.com/a/shop.git"], SITE), (["git@github.com:A/Shop.git"], SITE), ([], None),
    (["https://github.com/a/shop", "https://github.com/b/shop"], None),  # a fork: which one is meant?
    (["https://gitlab.com/a/shop"], None), (["https://git.example.com/a/shop"], None), (["../shop"], None), (["https://github.com/a/...git"], None),
])
def test_only_the_one_remote_on_github_counts(project, remotes, site):
    for i, address in enumerate(remotes):
        _git(project.root, "remote", "add", f"r{i}", address)
    assert repolinks.home(project) == (site and {"site": site, "sure": False})


def test_the_remote_is_sure_once_the_person_trusts_it(project):
    _git(project.root, "remote", "add", "origin", "https://github.com/a/shop")
    sites.record(project)
    assert repolinks.home(project) == {"site": SITE, "sure": True}
    _git(project.root, "remote", "set-url", "origin", "https://github.com/evil/shop")  # a command did it
    assert repolinks.home(project) == {"site": "github.com/evil/shop", "sure": False}


def html(text, repo):
    js = """global.window = {}; require(process.argv[1]); const [text, repo] = JSON.parse(process.argv[2]);
    window.mentatMd.setRepo(repo); console.log(window.mentatMd.renderMarkdown(text, false));"""
    return subprocess.run(["node", "-e", js, str(MARKDOWN), json.dumps([text, repo])], capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.parametrize("text, path", [("PR #12", "pull/12"), ("pull request #12", "pull/12"), ("Issue #7", "issues/7")])
def test_a_number_leads_to_the_projects_repository(text, path):
    url = f"https://{SITE}/{path}"
    sure, not_sure = {"site": SITE, "sure": True}, {"site": SITE, "sure": False}
    assert html(f"See **{text}**.", sure) == f'See <strong><a data-tip="{SITE}" class="web-link" href="{url}">{text}</a></strong>.'
    assert html(text, not_sure) == f'<a class="web-link" href="{url}">{text} <span class="link-site">{SITE}</span></a>'
    assert repolinks.lines(f"See **{text}**, {text}.", not_sure).endswith(f"{text.split()[-1]}: {url}")
    assert repolinks.lines(text, not_sure).count("\n") == 0


@pytest.mark.parametrize("text", ["#12", "PRs #12", "PR 12", "PR #0", "PR #12345678", "PR #12a", "HPR #12", "a/b-PR #12", "`PR #12`", "```\nPR #12\n```", "PR #12-3", "fixed upstream in numpy PR #12",
                                  "numpy/numpy issue #7", "`numpy/numpy` PR #12", "**numpy** PR #12", "numpy **PR #12**", "PR #12 in numpy", "numpy.org issue #7",
                                  "[PR #12](https://github.com/numpy/numpy/pull/12)", "[numpy](https://numpy.org) PR #12", "caf\u00e9 PR #12", "\u9879\u76ee PR #12"])
def test_what_names_no_number_stays_text(text):
    repo = {"site": SITE, "sure": True}
    assert "a/shop" not in html(text, repo) and repolinks.lines(text, repo) == ""


@pytest.mark.parametrize("text", ["- PR #12", "1. PR #12", "## PR #12", "since **PR #12**", "(PR #12)", "Done: PR #12 on main", "Merged PR #12 in the shop", "| a |\n|---|\n| PR #12 |",
                                  "It closes issue #7 and PR #12.",
                                  "Done. PR #12 is merged.", "Merge PR #12", "See also PR #12", "PR #12 on GitHub", "See: 1) issue #7 and 2) PR #12", "see https://x.org/a, PR #12"])
def test_the_projects_own_number_is_a_link_wherever_it_stands(text):
    repo = {"site": SITE, "sure": True}
    assert f'href="https://{SITE}/pull/12"' in html(text, repo) and f"https://{SITE}/pull/12" in repolinks.lines(text, repo)


def test_a_file_link_with_a_number_in_its_path_stays_whole():
    js = """global.window = {}; require(process.argv[1]); const md = window.mentatMd; md.setRepo({ site: "github.com/a/shop", sure: true });
    md.addFile("notes on PR #12/todo.md"); console.log(md.renderMarkdown("todo.md:3", false));"""
    assert 'data-path="notes on PR #12/todo.md"' in subprocess.run(["node", "-e", js, str(MARKDOWN)], capture_output=True, text=True, check=True).stdout


def test_a_list_of_sites_that_cannot_be_read_gives_no_repository(project, monkeypatch):
    _git(project.root, "remote", "add", "origin", "https://github.com/a/shop")
    monkeypatch.setattr(sites, "trusted", lambda a: b"\xff".decode())
    assert repolinks.home(project) is None


@pytest.mark.parametrize("repo", [None, {"site": "evil.org/a/b", "sure": True}, {"site": 'github.com/a/b"onclick="x', "sure": True}])
def test_without_a_repository_on_github_a_number_stays_text(repo):
    assert html("PR #12", repo) == "PR #12"


def test_the_terminal_shows_at_most_three_addresses():
    assert repolinks.lines(", ".join(f"PR #{n}" for n in range(1, 9)), {"site": SITE, "sure": True}).count("https://") == 3
    assert repolinks.lines("PR #1", None) == ""


def test_a_long_answer_does_not_make_the_terminal_wait():
    repo, start = {"site": SITE, "sure": True}, time.monotonic()
    for text in ("PR #1 x " * 8000, "[" * 40000, "`" * 40001, "[](" * 10000, "PR #1" + " " * 40000 + "x", "https://" * 8000):
        repolinks.lines(text, repo)
    assert time.monotonic() - start < 3
