"""The chat's thinking line stays away while a prompt is open or a line is half written (#536)."""

import io
import time

from mentat.working import WorkingUI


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
