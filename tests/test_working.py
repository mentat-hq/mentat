"""The chat's thinking line stays away while a prompt is open or a line is half written (#536)."""

import io
import re
import time
from types import SimpleNamespace

import pytest

from mentat.answer import ran
from mentat.working import WorkingUI, during


class Tty(io.StringIO):
    def isatty(self):
        return True


def _wait_for_frame(out: Tty, after: int) -> None:
    end = time.time() + 10
    while "thinking · " not in out.getvalue()[after:]:
        assert time.time() < end, repr(out.getvalue())
        time.sleep(0.01)


def test_line_pauses_for_a_prompt_and_a_half_written_line(monkeypatch):
    monkeypatch.setenv("TERM", "xterm")
    out = Tty()
    ui = WorkingUI(color=False)
    ui.TICK = 0.01
    monkeypatch.setattr(ui, "_side", lambda: out)

    def quiet() -> None:
        size = len(out.getvalue())
        time.sleep(0.1)   # ten ticks: anything that draws would have
        assert len(out.getvalue()) == size, repr(out.getvalue()[size:])

    def answer() -> str:
        assert out.getvalue().endswith("\r\033[KAllow? "), repr(out.getvalue())
        quiet()
        return "y"

    monkeypatch.setattr("builtins.input", answer)
    with ui.working():
        _wait_for_frame(out, 0)
        assert ui._input("Allow? ") == "y"
        _wait_for_frame(out, len(out.getvalue()))   # it comes back
        ui.think("half a ")
        assert out.getvalue().endswith("\r\033[Khalf a ")
        quiet()
        ui.think("line\n")
        _wait_for_frame(out, len(out.getvalue()))
    assert out.getvalue().endswith("\r\033[K")
    quiet()


def _ui(monkeypatch) -> tuple[WorkingUI, Tty]:
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("COLUMNS", "80")
    out = Tty()
    ui = WorkingUI(color=False)
    ui.TICK = 0.01
    monkeypatch.setattr(ui, "_side", lambda: out)
    return ui, out


def test_line_shows_below_a_half_written_line_after_a_silence(monkeypatch):
    """A preamble with no newline, then a long silent tool call: the line may not stay away until it ends."""
    ui, out = _ui(monkeypatch)
    ui.HALF_S = 0.05
    with ui.working():
        ui.think("I will edit the file")
        _wait_for_frame(out, len(out.getvalue()))
        ui.think(" now")
        assert out.getvalue().endswith("\0338\0337\r\n\033[K\0338 now"), repr(out.getvalue()[-80:])


def test_answer_to_a_pipe_stays_clean_and_errors_remove_the_line(monkeypatch):
    ui, out = _ui(monkeypatch)
    piped = io.StringIO()
    monkeypatch.setattr("sys.stdout", piped)
    try:
        with ui.working():
            _wait_for_frame(out, 0)
            ui.say("answer")
            _wait_for_frame(out, len(out.getvalue()))
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert piped.getvalue() == "answer" and out.getvalue().endswith("\r\033[K")
    size = len(out.getvalue())
    time.sleep(0.1)
    assert len(out.getvalue()) == size


def test_no_line_in_a_very_narrow_terminal(monkeypatch):
    ui, out = _ui(monkeypatch)
    monkeypatch.setenv("COLUMNS", "15")
    with ui.working():
        time.sleep(0.05)
    assert "thinking" not in out.getvalue()


def _shown(out: Tty) -> str:
    """What is left on the screen, without styles: `\\r\\033[K` takes the last line away."""
    screen = ""
    for part in re.split(r"(\r\033\[K)", re.sub(r"\033\[[\d;]*m", "", out.getvalue())):
        screen = screen[:screen.rfind("\n") + 1] if part == "\r\033[K" else screen + part
    return screen


def _run(monkeypatch, color=True, columns="80"):
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("COLUMNS", columns)
    out = Tty()
    monkeypatch.setattr("sys.stdout", out)
    ui = WorkingUI(color=color)
    ui.TICK = 60   # one frame at the start, so the text can be compared
    return ui, out


def _step(ui, thinking: str, text: str) -> None:
    """One streamed reply, as Agent._stream sends it."""
    for ch in thinking:
        ui.think(ch)
    if thinking and text:
        ui.think("\n")
    for ch in text:
        ui.say(ch)
    (ui.say if text else ui.think)("\n")


def test_a_long_thought_leaves_one_line_and_can_be_opened(monkeypatch):
    ui, out = _run(monkeypatch)
    with ui.working():
        _step(ui, "Let me see.\n" * 200, "")          # a thought that only ends in a tool call
        ui.info("→ read_file(cart.py)")
        ui._since -= 30                                # the tool took 30 s: that was no thinking
        _step(ui, "Now I know.", "\n\nIt is **total()**.")
        ui.info("→ run_command(pytest -q)")
        _step(ui, "", "Done.")
    assert _shown(out) == ("→ read_file(cart.py)\nthought for 1s · /thoughts shows it\n\nIt is total().\n"
                           "→ run_command(pytest -q)\nDone.\n")
    size = len(out.getvalue())
    ui.show_thoughts()
    assert out.getvalue()[size:].count("Let me see.") == 200 and "Now I know." in out.getvalue()[size:]
    with ui.working():
        _step(ui, "", "Hello.")
    ui.show_thoughts()
    assert _shown(out).endswith("Hello.\nno thinking in the last run\n")


def test_the_row_counts_the_same_seconds_as_the_live_line(monkeypatch):
    ui, out = _run(monkeypatch, columns="30")
    with ui.working():
        ui.think("hm")
        ui._since -= 41
        ui.think(" yes")
        _step(ui, "", "Yes.")
        ui.think("more, in the same reply")            # no second row
        ui.say("Really.")
    assert _shown(out) == "thought for 41s\n\nYes.\nReally.", "a narrow terminal drops the hint"


def test_interrupted_text_is_printed_as_written(monkeypatch):
    ui, out = _run(monkeypatch)
    try:
        with ui.working():
            ui.think("hm")
            ui.say("Use `total(")
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    assert _shown(out).endswith("\n\nUse `total(")
    ui.show_thoughts()
    assert _shown(out).endswith("hm\n")


def test_no_color_prints_as_before(monkeypatch):
    ui, out = _run(monkeypatch, color=False)
    with ui.working():
        _step(ui, "hm", "\n## A\n- **b** `c`")
    assert _shown(out) == "hm\n\n## A\n- **b** `c`\n"


def test_a_mark_that_waits_moves_the_live_line_down(monkeypatch):
    """A whole chunk held back, then a silence: the line must not stay in front of the text."""
    ui, out = _run(monkeypatch)
    ui.TICK, ui.HALF_S = 0.01, 0.05
    with ui.working():
        ui.think("hm")
        _wait_for_frame(out, len(out.getvalue()))
        ui.say("- ")
        size = len(out.getvalue())
        while "\r\n" not in out.getvalue()[size:]:
            time.sleep(0.01)
        ui.say("rest of it")
        ui.say(".\n")
    row = out.getvalue().rpartition("\033[0m\n\n")[2]
    assert re.sub(r"\033D\033M|\0337.*?\0338|\r\033\[K|\033\[[\d;]*m|\r", "", row, flags=re.S).startswith("• rest of it.\n"), repr(row)


def test_a_run_ends_with_its_time_without_the_wait_for_the_person(monkeypatch):
    ui, out = _run(monkeypatch)
    now = [100.0]
    monkeypatch.setattr("mentat.working.time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr("builtins.input", lambda *a: now.__setitem__(0, now[0] + 3000) or "y")

    def run(fail=False):
        now[0] += 400
        assert ui._input("Allow? ") == "y"
        ui.say("Fixed.")
        if fail:
            raise ValueError

    during(ui, run)
    assert _shown(out).endswith("Fixed.\n✓ 6m 40s\n"), _shown(out)
    with pytest.raises(ValueError):
        during(ui, run, fail=True)
    assert _shown(out).endswith("Fixed.\n6m 40s\n")
    during(ui, lambda: ui.info("copied"))
    assert _shown(out).endswith("copied\n"), "only a run has a time"


def test_how_long_a_run_took_reads_like_in_the_panel():
    assert [re.sub(r"\033\[[\d;]*m", "", ran(s)) for s in (0.2, 59, 61, 3700)] == ["✓ 1s", "✓ 59s", "✓ 1m 01s", "✓ 1h 01m"]
