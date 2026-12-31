"""What a JMP script does, read without running it: its database and query, what it asks, the steps on its tables, its charts.

The names are those of the mentat file: `inputs`, `tables` with `from`, `expect` and `steps`, `links`, `limits`, `filters`, `charts`, `left_out`, `open`.
It is no such file yet: a kind that the script doesn't tell is missing, and so is what only a person knows (`open`). Common commands only. A
statement that isn't understood is listed in `unread` and nothing is guessed from it: a variable that it sets counts as unknown from there on."""
from __future__ import annotations

from collections.abc import Mapping

from .jsl import JslError, Script, key
from .jslbase import MANY, QUIET, Found, mixes
from .jslcharts import NO_CHART, Charts

__all__ = ["JslError", "Found", "read", "stored"]


def read(script: str, file: str = "", told: dict[str, str] | None = None, press: tuple = (), library: Mapping[str, str] | None = None, names: Mapping[str, object] | None = None) -> Found:
    """`file` is the .jmp file that holds the script, whose table it then works on. `told`: what a person said of columns, number, category or time.
    `library`: the scripts that it can include, by file name in small letters. `names`: what the variables hold that it finds. Raises JslError when the script can't be read at all."""
    whole = Script(script)
    if names and mixes(";\n".join('{} = "{}"'.format(name, str(value).replace('"', '\\!"')) for name, value in names.items()), whole.text):
        names = None
    return Charts(whole, file, told, library, names).go(press)


def stored(script: str, file: str, told: dict[str, str] | None = None, press: tuple = ()) -> tuple[str, Found]:
    """A script from Jmp.scripts, which a table keeps as Its Name( the script ), and that name."""
    whole = Script(script)
    if len(whole.statements) == 1 and (one := whole.statements[0]).kind == "call" and one.parts and (one.key not in NO_CHART | QUIET | MANY or one.parts[0].calls(one.key)) and (one.parts[0].calls(one.key) or not hasattr(Charts, f"_call_{one.key}")):
        name, parts = one.said, one.parts
        if one.key == "newscript" and parts[0].kind == "text":
            name, parts = parts[0].said, parts[1:]
        whole.statements = parts
        return name, Charts(whole, "" if key(name) == "source" else file, told).go(press)  # Source says where the table came from
    return "", Charts(whole, file, told).go(press)
