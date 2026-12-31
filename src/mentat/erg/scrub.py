"""JMP scripts (JSL) without their passwords and keys, for everything that shows, sends or keeps one. It fails closed: a script that speaks of a
password in a way this can't follow gives None, and then nobody gets to see it.

The script is cut into names, strings, comments and signs as JMP does it. From there it looks at values, not only at words: the pieces of a joined
text are read as one, a variable that ends up as a password loses its value wherever it gets one, and so does an argument of the script's own
functions. What is taken out leaves [removed] behind, so that a missing part shows. Too much may go, but too little must not. What can't be seen
from the text stays unseen: a password that is spelled in character codes and never called one."""
from __future__ import annotations

import re
from collections.abc import Iterator

from .address import _IN_URL, _TYPING

GONE = "[removed]"
LONGEST = 1_000_000  # letters of a script that has to be looked at closely
_VALUE = "\ue000"  # stands in a joined text for a piece that is no plain string
_WORDS = ("password", "passwd", "passphrase", "passcode", "pswd", "pwd", "secret", "token", "credential", "bearer", "identifiedby", "authorization",
          "apikey", "accesskey", "accountkey", "privatekey", "sharedkey", "subscriptionkey", "accesssignature")
_KEY = (r"(?:pass[ _-]?(?:word|wd|phrase|code)|pswd|pwd|secret|token|credential|authorization|"
        r"(?:api|access|account|private|shared|subscription)[ _-]?(?:access[ _-]?)?(?:key|signature))")
_SAYS = re.compile(rf"(?i){_KEY}|\bbearer\b|\bidentified\s+by\b")
_IS = r"""\\?["'\]]{0,2}\s*(?:=>|:=|==?|:)\s*"""
_PAIR = re.compile(rf"(?i){_KEY}\w{{0,40}}{_IS}|[?&]sig=|\bbearer\s+|\bidentified\s+by\s+(?:values\s+)?")
_SHORT = re.compile(rf"(?i)(?<![a-z0-9])(?:pw|pass|passw){_IS}")  # only beside a user or a server
_SIGN_IN = re.compile(r"(?i)\b(?:uid|user|user ?id|username|usr|login|dsn|server|host|driver|data source)\s*[=:]")
_UNLIKE = re.compile(rf"(?i){_KEY}\w{{0,40}}[\"\]]?\s*(?:<>|!=|(?:not\s+)?like\b)\s*(?=N?')")  # in a query
_WHOLE = re.compile(r"""\{(?:[^}]++|\}\})*+(?:\}|$)|"(?:[^"]++|"")*+(?:"|$)|'(?:[^']++|'')*+(?:'|$)""")
_LINE = re.compile(r"[^;\n]*")
_SQL_PART = re.compile(r"--[^\n]*|/\*[\s\S]*?(?:\*/|$)|'(?:[^']++|'')*(?:'|$)")
_AFTER = re.compile(r"(?i)\s*(?:[,;)}\]&\n]|$|(?:and|or|group|order)\b)")
_FLAG = re.compile(r"(?i)(?:^|\s)-(?:pw|p|-?pass\w*)[\s=]*(\S*)")
_CAPTION = re.compile(rf"(?i)(?:[^\w{_VALUE}]|\b(?:please|enter|type|your|the|a|user|name|username|login|id|and|or|for|database|db|server|wrong|missing|no|not|invalid|is|was|"
                      r"required|change|reset|show|hide|forgot|password|passwd|pwd|passphrase|passcode|token|secret|api|access|key|credentials?)\b)*+")
_TOKEN = re.compile(r"""\s+|(?P<c>//[^\r\n]*|/\*)|(?P<s>")|(?P<d>\d[\d.]*(?:[eE][+-]?\d+)?)|(?P<n>[^\W\d][\w.%'\\]*(?:\s+[\w.%'\\]+)*)"""
                    r"""|(?P<o>\|\|=?|=>|==|!=|<=|>=|<<|[-+*/]=|.)""", re.DOTALL)
_INSIDE = re.compile(r'(?:[^"\\]++|\\!.|\\(?!!))*+', re.DOTALL)  # of a string, where \!" is a quote
_ESCAPE = re.compile(r"\\!(?:[Uu]([0-9A-Fa-f]{4})|(.))", re.DOTALL)
_SETS, _SAME = {"=", "||=", "+=", "=>"}, {"==", "!=", "<", ">", "<=", ">="}
_BUILDS = {"insert", "insertinto", "substitute", "substituteinto", "concat", "concatenate", "concatto", "concatitems", "match", "contains", "equal", "startswith", "endswith", "munger", "regex", "send", "left", "right", "substr", "reverse", "repeat",
           "foreach", "transformeach", "filtereach"}
_CODES = {"missingvaluecodes", "valueorder", "valueordering", "customorder", "valuelabels", "valuecolors"}
_KEY_CALLS = {"insert", "insertinto", "header", "newtablevariable", "settablevariable", "setenvironmentvariable"}
_COL_MSGS = {"setproperty", "setvalues", "format", "setname", "datatype", "setdatatype", "modelingtype", "setmodelingtype", "setdisplaywidth", "formula", "setformula", "setselected", "setlock", "colorcells"}


class _Unclear(Exception):
    """The script says something about a password that can't be followed."""


def clean(script: str) -> str | None:
    """The script or formula without its passwords and keys, or None if it can't be made safe."""
    if not _hints(script):
        return script
    try:
        return _Script(script).cleaned() if len(script) <= LONGEST else None
    except (_Unclear, LookupError):
        return None


def clean_value(name: str, value: str) -> str:
    """A text that is kept under a name, such as a table variable or a line of a connection. It is no script, so a quote in it means nothing."""
    if _is_key(_plain(name)) or _weak(_plain(name)):
        return GONE if value.strip() else value
    cuts, _, unclear = _look(value)
    return GONE if unclear else _cut(value, cuts)


def _hints(text: str) -> bool:
    return (bool(re.search("|".join((*_WORDS, "pw", "pass", "runprogram")), _squeezed(text))) or "\\!u" in text.lower()
            or bool(re.search(r'(?i):(?:["\s|(),]|concat(?:enate)?)*+/(?:["\s|(),]|concat(?:enate)?)*+/|"[^":\r\n]*+:[^"@\r\n]*+@', text)))


def _squeezed(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


def _plain(name: str) -> str:
    return re.sub(r"[\s_]+", "", name).lower()  # to JMP, Open Database and opendatabase are one name


def _is_key(name: str) -> bool:
    return bool(re.search(_KEY, name)) and name != "passwordstyle"


def _weak(name: str) -> bool:
    """Names that are more often something else, like a pulse width or a test that passed: only a string they get is taken out."""
    return bool(re.fullmatch(r"(?:.*[^p]|)pw\d*|(?:db|sql|user|my|)pass\d*", name))


def _cut(text: str, cuts: list[tuple[int, int]]) -> str:
    out, at = [], 0
    for start, end in sorted(cuts):
        if end > at:
            out += [text[at:start], GONE] if start >= at else []
            at = end
    return "".join(out) + text[at:]


def _look(text: str, program: bool = False, allow_sql: bool = True) -> tuple[list[tuple[int, int]], bool, bool]:
    """Where in a text the secrets are, whether it ends in the middle of one, and whether it speaks of one in another way."""
    cuts, known, ends = [], [], False
    sql = allow_sql and re.match(r"(?i)\s*(?:select|with)\b", text) and not _SIGN_IN.search(text)
    keys = [_PAIR] + [_SHORT] * bool(_SIGN_IN.search(text)) + [_UNLIKE] * bool(sql)
    for pattern in keys:
        at = 0
        while m := pattern.search(text, at):
            at = end = m.end() + (bool(sql) and text[m.end():m.end() + 2] in ("N'", "n'"))
            if whole := _WHOLE.match(text, at):
                end = whole.end()
                if len(whole[0]) < 2 or whole[0][-1] not in "}\"'" or not _AFTER.match(text, end):
                    end = _LINE.match(text, end).end()
            elif not sql or text[at:at + 1].isdigit() or text[at:at + 1] == _VALUE:  # in a query, a bare word is a column
                end = _LINE.match(text, at).end()
            known.append((m.start(), end))
            if end > at:
                cuts.append((at, end))
            ends |= end == len(text)
            at = max(end, at)
    if sql:  # strings and comments inside a query are text, not column names
        for m in _SQL_PART.finditer(text):
            s = m[0]
            a = m.start() + (1 if s[0] == "'" else 2)
            b = m.end() - (1 if s[0] == "'" and len(s) > 1 and s[-1] == "'" else 2 if s[:2] == "/*" and len(s) > 3 and s[-2:] == "*/" else 0)
            inner = text[a:b]
            if inner and (program or _SAYS.search(inner) or _PAIR.search(inner) or "://" in inner):
                more, tail, bad = _look(inner, program, False)
                found = [(a, b)] if bad else [(a + s, a + t) for s, t in more]
                cuts += found
                known += found
                ends |= tail and m.end() == len(text)
    for word in re.finditer(r"\S+", text) if "://" in text else ():
        cut = word[0].rfind("@") + 1  # looking for the last @ once per word keeps a long line quick
        for pattern, part, start in ((_IN_URL, word[0][:cut], word.start()), (_TYPING, word[0][cut:], word.start() + cut)):
            cuts += [(start + m.start(m.lastindex), start + m.end(m.lastindex)) for m in pattern.finditer(part) if m[m.lastindex]]
        ends |= word.end() == len(text) and bool(re.search(r"://[^\s/@:]+:(?!\d{1,5}$)[^\s/@]*$", word[0]))
    if program:
        cuts += [m.span(1) for m in _FLAG.finditer(text) if m[1]]
    rest, at = [], 0
    for start, end in sorted(known + cuts):
        rest.append(text[at:max(start, at)])
        at = max(at, end)
    left = " ".join(rest + [text[at:]])
    unclear = bool(_SAYS.search(left)) and not sql and not _CAPTION.fullmatch(text)
    return cuts, ends, unclear


class _Token:
    __slots__ = ("end", "kind", "places", "start", "text")

    def __init__(self, kind: str, start: int, end: int, text: str, places: list[int] | None = None):
        self.kind, self.start, self.end, self.text = kind, start, end, text
        self.places = places  # of a string's letters in the script, and of its end


def _string(script: str, at: int) -> _Token:
    """The string whose first mark stands at `at`: "..." or "\\[...]\\", where nothing inside has a meaning."""
    raw = script.startswith('"\\[', at)
    start = at + (3 if raw else 1)
    end = script.find(']\\"', start) if raw else _INSIDE.match(script, start).end()
    if end < 0 or end == len(script):
        raise _Unclear
    if raw or "\\!" not in script[start:end]:
        return _Token("s", at, end + (3 if raw else 1), script[start:end], None)
    letters, places, last = [], [], start
    for m in _ESCAPE.finditer(script, start, end):
        letters.append(script[last:m.start()])
        places += range(last, m.start() + 1)
        letters.append(chr(int(m[1], 16)) if m[1] else {"n": "\n", "r": "\r", "t": " ", "N": "\n"}.get(m[2], m[2]))
        last = m.end()
    places += range(last, end + 1)
    return _Token("s", at, end + 1, "".join(letters) + script[last:end], places)


class _Script:
    def __init__(self, script: str):
        self.script, self.tokens, self.comments = script, [], []
        self._tokens()
        self.close, self.opened, self.up = {}, {}, []  # where a bracket ends, where it began, and the bracket each token stands in
        stack = [-1]
        for i, t in enumerate(self.tokens):
            if t.kind == "o" and t.text in ")}]":
                if len(stack) < 2 or self.tokens[stack[-1]].text + t.text not in ("()", "{}", "[]"):
                    raise _Unclear
                self.opened[i] = stack[-1]
                self.close[stack.pop()] = i
            self.up.append(stack[-1])
            if t.kind == "o" and t.text in "({[":
                stack.append(i)
        if len(stack) > 1:
            raise _Unclear
        # By bracket: the round one that a list stands in, the nearest call around it that builds a text, and whether Run Program is around it
        self.call, self.builds, self.program = {-1: -1}, {-1: -1}, {-1: False}
        for i in sorted(self.close):
            self.call[i] = i if self._is(i, "(") else self.call[self.up[i]]
            self.builds[i] = i if self._name(i - 1) in _BUILDS else self.builds[self.up[i]]
            self.program[i] = self.program[self.up[i]] or self._name(i - 1) == "runprogram"
        self.ends = [len(self.tokens)] * (len(self.tokens) + 1)  # behind the last token of the expression that starts there
        for i in range(len(self.tokens) - 1, -1, -1):
            self.ends[i] = i if self._is(i, ";", ",", ")", "}", "]") else self.ends[self.close.get(i, i) + 1]
        self.functions = {self._target(i - 1) for i, t in enumerate(self.tokens) if t.kind == "n" and t.text in ("function", "method")} - {""}
        self.assigned = {self._target(i) for i, t in enumerate(self.tokens) if t.kind == "o" and t.text in _SETS}
        words = [(i, _plain(t.text)) for i, t in enumerate(self.tokens) if t.kind == "s" and len(t.text) < 40]
        self.signs = {self.up[i] for i, w in words if w in ("user", "username", "userid", "uid", "usr", "login", "host", "server")}
        self.fails = {self.up[i] for i, w in words if w in ("fail", "failed")}
        self.results = self.fails - self.signs - {-1} if self.signs else self.fails  # where "Pass" is a result
        # Names: of passwords, of texts that end inside one, of texts with one, of functions that get one
        self.tainted, self.open, self.holds, self.taken = set(), set(), set(), set()
        self.covered, self.work = (0, 0), 0
        self.gone, self.cuts = set(), {}  # whole tokens, and pieces of strings
        self.values = set()  # what stood there, to find it elsewhere

    def _tokens(self) -> None:
        at, script = 0, self.script
        while at < len(script):
            m = _TOKEN.match(script, at)
            kind, end, text = m.lastgroup, m.end(), m[0]
            if kind == "s":
                token = _string(script, at)
                end = token.end
                if re.match(r"[nN](?!\w)", script[end:end + 2]):  # "my password"n is a name
                    token, end = _Token("n", at, end + 1, _plain(token.text)), end + 1
                if [t.text for t in self.tokens[-2:]] == ["name", "("] and token.kind == "s" and (more := re.compile(r"\s*\)").match(script, end)):
                    start = self.tokens[-2].start
                    del self.tokens[-2:]
                    token, end = _Token("n", start, more.end(), _plain(token.text)), more.end()
                self.tokens.append(token)
            elif kind == "c":
                if text == "/*":
                    end = script.find("*/", end) + 2
                    if end < 2 or "/*" in script[at + 2:end]:  # nobody says whether JMP ends that at the first */
                        raise _Unclear
                self.comments.append(_Token("c", at, end, script[at:end]))
            elif kind:
                self.tokens.append(_Token(kind, at, end, _plain(text) if kind == "n" else text))
            at = end

    def _is(self, i: int, *signs: str) -> bool:
        return 0 <= i < len(self.tokens) and self.tokens[i].kind == "o" and self.tokens[i].text in signs

    def _name(self, i: int) -> str:
        return self.tokens[i].text if 0 <= i < len(self.tokens) and self.tokens[i].kind == "n" else ""

    def _target(self, sign: int) -> str:
        """The name that gets a value from the sign at `sign`, also in x[1] = ..."""
        if not self._is(sign, *_SETS):
            return ""
        i = sign - 1
        while self._is(i, "]"):
            i = self.opened[i] - 1
        return self._name(i)

    def _spend(self, tokens: int) -> None:
        self.work += tokens
        if self.work > 50 * len(self.tokens):  # no script that people write goes in such circles
            raise _Unclear

    def _blank(self, start: int, end: int, strings_only: bool = False) -> None:
        """Take out every string and number from start to end, and the values of the names there, wherever they get them."""
        if self.covered[0] <= start and end <= self.covered[1]:
            return
        self._spend(end - start)
        if not strings_only:
            self.covered = start, end
        index = 0
        for i in range(start, end):
            t = self.tokens[i]
            if t.kind == "s" or t.kind == "d" and len(t.text) > 3 and not strings_only and i >= index:
                self.gone.add(i)
            elif t.kind == "n" and not strings_only and i >= index and not self._is(i + 1, ":") and (t.text in self.assigned or not self._is(i + 1, "(")):
                self.tainted.add(t.text)
            elif self._is(i, "[") and i > start and self.tokens[i - 1].kind == "n":
                index = max(index, self.close[i])  # which one of a list is no secret

    def _flat(self, pieces: list[tuple[int, int]], done: set[int]) -> list[tuple[int, int]]:
        """Inline plain Concat/Concatenate calls so they behave like ||."""
        out, todo = [], list(reversed(pieces))
        while todo:
            p, q = todo.pop()
            if self._name(p) in ("concat", "concatenate") and self._is(p + 1, "(") and self.close[p + 1] == q - 1:
                i, end, start, sub = p + 2, q - 1, p + 2, []
                while i < end:
                    t = self.tokens[i]
                    if t.kind == "o" and t.text not in ("(", "{", "[", ":"):
                        if t.text not in ("||", ","):
                            break
                        if i > start:
                            sub.append((start, i))
                        start = i + 1
                    elif i > start and "s" in (t.kind, self.tokens[i - 1].kind):
                        break
                    i = self.close.get(i, i) + 1
                else:
                    if sub or end > start:
                        done.add(p + 1)
                        todo.extend(reversed(sub + ([(start, end)] if end > start else [])))
                        continue
            out.append((p, q))
        return out

    def _chains(self) -> Iterator[tuple[int, list[tuple[int, int]]]]:
        """Each joined text, "a" || b || "c", as where it starts and its pieces, from token to token. A lone string is one too."""
        done: set[int] = set()
        for opener in (-1, *sorted(self.close)):
            if opener in done:
                continue
            called = self._name(opener - 1)
            joins = called in ("concat", "concatenate") or self._is(opener, "{") and self._is(opener - 1, "(") and self._name(opener - 2) == "concatitems"
            i, end, pieces, start = opener + 1, self.close.get(opener, len(self.tokens)), [], opener + 1
            first = i
            while i < end:
                t = self.tokens[i]
                if t.kind == "o" and t.text not in ("(", "{", "[", ":"):
                    if i > start:
                        pieces.append((start, i))
                    start = i + 1
                    if t.text != "||" and not (joins and t.text == ","):
                        if pieces:
                            yield first, self._flat(pieces, done)
                        pieces, first = [], i + 1
                elif i > start and "s" in (t.kind, self.tokens[i - 1].kind):
                    yield first, self._flat([*pieces, (start, i)], done)
                    pieces, first, start = [], i, i
                i = self.close.get(i, i) + 1
            if end > start:
                pieces.append((start, end))
            if pieces:
                yield first, self._flat(pieces, done)

    def _joined(self, first: int, pieces: list[tuple[int, int]]) -> None:
        text, places = [], []  # each letter's piece, and its place in that if it is a plain string
        named, opener, (start, _), (_, end) = self._target(first - 1), self.up[first], pieces[0], pieces[-1]

        def add(piece: str, where: list) -> None:
            text.append(piece)
            places.extend(where)
        if named in self.open and self._is(first - 1, "||=", "+="):
            add(";pwd=", [None] * 5)
        for i, j in pieces:
            token = self.tokens[i]
            if token.kind == "s" and j == i + 1:
                add(token.text, [(i, k) for k in range(len(token.text))])
                continue
            add(_VALUE, [(i, j, None)])
            if self._name(j - 1) in self.open:
                add(";pwd=", [None] * 5)
        whole = "".join(text)
        cuts, ends, unclear = _look(whole, self.program[opener])
        if unclear:
            self._blank(start, end)
            return
        for i, j in cuts:
            if _VALUE not in whole[i:j]:
                self.values.add(whole[i:j].strip(" '\"{}"))
            for name in re.findall(r"\^([^^]+)\^", whole[i:j]):  # Eval Insert("PWD=^p^")
                self.tainted.update(_plain(n) for n in re.findall(r"[^\W\d][\w. ]*", name))
            for place in filter(None, places[i:j]):
                if len(place) == 2:
                    self.cuts.setdefault(place[0], set()).add(place[1])
                else:
                    self._blank(*place[:2])
        if ends and named:
            self.open.add(named)
        elif whole.endswith("=") and ends and opener >= 0 and self.tokens[end - 1].kind == "s":  # If(test, "PWD=", ...): what comes behind it can't be told
            raise _Unclear
        if cuts or ends or any(self._name(j - 1) in self.holds for _, j in pieces):
            if named:
                self.holds.add(named)
            self._passed(opener)
        if self.program[opener] and re.fullmatch(r"(?i)\s*(?:/|--?)p(?:ass\w*|wd?)?\s*", whole) and self._is(end, ","):
            self._blank(end + 1, self.ends[end + 1])

    def _passed(self, opener: int) -> None:
        """Something secret goes into this call. One around it that builds a text, or the script's own, may get the rest of it beside."""
        call = self.call[opener]
        for i in (self.builds[opener], call if self._name(call - 1) in self.functions else -1):
            if i >= 0:
                self._blank(i + 1, self.close[i])

    def _named(self, i: int) -> None:
        """What a name says about the values beside it."""
        name, after, opener = self.tokens[i].text, i + 1, self.up[i]
        strong = name in self.tainted or _is_key(name)
        if not strong and not _weak(name):
            return
        if self._is(after, "["):
            after = self.close[after] + 1
        if self._is(after, *_SETS) or self._is(after, "<<") and (strong or self._name(after + 1) not in _COL_MSGS | _CODES):
            self._blank(after + 1, self.ends[after + 1], not strong)
        if not strong:
            return
        if self._is(after, "("):
            self._blank(after + 1, self.close[after])
        elif self._is(i - 1, *_SETS) and (self._is(after, "<<", ";", ",", ")", "}", "]") or after == len(self.tokens)):  # typed = password << Get Text
            if target := self._target(i - 1):
                self.tainted.add(target)
        elif self._name(opener - 1) == "if" and self._is(opener - 2, *_SETS) and self._is(i - 1, ",") and self._is(after, "<<", ",", ")"):
            if target := self._target(opener - 2):
                self.tainted.add(target)
        if self._is(opener, "{"):
            if self._is(self.close[opener] + 1, *_SETS):  # {user, password} = {"me", "..."}
                self._blank(self.close[opener] + 2, self.ends[self.close[opener] + 2])
            if self._is(opener - 1, "(") and self._name(opener - 2) in ("function", "method"):
                function = self._target(opener - 3)
                if not function:
                    raise _Unclear
                self.taken.add(function)
        self._passed(opener)

    def _compared(self, i: int) -> None:
        """Trim(password) == "..." says what it is."""
        start, end = i - 1, i + 1
        if self._is(start, ")", "]"):
            start = self.opened[start] - 1
        while end < len(self.tokens) and not self._is(end, ";", ",", ")", "}", "]", "&", "|"):
            end = self.close.get(end, end) + 1
        self._spend(end - start)
        names = [self._name(k) for k in range(max(start, 0), end)]
        strong = any(n in self.tainted or _is_key(n) for n in names)
        if strong or any(re.search(r"pw\d*$", n) for n in names):
            self._blank(max(start, 0), end, not strong)

    def _keyed(self, i: int) -> None:
        """A string that is a key: {"password", "..."}, ["password" => "..."] or x["password"] = "..." """
        text, around = self.tokens[i].text, self.up[i]
        call = self.call[around]
        if call > 0 and (self.tokens[call - 1].kind in "ns" and _plain(self.tokens[call - 1].text) in _CODES or self._name(call - 1) == "setproperty" and self.tokens[call + 1].kind == "s" and _plain(self.tokens[call + 1].text) in _CODES):
            return
        m = re.fullmatch(rf"(?i)[\w .$@%^<{{(\[-]*(?:({_KEY})|(?<![a-z])(pw|pass)(?![a-z]))[\w$@%^>}})\]-]*[\s:=]*", text) if len(text) < 80 else None
        if not m or (m[2] or "").lower() == "pass" and (around in self.results if self.signs else self.fails):
            return  # "Pass" is a result too, in a script with a "Fail": beside it, or anywhere if no user or server is named
        after = i + 2 if self._is(i + 1, "]") and self._is(i + 2, *_SETS) else i + 1
        if m[1] and self._name(call - 1) == "associativearray":
            self._blank(call + 1, self.close[call])
        elif self._is(after, "=>", ":", "=", "||=") or (m[1] or m[2] and self._is(around, "(") and (self._name(around - 1) in _KEY_CALLS or m[2].lower() == "pw" and not text.isalnum())) and self._is(after, ",") and self._is(i - 1, "(", "{", "[", ","):
            end = self.ends[after + 1]
            self._blank(after + 1, end, not m[1] or self._is(around, "(") and end > after + 2)

    def cleaned(self) -> str:
        chains = list(self._chains())
        rounds: list[list[int]] = []
        while (now := [len(s) for s in (self.tainted, self.open, self.holds, self.taken)]) not in rounds[-1:]:
            rounds.append(now)
            if len(rounds) > 20:
                raise _Unclear
            for chain in chains:
                self._joined(*chain)
            for i, t in enumerate(self.tokens):
                if t.kind == "n":
                    self._named(i)
                    if t.text in self.taken and self._is(i + 1, "("):
                        self._blank(i + 2, self.close[i + 1])
                elif t.kind == "s":
                    self._keyed(i)
                elif t.text in _SAME:
                    self._compared(i)
        self._across(chains)
        return self._written()

    def _across(self, chains: list) -> None:
        """A word for a password that only shows when strings from different places are put side by side: nobody can say what belongs to it."""
        def count(text: str) -> int:
            return len(re.findall(rf"(?:{'|'.join(_WORDS)})=", re.sub(r"[^\w=]+|_", "", text).lower()))
        if count("".join(t.text for t in self.tokens if t.kind == "s")) > sum(count("".join(self.tokens[i].text for i, j in pieces if self.tokens[i].kind == "s" and j == i + 1)) for _, pieces in chains):
            raise _Unclear

    def _written(self) -> str:
        values = {v for v in (*self.values, *(self.tokens[i].text.strip() for i in self.gone)) if len(v) > 5 and re.search(r"\d", v) and re.search(r"[^\W\d]", v)}
        if len(values) > 200:
            raise _Unclear
        again = re.compile("|".join(map(re.escape, sorted(values, key=len, reverse=True)))) if values else None
        cuts = []
        for i, t in enumerate(self.tokens):
            cut = self.cuts.get(i, ())
            if t.kind in "sd" and t.text.strip() and (i in self.gone or again and again.search("".join(_VALUE if k in cut else c for k, c in enumerate(t.text)))):
                cuts.append((t.start, t.end, f'"{GONE}"'))
            elif cut:
                cuts += self._pieces(t, sorted(cut))
        runs: list[list[_Token]] = []  # comments with nothing but space between them are one text to a person
        for c in self.comments:
            if runs and not self.script[runs[-1][-1].end:c.start].strip():
                runs[-1].append(c)
            else:
                runs.append([c])
        for run in runs:
            said = "\n".join(c.text for c in run)
            words = {_plain(w) for w in re.findall(r"[^\W\d]\w*", said)}
            if _SAYS.search(said) or any(w in _squeezed(said) for w in _WORDS) or words & (self.tainted | {"pw", "pass"}) or _look(said, True)[0] or again and again.search(said):
                cuts.append((run[0].start, run[-1].end, f"/* {GONE} */"))
        out, last = [], 0
        for start, end, instead in sorted(cuts):
            out += self.script[last:start], instead
            last = end
        return "".join(out) + self.script[last:]

    def _pieces(self, t: _Token, letters: list[int]) -> Iterator[tuple[int, int, str]]:
        first = t.end - (3 if self.script.startswith('"\\[', t.start) else 1) - len(t.text)
        start = last = letters[0]
        for k in [*letters[1:], -1]:
            if k != last + 1:
                yield (t.places[start], t.places[last + 1], GONE) if t.places else (first + start, first + last + 1, GONE)
                start = k
            last = k
