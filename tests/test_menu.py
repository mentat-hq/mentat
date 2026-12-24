"""The /mode menu's state and drawing (menu.py), without a terminal."""
import pytest
from prompt_toolkit.utils import get_cwidth

from mentat import menu

NAMES = ["Default", "Aggressive", "Builds", "Docs only", "Tests", "Lint fixes", "Release", "Database", "Translations",
         "Data cleanup", "日本語の設定", "A preset with a very long name that goes on", "x", "y", "z", "Deploy", "Notes"]


class Switch:
    """modes.Switch without an agent."""
    label = lambda self: "edit"  # noqa: E731
    root = "/"

    def __init__(self, mode="auto", names=NAMES, folders=()):
        self.mode, self.names, self.found, self.preset = mode, names, list(folders), {"name": "Aggressive"}

    def presets(self):
        return [{"name": n, "label": n, "short": f"what {n} does"} for n in self.names]

    def folders(self):
        return self.found

    def pick(self, *picked):
        raise AssertionError(f"picked {picked}")


def _menu(mode="auto", names=NAMES) -> menu.Menu:
    return menu.Menu(Switch(mode, names))


def _folders(*folders, mode="edit") -> menu.Menu:
    """Hands-off's folder list; a name that starts with * is ticked."""
    m = menu.Menu(Switch(mode, folders=sorted(({"path": f.lstrip("*"), "why": "why", "on": f[0] == "*"} for f in folders),
                                              key=lambda f: not f["on"])))
    _keys(m, "right", "right", "right", "enter")
    return m


def _keys(m: menu.Menu, *keys):
    return [m.key(k) for k in keys][-1]


def _text(parts) -> str:
    return "".join(t for _, t in parts)


def _on(m: menu.Menu) -> str:
    return m.items[m.cur].label


def test_modes_then_presets():
    m = _menu("edit")
    assert _on(m) == "Edit" and _keys(m, "enter") == ("edit", None)
    assert _keys(m, "right", "enter") is None and _on(m) == "Aggressive"  # the last used preset
    assert _keys(m, "left", "enter") == ("auto", "Default")
    assert _keys(m, "esc") is None and _on(m) == "Auto" and _keys(m, "esc") == "close"


def test_letters_jump_and_never_pick_a_stale_entry():
    m = _menu()
    _keys(m, "enter", *"DA")
    assert _on(m) == "Database" and _keys(m, "tab") is None and _on(m) == "Data cleanup"
    _keys(m, "tab")
    assert _on(m) == "Database"
    _keys(m, "z")
    assert "no match" in _text(m.status(100)) and _keys(m, "enter") is None and _keys(m, "tab") is None
    _keys(m, "esc")
    assert not m.find and _keys(m, *" docs o", "enter") == ("auto", "Docs only")  # a leading space is ignored
    top = _menu("edit")
    assert _keys(top, "a", "enter") == ("edit", None)  # no letters among the modes


@pytest.mark.parametrize("width", [20, 30, 40, 60, 80, 100, 200])
def test_every_row_fits_and_shows_the_current_entry(width):
    m = _menu()
    _keys(m, "enter")
    for step in [*["left"] * 2, *["right"] * len(NAMES), *"da", "tab", *"zzzz", "esc", *["left"] * len(NAMES)]:
        m.key(step)
        row = m.row(width)
        assert get_cwidth(_text(row)) < width and get_cwidth(_text(m.status(width))) <= width
        assert sum("reverse" in style for style, _ in row) == 1
    assert "‹" not in _text(m.row(width)) and _on(m) == "Default"
    assert ("›" in _text(m.row(width))[9:]) == (width < 200)


@pytest.mark.parametrize("width,says", [(80, "Asks outside your folders, or if unsure"),
                                        (120, "Works without asking inside the folders you pick. Paths outside them still ask.")])
def test_hands_off_says_whole_what_still_asks(width, says):
    m = _menu("edit")
    _keys(m, "right", "right")
    assert _on(m) == "Hands-off" and f" {says} " in _text(m.status(width))


def test_a_short_list_does_not_slide():
    m = _menu(names=NAMES[:2])
    _keys(m, "enter")
    assert _text(m.row(80)).rstrip() == "❯ Auto › Default   Aggressive" and " of " not in _text(m.status(80))


def test_no_key_leaks_out_of_the_open_menu():
    """Every key a terminal can send, with something in the history and the clipboard to fill the hidden text."""
    import asyncio

    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.input.ansi_escape_sequences import ANSI_SEQUENCES
    from prompt_toolkit.output import DummyOutput

    from mentat import tui

    # Alt+key counts as Esc and then the key, so it closes the menu first.
    keys = sorted(k for k, v in ANSI_SEQUENCES.items() if k not in "\r\n\x03\x04\x1b" and not isinstance(v, tuple))

    async def sweep() -> list[str]:
        leaks = []
        with create_pipe_input() as inp, create_app_session(input=inp, output=DummyOutput()):
            box = tui.InputBox(Switch("edit"), "m", commands=["/mode"])
            box.session.history.append_string("an earlier message")
            box.session.app.clipboard.set_text("killed text")
            task = asyncio.ensure_future(box.session.prompt_async("> "))
            await asyncio.sleep(0.1)
            box.menu = _menu("edit")
            for seq in keys + ["\x1b[200~\r\x1b[201~", "x"]:
                inp.send_text(seq)
                await asyncio.sleep(0.002)
                if task.done() or box.menu is None or box.session.default_buffer.text or box.menu.find:
                    leaks.append(repr(seq))
                    break
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return leaks
    assert asyncio.run(sweep()) == []


def test_folders_tick_with_space_and_start_with_enter():
    m = _folders("/srv/shop", "/srv/down loads", "/srv/temp")
    assert _keys(m, "enter") is None and "Tick a folder first" in _text(m.status(100))
    assert "nothing ticked yet" in _text(m.rule(100))
    assert _keys(m, " ", "right", " ", "right", "left", " ", "enter") == ("shai-hulud", None, ["/srv/shop"])
    assert _text(m.rule(100)).startswith("── works without asking in: /srv/shop ─")


def test_letters_in_the_folder_list_never_start_it():
    m = _folders("*/srv/shop", "/srv/down loads", "/srv/temp")
    _keys(m, *"down")
    assert _on(m) == "/srv/down loads" and _keys(m, "enter") is None and not m.find  # Enter only ends the search
    _keys(m, *"down", " ")
    assert m.on == {"/srv/shop", "/srv/down loads"} and not m.find
    _keys(m, *"xyz", " ")
    assert len(m.on) == 2 and _keys(m, "enter") is None  # no match: Space and Enter do nothing
    _keys(m, "esc", "+", " ")
    assert _on(m) == "+ folder" and len(m.on) == 2
    _keys(m, *"folder")
    assert "no match" in _text(m.status(100))  # letters never find "+ folder"


def test_add_a_folder(tmp_path):
    m = _folders("*/srv/shop", "/srv/temp")
    _keys(m, "+", "enter")
    assert m.level == "path" and _text(m.row(100)).endswith("add folder: ")
    assert not m.add("~") and "home folder" in _text(m.status(100)) and not m.add("") and not m.add("/nope/x")
    assert m.add(str(tmp_path)) and m.level == "hands-off" and m.items[m.cur].value == str(tmp_path)
    assert _keys(m, "enter") == ("shai-hulud", None, ["/srv/shop", str(tmp_path)])


@pytest.mark.parametrize("width", [20, 30, 40, 60, 80, 100, 200])
def test_folder_rows_fit_and_the_ticked_ones_stay_in_view(width):
    m = _folders(*(f"{'*' if i % 3 else ''}/srv/work/client-{i:02d}/photos" for i in range(15)))
    for step in [*["right"] * 16, *"client-1", "tab", *"zz", "esc", " ", *["left"] * 16]:
        m.key(step)
        assert get_cwidth(_text(m.row(width))) < width and get_cwidth(_text(m.status(width))) <= width
        rule = _text(m.rule(width))
        assert get_cwidth(rule) == width and (rule.count("client-") == len(m.on) or f"in {len(m.on)} folders" in rule or f"{len(m.on)} ticked" in rule)
