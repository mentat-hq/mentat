"""A JMP script that the person wants in Python (switch JSLPY). Qwen writes the Python, so mentat can't say how much of it is right. What it can do by itself:
find the lines that JMP and pandas count differently, give Qwen their rules, and name them under the answer: "2 of 20 steps need a check: line 14 (Col Quantile),
line 31 (Date DMY). Not compared with JMP." Plain code. Nobody here can run JMP, so a sentence that says the numbers are JMP's goes (facts.py)."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .jsl import JslError, Node, Script

NOT_COMPARED = "Not compared with JMP."
NO_MATCH = "nobody ran the script in JMP here"  # why a claim goes
NAMED, SCRIPTS, MOST = 3, 5, 400_000

_PYTHON = r"(?:an? |the |some |real |plain )?(?:\w+ )?(?:python|pandas|notebook)\b"
_INTO = rf"(?:(?:to|into)\s+(?:{_PYTHON}|[\w./-]+\.(?:py|ipynb)\b)|(?:in|as|using|with)\s+{_PYTHON}|as\s+[\w./-]+\.(?:py|ipynb)\b)"
_JSL = r"(?:[\"'`]?[\w./~\\-]+\.jsl\b[\"'`]?|(?:jmp|jsl)(?:['’]s)?\s+(?:script|file|code|program)s?\b|\bjsl\b)"  # the script, not "JMP dates" or "the JMP export"
_VERB = r"(?<!the )(?<!\ba )(?<!your )\b(?:convert|translate|port|rewrite|turn|move|migrate|redo)(?:ing)?"
_ON = r"(?:(?!\n\s*\n|\b(?:to|into|not|then|never|without|don['’]?t)\b)(?:[^.?!]|\.(?=\w))){0,160}?"  # within the sentence, where limits.jsl has a dot too, and up to the first target
_FEW = r"(?:\s+(?!(?:for|in|of|about|to|into|with|off)\b)[\w\"'`]+){0,4}?\s+"
_ASK = re.compile("|".join((
    rf"{_VERB}{_FEW}{_JSL}{_ON}\b{_INTO}",
    rf"{_VERB}\s+(?:\w+\s+){{0,3}}?from\s+(?:jsl|jmp)\s+{_INTO}",
    rf"(?P<it>{_VERB}\s+(?:it|this|that|these|them|everything|(?:the|my|this|that|these) (?:script|code|file)s?)\b(?:(?!\b(?:to|into|not)\b)[^.?!\n]){{0,60}}?\b{_INTO})",
    rf"\b(?:need|want|like|get|have|make|give me)\b{_FEW}{_JSL}{_ON}\b(?:{_INTO}|(?:convert|translat|port|rewritt|turn|mov|migrat)\w*\s+{_INTO})",
    rf"\b(?:python|pandas)\s+(?:version|port|translation|equivalent|copy)\s+(?:of|for)\s+(?:\w+\s+){{0,2}}?{_JSL}",
)), re.I)
_DENY = re.compile(r"(?:n['’]t|\b(?:dont|not|never|without|instead of|rather than|no need|no reason))(?:\s+(?!(?:so|and|but|please)\b)\w+){0,5}\s*$", re.I)
_FENCE = re.compile(r"^```[^\n]*\n(.*?)^```", re.M | re.S)
_PATH = re.compile(r"[\"'`]([^\"'`\n]{1,300}\.jsl)[\"'`]|(?<![\w./~\\-])([\w./~\\-]{1,300}\.jsl)\b", re.I)
_CODE_LINE = re.compile(r"^\s*(?://|/\*|Names Default To Here)|<<|;\s*$|^\s*\w+\s*=\s*Open\s*\(", re.I | re.M)


def _if_on_column(n: Node) -> bool:
    return n.calls("if") and bool(n.parts) and any(p.kind == "column" for p in n.parts[0].all()) and any(p.kind == "sign" for p in n.parts[0].all())


@dataclass(frozen=True)
class Row:
    """A line of the sheet in docs/jsl-to-python.md, word for word."""
    of: Callable[[Node], bool]
    says: str
    shown: bool = False  # also under the answer. The others go to Qwen alone


ROWS = (
    Row(lambda n: n.calls("colquantile", "quantile", "quantiles"),
        "Quantiles, `Col Quantile( :x, p, :group )` too: the rank is p * (n + 1) among the n values that aren't missing, with a straight line between two neighbours, and never outside the smallest and "
        "largest value. That is `np.quantile( x, p, method=\"weibull\" )`, or `PERCENTILE.EXC` in Excel. The pandas default is another rule and gives other numbers.", True),
    Row(lambda n: n.calls("datedmy", "datemdy", "today"),
        "Date-times are seconds since January 1, 1904, without a time zone. A plain number in a date column is that. In pandas: `pd.to_datetime( x, unit=\"s\", origin=\"1904-01-01\" )`. "
        "`Date DMY( day, month, year )` and `Date MDY( month, day, year )` give such numbers.", True),
    Row(lambda n: n.calls("inminutes", "inhours", "indays"), "`In Minutes( n )`, `In Hours( n )`, `In Days( n )` are seconds: a difference divided by `In Days( 1 )` is in days.", True),
    Row(lambda n: n.calls("substr", "word") or n.kind == "index" and n.parts[0].kind == "column",
        "Counting starts at 1: `Substr( text, 5, 3 )` starts at the fifth character, in Python `text[4:7]`. `Word( 3, text, \"/\" )` is the third word, in Python `text.split( \"/\" )[2]`. `:x[1]` is the first row."),
    Row(lambda n: n.calls("word", "words"), "`Word` takes several separators in a row as one."),
    Row(_if_on_column, "`If( test, x, y )` gives missing when the test is missing. It doesn't go on to `y`. In pandas `np.where` would give `y`, and `!=` with NaN is true. "
                       "So set the result to missing wherever a column in the test is missing."),
    Row(lambda n: n.calls("sum", "mean") and len(n.parts) > 1, "`a + b` is missing when one is missing. `Sum( a, b )` and `Mean( a, b )` skip missing values."),
    Row(lambda n: n.calls("stddev", "colstddev"), "Standard deviation divides by n - 1, like pandas `std()`. `np.std` needs `ddof=1`."),
    Row(lambda n: n.calls("includenonmatches"), "`Join` with `Include Nonmatches( 1, 0 )` keeps every row of the first table, `( 0, 1 )` every row of the second, `( 0, 0 )` only matches."),
)
NAMES = "Names ignore capitals and spaces: `:batchcode`, `:Batch Code` and `:BATCHCODE` are the same column. Look up the real header in the file, and write that one."


@dataclass
class Look:
    """What mentat read before Qwen began. `all`: steps of the scripts, `check`: those with a line that is shown, `spots`: (where, the command) of each."""
    asks: bool = False  # the person asked whether the result is JMP's
    all: int = 0
    check: int = 0
    spots: list[tuple[str, str]] = field(default_factory=list)
    rows: list[str] = field(default_factory=list)
    older: set[str] = field(default_factory=set)  # tables there before that no script opens or saves: one may be from JMP


def wanted(text: str, around: str = "") -> bool:
    """Whether the person asks for a JMP script in Python. `around`: the whole message, where `text` is one sentence of it: it can name or hold the script."""
    asked = re.sub(r"^\s*>.*$", " ", _FENCE.sub(" ", text[:MOST]), flags=re.M)
    asked = re.sub(r"\b(?:can|could|would|won)['’]?n?['’]?t you\b", "please", asked, flags=re.I)
    hit = next((m for m in _ASK.finditer(asked) if not _DENY.search(asked[max(0, m.start() - 80):m.start()])), None)
    return bool(hit) and (not hit["it"] or bool(re.search(_JSL, f"{asked} {around}", re.I)) or bool(_pasted(around or text)))


def _pasted(text: str) -> list[Script]:
    """The scripts in the message itself: its blocks of code, else all from the first line that looks like one."""
    from .jslcount import of_script  # only here and below: the reader of whole scripts would slow every start of mentat
    text = text[:MOST]
    parts = [m[1] for m in _FENCE.finditer(text)]
    if not parts and (m := _CODE_LINE.search(text)):
        parts = [text[text.rfind("\n", 0, m.end()) + 1:]]
    return [s for p in parts if (s := _script(p)) and re.search(r"<<|(?<![:\w]):(?!:)\w", s.text) and (of_script(s) or _spots(s))]


def _script(text: str) -> Script | None:
    try:
        return Script(text)
    except (JslError, RecursionError):
        return None


def _files(text: str, root: Path) -> list[tuple[str, Script]] | None:
    """The .jsl files that the message names, or the only one in the folder. None: there is none."""
    from .convertfile import script as read_script
    there = [Path(a or b) for a, b in _PATH.findall(_FENCE.sub(" ", text[:MOST]))]
    found = list(dict.fromkeys(p for one in there if (p := root / one).is_file() and p.resolve().is_relative_to(root.resolve())))
    if not there and len(only := [p for p in root.glob("*.jsl") if p.is_file()]) == 1:
        found = only
    out = []
    for p in found[:SCRIPTS]:
        try:
            if s := _script(read_script(p)):
                out.append((p.name, s))
        except OSError:
            continue
    return out if found else None


def _spots(script: Script) -> list[tuple[Row, Node]]:
    return [(row, n) for one in script.statements for n in one.all() for row in ROWS if row.of(n)]


def look(text: str, root: Path) -> Look | None:
    """None when the person doesn't want a JMP script in Python, or mentat can't see one."""
    if not wanted(text):
        return None
    from .jslcount import of_script
    try:
        files = _files(text, root)
    except (OSError, ValueError, RuntimeError):
        files = None
    scripts = [("", s) for s in _pasted(text)] if files is None else files
    if files is None and not scripts:
        return None
    out, rows = Look(asks=asks(text)), set()
    for name, script in scripts:
        where = f"{name} " * (len(scripts) > 1)
        found = _spots(script)
        rows |= {ROWS.index(row) for row, _ in found}
        shown = {n.start: n for row, n in found if row.shown}
        every = of_script(script, shown)
        out.all += len(every)
        out.check += sum(any(one.start <= s < one.end for s in shown) for one in every.values())
        out.spots += dict.fromkeys((f"{where}line {script.line(n)}", " ".join(n.said.split())) for _, n in sorted(shown.items()))
        columns = [n for one in script.statements for n in one.all() if n.kind == "column"]
        if NAMES not in out.rows and len({n.key for n in columns}) < len({n.said for n in columns}):
            out.rows.append(NAMES)
    named = {m.lower() for _, s in scripts for m in _TABLE.findall(s.text[:MOST])}
    out.older = {p.name for p in root.glob("*.*") if _TABLE.fullmatch(p.name) and p.name.lower() not in named}
    out.rows[:0] = [ROWS[i].says for i in sorted(rows)]
    return out


def brief(found: Look) -> str:
    """For Qwen, behind the person's words."""
    lines = "".join(f"\n- {row}" for row in found.rows)
    return (f"Where JSL and pandas give different numbers in this script:{lines}\n" if lines else "") + "Nobody ran the script in JMP here, so don't say that the result matches JMP."


def line(found: Look) -> str:
    """Under the answer."""
    if not found.spots:
        return "JMP script: not compared with JMP."
    more = len(found.spots) - NAMED
    named = ", ".join(f"{where} ({what})" for where, what in found.spots[:NAMED]) + f" and {more} more" * (more > 0)
    return f"JMP script: {found.check} of {found.all} step{'s' * (found.all != 1)} need{'s' * (found.check == 1)} a check: {named}. {NOT_COMPARED}"


# ---- claims ----
_RESULT = r"(?:numbers?|values?|results?|rows?|tables?|outputs?|figures?|quantiles|limits|dates|answers?|data|thing)\b"
_SAYS = r"(?:give|show|produce|write|print|return|report|compute|calculate|get|save)s?\b"
_LIKE = re.compile(r"\b(?:same|match(?:es|ed|ing)?|identical(?:ly)?|equals?|equivalent|agrees?|reproduces?d?|replicates?d?|exact(?:ly)?|consistent|parity|lines? up|in line)\b|\b([a-z]+)[- ]for[- ]\1\b", re.I)
_IS = re.compile("|".join((  # says it without such a word
    r"\bwhat JMP(?: itself)? (?:would\b|gave\b|" + _SAYS + ")",
    r"\bJMP\b(?:[^.;\n]|\.(?=\w)){0,70}?\b(?:would|will|should)\s+(?:also |then )?" + _SAYS + r"\s+(?:\w+\s+)?(?:it|them|these|this|those|that)\b",
    r"\b(?:give|show|get|produce|return|are|is|has|have|contain)s?\s+(?:you |us )?(?:JMP['’]s (?:\w+ )?|the JMP )" + _RESULT,
    r"\b(?:as|like) (?:in )?JMP (?:itself )?(?:would\b|gave\b|" + _SAYS + ")",
    r"\b(?:verified|checked|validated|confirmed|tested|compared)\s+(?:against|with|in|by)\s+JMP\b",
    r"\bagainst JMP\b[^.;\n]{0,40}\b(?:would|will|should) (?:pass|match|agree|succeed)",
    _RESULT + r" (?:that |which )?(?:JMP(?:['’]s script)?|the JSL(?: script)?)(?: itself)? (?:would\b|" + _SAYS + ")")), re.I)
_ASKED = re.compile(r"(?:\b(?:same|match\w*|identical|what|equal\w*|agree\w*)\b|\blike\b(?= JMP| in JMP))[^.?\n]{0,50}\bJMP\b[^.?\n]{0,60}\?|\bJMP\b[^.?\n]{0,40}\b(?:same|match\w*|identical|agree\w*)\b[^.?\n]{0,60}\?", re.I)
_QUESTION = re.compile(r"\b(?:does|do|is|are|will|would) (?:it|this|that|they|the \w+) [^.:\n]{0,60}\bJMP\b[^.:\n]{0,20}:", re.I)  # asked again with a colon, before the answer
_RULE = r"(?:columns?|order|names?|headers?|layout|format\w*|rules?|logic|methods?|definitions?|formulas?|conventions?|defaults?|interpolation|semantics|epoch|time ?zone|tz|steps?|structure|algorithms?|math|approach|inputs?|files?|data|machines?|pipeline|typical \w+|`?[\w-]+\.(?:csv|tsv|xlsx?|jmp|jsl)`?)(?!\w)"
_NOT_RESULTS = re.compile("|".join((  # how it's done and how the file looks can be known without JMP
    rf"\b(?:same|matching|identical|equivalent)\b(?: \w+){{0,3}} {_RULE}(?:(?:,? and |/|, )(?:the )?(?:same )?{_RULE})*(?:[^.;\n]{{0,30}}?\b(?:as|like)? ?JMP(?:['’]s)?(?: {_SAYS}| (?:does|would|uses?|has)\b)*)?",
    rf"\bJMP['’]s (?:[\w`-]+ ){{0,4}}?(?:{_RULE}|`[^`\n]*`)",
    r"\b(?:to|as) (?:match|get|give|reproduce|replicate|have|keep|make|mimic|produce|be)\b[^.,;:\n]{0,60}?\bJMP\b(?:['’]s)?(?: \w+)?",  # what it was done for
    r"(?<!same as )\b(?:the|this|your|a) JMP (?:script|file|date\S*|code)\b(?!['’])")), re.I)
_NO_GAP = re.compile(r"\b(?:no|zero|without(?: any| a)?)\s+(?:\w+\s+)?differences?\b", re.I)
_OPEN = re.compile(r"\b(?:not|never|no|nothing|none|nobody|cannot|if|whether|unless|may|might|could|expect\w*|assum\w*|differ\w*|unverif\w*|uncheck\w*)\b|n['’]t\b", re.I)
_UNSURE = re.compile(r"(?:\b(?:not|never|cannot)|n['’]t)\b(?:\s+\w+){0,3}\s+(?:verif|compar|confirm|check|measur|test)\w*", re.I)
_BRACKET = re.compile(r"\([^()\n]*\)?")
_OF_JSL = re.compile(r"\b(?:the |original )JSL(?:(?: script)?(?: itself)? (?:would|" + _SAYS + ")|['’]s " + _RESULT + "| (?!data)(?:version|" + _RESULT + "))", re.I)
_YES = re.compile(r"[^\w`]*(?P<more>(?:\w+\s+){0,3})yes\b[^\w`]*", re.I)
_TABLE = re.compile(r"[\w-]+\.(?:csv|tsv|txt|xlsx?|jmp)\b", re.I)


def asks(text: str) -> bool:
    """Whether a question in it is about the result being JMP's."""
    return bool(_ASKED.search(text))


def claims(said: str, found: Look) -> bool:
    """Whether this part of a sentence says that the numbers are JMP's."""
    said = _NO_GAP.sub("the same", said.replace("*", ""))
    if _UNSURE.search(said) or any(name in said for name in found.older):  # compared with that file, which the person can check
        return False
    return any(_claims(part) for part in (_BRACKET.sub(" ", said), *_BRACKET.findall(said)))  # "(UTC, as JMP uses)" is about something else than what stands around it


def _claims(said: str) -> bool:
    said = _NOT_RESULTS.sub(" ", said)
    if _OPEN.search(said):
        return False
    same = _LIKE.search(said)
    return bool(_IS.search(said) or same and re.search(r"\bJMP\b", said) or same and re.search(_RESULT, said, re.I) and _OF_JSL.search(said))


def cut(said: str, found: Look, asked: bool = False) -> tuple[str, str]:
    """(what stays of this part of a sentence, what goes). `asked`: the question whether it is JMP's stands in the answer itself, so a yes means that, too."""
    at = said.rfind("?") + 1 or (m.end() if (m := _QUESTION.search(said)) else 0)
    question, answer = said[:at], said[at:]
    gone = ""
    if (found.asks or asked) and (yes := _YES.match(answer)):
        gone, answer = (answer, "") if yes["more"] else (yes[0], answer[yes.end():])
    if answer.strip(" *\"'”)") and claims(answer, found):
        gone, answer = said[at:], ""
    if gone and not answer.strip(" .*") and "JMP" in question:
        answer = f" {NOT_COMPARED}"
    return (question + answer if gone else said), gone.strip(" *—–-,:\"”")
