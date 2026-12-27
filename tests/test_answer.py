"""The terminal's markdown (issue 857): what is drawn, what stays as written, and that the chunks don't matter."""
import random
import re
import time

import pytest

from mentat.answer import Answer, Markdown, ran

ANSWER = """## Cause

**total()** divides, so an empty cart ends in `None`.
- `cart.py` line 14
* the **old `x**y` one** stays
  - nested
```python
if not items:
    return 0  # `**not**` a heading
- key: 1
``
```
  ````md
  ```
  ````
~~~
```
~~~
### Head with `code` and **bold**
"""


def draw(text: str, size=None) -> str:
    m = Markdown()
    if size is None:
        return m.feed(text) + m.end()
    out, at = "", 0
    while at < len(text):
        n = size()
        out += m.feed(text[at:at + n])
        at += n
    return out + m.end()


def plain(drawn: str) -> str:
    return re.sub(r"\033\[[\d;]*m", "", drawn)


def styled(drawn: str) -> list[tuple[str, str]]:
    """Every character with the style it is shown in."""
    style, out = "", []
    for part in re.split(r"(\033\[[\d;]*m)", drawn):
        if part.startswith("\033"):
            style = "" if part == "\033[0m" else part
        else:
            out += [(ch, style) for ch in part]
    return out


def test_marks_are_drawn_and_code_copies_clean():
    drawn = draw(ANSWER)
    assert plain(drawn) == """Cause

total() divides, so an empty cart ends in None.
• cart.py line 14
• the old x**y one stays
  • nested
if not items:
    return 0  # `**not**` a heading
- key: 1
``
  ```
```
Head with code and bold
"""
    assert "\033[1mtotal()\033[0m" in drawn and "\033[38;5;136mNone\033[0m" in drawn
    assert re.sub(r"\033\[[\d;]*m", "", drawn) == re.sub(r"\033\[.*?[A-Za-z]", "", drawn)  # colours, never a cursor move


@pytest.mark.parametrize("text", ["snake_case and __init__", "f(*args, **kwargs)", "a * b * c", "x**2 + y**2", "#123 is open",
                                  "---", "| a | **b** |", "1. first", "[docs](docs/x.md)", "[docs](https://x.org/a?b=1)", "<https://x.org/a_b_c>",
                                  "see https://x.org/a.", "an `open one", "**never closed",
                                  "** not bold **", "+ added", "src/**/*.py and tests/**/*.py", "**far " + "x" * 400 + "**", "-", "`", "**"])
def test_these_stay_as_written(text):
    assert draw(text) == text and draw(text + "\n") == text + "\n"


def test_an_unclosed_code_block_ends_with_the_text():
    m = Markdown()
    assert plain(m.feed("```\n# a\n") + m.end()) == "# a\n"
    assert plain(m.feed("# b\n")) == "b\n"


def test_a_half_arrived_mark_waits():
    m = Markdown()
    assert m.feed("keeps the *") == "keeps the "
    assert m.feed("*ol") == ""
    assert m.feed("d** label") == "\033[1mold\033[0m label"


def test_the_chunks_make_no_difference():
    rng = random.Random(857)
    bits = ["`", "``", "```", "**", "*", "***", " ", "\n", "a", "b_", "x" * 299, "# ", "- ", "|", "~~~", "1", "("]
    texts = [ANSWER] + ["".join(rng.choices(bits, k=rng.randint(1, 30))) for _ in range(500)]
    for text in texts:
        whole = styled(draw(text))
        assert styled(draw(text, lambda: 1)) == whole, repr(text)
        assert styled(draw(text, lambda: rng.randint(1, 6))) == whole, repr(text)


def test_a_long_line_with_an_open_mark_is_not_slow():
    start = time.monotonic()
    text = "**open " + "word `code` " * 5000
    assert plain(draw(text, lambda: 4)) == text.replace("`", "")
    assert time.monotonic() - start < 5


def test_how_long_a_run_took_reads_like_in_the_panel():
    assert [re.sub(r"\033\[[\d;]*m", "", ran(s)) for s in (0.2, 59, 61, 3700)] == ["✓ 1s", "✓ 59s", "✓ 1m 01s", "✓ 1h 01m"]


def test_a_thought_leaves_one_row_above_its_text():
    def plain(text):
        return re.sub(r"\033\[[\d;]*m", "", text)
    a = Answer()
    assert a.think("Let me see.\n" * 200)
    a.end()                                         # it ended in a tool call: no row
    assert a.think("Now I know.") and not a.think(" Yes.")
    assert a.say("\n\n", 12, 80) == ""
    assert plain(a.say("It is so.\n", 12.7, 80)) == "thought for 12s · /thoughts shows it\n\nIt is so.\n"
    a.think("more, in the same reply")
    assert plain(a.say("Really.\n", 5, 80)) == "Really.\n"
    assert a.thoughts().count("Let me see.") == 200 and "Now I know. Yes." in a.thoughts()
    a.end()
    a.think("hm")
    assert plain(a.say("Yes.\n", 41, 30)).startswith("thought for 41s\n\n"), "a narrow terminal drops the hint"
