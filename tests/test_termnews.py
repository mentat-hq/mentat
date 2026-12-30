"""/news: What's new of the terminal chat's own (termnews.py)."""

import pytest

from mentat import banner, commands, release, termnews, updates


def _n(topic, kind="new", title="Tabs", text="", *points):
    return {"topic": topic, "kind": kind, "title": title, "text": text, "points": list(points)}


@pytest.fixture
def news(monkeypatch):
    def put(*notes, older=(), had=None, security=False):
        monkeypatch.setattr(updates, "news", lambda: {"date": "2026-12-30", "security": security, "about": "", "notes": list(notes), "older": list(older)})
        monkeypatch.setattr(release, "before", lambda version: (had, "") if had else None)
        monkeypatch.setenv("COLUMNS", "80")
        monkeypatch.setenv("LINES", "24")
    return put


def _old(version, *notes):
    return {"version": version, "date": "2026-12-28", "security": False, "about": "", "notes": list(notes)}


def test_it_shows_what_names_something_for_the_terminal_and_counts_the_rest(news):
    news(_n("page", title="A push button"), _n("fix", "fixed", "Doctor finds more", "", "Other.", "`mentat doctor --fix` repairs it."),
         _n("undo", "new", "Undo a run", "On the page it is a button.", "Here it is `/undo run`."), _n("list", "better", "The terminal chat lists its commands", "While you type."), security=True)
    out = termnews.said()
    assert out.split("\n")[1:] == ["This release has security fixes.", "", "  Undo a run", "    Here it is /undo run.", "", "  The terminal chat lists its commands", "    While you type.",
                                   "", "  Doctor finds more", "    mentat doctor --fix repairs it.", "", "1 more change · /quit, then: mentat update --notes"]


def test_skipped_versions_count_too_and_a_version_without_any_shows_the_last_ones(news):
    old = [_old("0.1.9", _n("a", title="New words", text="`mentat a`")), _old("0.1.8", _n("a", title="Old words", text="`mentat a`"), _n("b", title="Bee", text="`mentat b`"))]
    news(_n("page"), older=old, had="0.1.7")
    assert "since 0.1.7" in termnews.said() and "Bee" in termnews.said() and "The last ones were" not in termnews.said()
    news(_n("page"), older=old)
    out = termnews.said()
    assert out.index("The last ones were") < out.index("New words") < out.index("Bee") and "Old words" not in out


def test_a_command_stays_in_one_row_and_no_row_is_too_wide(news, monkeypatch):
    news(*(_n(f"n{i}", title=f"Note {i}", text="word " * 11 + "`mentat chart FILE --with more`. " + "word " * 20) for i in range(8)))
    out = termnews.said()
    assert max(map(len, out.split("\n"))) < 80 and "mentat chart FILE --with more." in out and "Note 3" in out and "Note 4" not in out and "\n4 more changes" in out
    assert banner._c(banner.SPICE, "mentat chart FILE --with more", True) in termnews.said(color=True)


def test_a_window_with_more_rows_shows_more_and_nothing_at_all_is_said_too(news, monkeypatch):
    news(*(_n(f"n{i}", title=f"Note {i}", text="`/undo run` does it, not `/mnt/c`.") for i in range(9)), _n(termnews.OWN, text="`/news`"))
    monkeypatch.setenv("LINES", "50")
    assert "Note 5" in termnews.said() and "Note 6" not in termnews.said() and "\n3 more changes" in termnews.said()
    news(_n(termnews.OWN, text="`/news`"), _n("path", text="It lies in `/mnt/c`."))
    assert "Nothing for the terminal in this version.\n\n1 more change " in termnews.said()


def test_a_mentat_that_is_no_release_says_so(monkeypatch):
    monkeypatch.setattr(updates, "news", lambda: None)
    assert "from a release" in termnews.said() and ("/news", "", "what's new in the terminal") in commands.COMMANDS
