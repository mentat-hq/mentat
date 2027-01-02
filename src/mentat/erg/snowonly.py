"""Whether a query for Snowflake is one SELECT and nothing else, before it goes out, and its inputs (inputs.py) beside it.

What readonly.py is for SQL Server. Snowflake takes one statement at a time, but `->>` chains several, a WITH can hold a procedure, and a function
can send mail or start something that costs money. So functions pass only if they are listed here. Where it isn't sure how the server takes the
text apart, such as // or a comment in a comment, the query is refused. The other two checks are the server's own: the session has the one role
that was asked for (snowdriver.py), and `Table.writes` says when that role could change something."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping

from .inputs import long, places, typed
from .readonly import _ODD, ReadError

_PIECE = re.compile(r"""(?sa)(?P<text>'(?:[^'\\]|''|\\.)*+'|\$\$.*?\$\$)|(?P<name>"(?:[^"]|"")*+")|(?P<space>\s+|--[^\n]*|/\*(?:(?!/\*|\*/).)*+\*/)"""
                    r"""|(?P<word>[A-Za-z_$][\w$]*|@[A-Za-z_]\w*)|(?P<number>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?![\w$]|\.[A-Za-z_$])|(?P<mark>->>|::|=>|//|.)""")
_MARKS = {"->>": "chains one more statement. Take one query at a time", ";": "ends the query. Take one query at a time", "//": "isn't clear here. Write -- before a comment",
          "?": "stands for an input. Write @name instead", "@": "reads a file of Snowflake's. mentat reads tables only", "'": "opens a text that isn't closed", '"': "opens a name that isn't closed",
          "\\": "isn't clear here. Take it out"}
_CHANGES = set("""into insert update delete merge truncate drop create alter grant revoke set unset call execute copy procedure function begin commit rollback
    undrop remove nextval match_recognize""".split())
# Reserved words of Snowflake that a parenthesis may follow; unquoted functions cannot share these names. Non-reserved ones go in _PLACED below
_LANGUAGE = set("""all and any as between by distinct else exists from group having ilike in intersect like minus not on or qualify rlike sample select some
    table tablesample then union values where with""".split())
_TABLES = {"flatten", "generator", "split_to_table", "strtok_split_to_table"}
_PLACED = {  # non-reserved words: (regex on up to 3 words before with V for value/table end, regex on words inside)
    "sets": (r"(?:^| )grouping$", ""), "over": (r"(?:\)|nulls|from V)$", ""), "case": (r"(?<!from)(?<!join)(?<!lateral)$", ""), "when": (r"(?:V|\)|case)$", ""),
    "exclude": (r"(?:^|(?:select|,|\.|distinct|all|\(|top V) )\*$", ""), "rename": (r"(?:^|(?:select|,|\.|distinct|all|\(|top V) )\*$|\* ilike V$|exclude V$|\)$", ""),
    "at": (r"(?:V|\))$", r"^\S+ =>"), "before": (r"(?:V|\))$", r"^\S+ =>"), "except": (r"(?:V|\)|by all)$", r"^(?:select|\()"), "lateral": (r"(?:,|join)$", r"^(?:select|with|\()"),
    "join": (r"(?:V|\)|inner|outer|left|right|full|cross|natural|asof)$", r"^(?!')"), "pivot": (r"(?:V|\))$", r"\bfor\b"), "unpivot": (r"(?:V|\))$", r"\bfor\b"),
    "match_condition": (r"(?:V|\))$", r"[<>]"), "using": (r"(?:V|\))$", r"^(?!')"), "cube": (r"(?:by|,|\()$", ""), "rollup": (r"(?:by|,|\()$", "")}
_NO_VAL = _LANGUAGE | _PLACED.keys() | set("""inner is top limit offset order partition grouping nulls outer full cross natural asof regexp escape prior interval for fetch connect start
    respect ignore""".split())
_TYPES = set("""binary char character datetime dec decimal nchar number numeric nvarchar nvarchar2 string text time timestamp timestamp_ltz timestamp_ntz timestamp_tz timestampltz timestampntz timestamptz varbinary varchar""".split())
# Functions that come with Snowflake and only compute. Nobody can make another one of the same name
_READS = set("""any_value approx_count_distinct approx_percentile approx_top_k avg bitand_agg bitor_agg bitxor_agg booland_agg boolor_agg boolxor_agg corr count count_if covar_pop covar_samp
    grouping grouping_id hash_agg hll kurtosis listagg max max_by median min min_by minhash mode percentile_cont percentile_disc skew stddev stddev_pop stddev_samp sum var_pop var_samp
    variance variance_pop variance_samp regr_avgx regr_avgy regr_count regr_intercept regr_r2 regr_slope regr_sxx regr_sxy regr_syy
    conditional_change_event conditional_true_event cume_dist dense_rank first_value lag last_value lead nth_value ntile percent_rank rank ratio_to_report row_number
    cast try_cast to_binary to_boolean to_char to_varchar to_date to_decimal to_number to_numeric to_double to_time to_timestamp to_timestamp_ltz to_timestamp_ntz to_timestamp_tz
    try_to_binary try_to_boolean try_to_date try_to_decimal try_to_number try_to_numeric try_to_double try_to_time try_to_timestamp try_to_timestamp_ltz try_to_timestamp_ntz try_to_timestamp_tz
    booland boolnot boolor boolxor coalesce decode equal_null greatest greatest_ignore_nulls iff ifnull is_null_value least least_ignore_nulls nullif nullifzero nvl nvl2 zeroifnull
    abs acos acosh asin asinh atan atan2 atanh cbrt ceil cos cosh cot degrees div0 div0null exp factorial floor haversine ln log mod pi pow power radians round sign sin sinh sqrt square tan tanh
    trunc width_bucket bitand bitnot bitor bitshiftleft bitshiftright bitxor normal random randstr uniform zipf seq1 seq2 seq4 seq8
    add_months convert_timezone current_date current_time current_timestamp date date_from_parts date_part date_trunc dateadd datediff datefromparts day dayname dayofmonth dayofweek
    dayofweekiso dayofyear extract getdate hour last_day localtime localtimestamp minute month monthname months_between time next_day previous_day quarter second sysdate time_from_parts
    time_slice timeadd timediff timefromparts timestamp_from_parts timestamp_ltz_from_parts timestamp_ntz_from_parts timestamp_tz_from_parts timestampadd timestampdiff week weekiso
    weekofyear year yearofweek yearofweekiso
    ascii char base64_decode_string base64_encode bit_length charindex chr collate concat concat_ws contains editdistance endswith hash hex_decode_string hex_encode initcap
    jarowinkler_similarity left len length lower lpad ltrim md5 md5_hex octet_length parse_ip position regexp_count regexp_instr regexp_like regexp_replace regexp_substr regexp_substr_all repeat
    replace reverse right rpad rtrim rtrimmed_length sha1 sha2 soundex space split split_part startswith strtok strtok_to_array substr substring translate trim unicode upper uuid_string
    array_agg array_append array_flatten array_cat array_compact array_construct array_contains array_distinct array_intersection array_max array_min array_position array_size array_slice
    array_sort array_to_string array_unique_agg arrays_overlap as_char as_varchar as_date as_double as_integer as_number as_real as_boolean check_json get get_ignore_case get_path is_array is_boolean is_char is_date
    is_decimal is_double is_integer is_object is_real is_varchar object_agg object_construct object_construct_keep_null object_keys parse_json strip_null_value to_array to_json to_object
    to_variant try_parse_json typeof
    current_account current_account_name current_database current_role current_schema current_user current_version current_warehouse""".split())


def pieces(sql: str) -> list[tuple[int, int, str]]:
    """The query's words and marks, without comments, and where each begins and ends. A sign stays for each text and number, and a name in quotes keeps them."""
    if _ODD.search(sql) or re.search(r"\r(?!\n)", sql):
        raise ReadError("The query holds an invisible character that mentat can't read. Type it again instead of pasting it.")
    found = []
    for m in _PIECE.finditer(sql):
        if m["space"]:
            continue
        if m["mark"] and sql.startswith("/*", m.start()):
            raise ReadError("A comment in the query isn't closed, or holds another one.")
        if m["mark"] and (why := _MARKS.get(m[0])):
            raise ReadError(f"{m[0]} {why}.")
        if m["mark"] and re.match(r"[\w$]|[^\x00-\x7f]", m[0]) or m["word"] and ("$$" in m[0] or re.match(r"\$\d+\D", m[0])):
            raise ReadError(f"mentat can't tell what {m[0]} does in the query. Put a name like that in \"quotes\".")
        found.append((m.start(), m.end(), "'" if m["text"] or m["number"] else m[0].lower()))
    return found


def one(sql: str) -> tuple[str, list[tuple[int, int, str]]]:
    """The query, if it is one SELECT and nothing else, and its pieces."""
    sql = sql.strip().rstrip("; \t\r\n")
    found = pieces(sql)
    words = [word for *_, word in found]
    if next((w for w in words if w != "("), "") not in ("select", "with"):
        raise ReadError("mentat only reads: the query has to start with SELECT or WITH.")

    def stage(i: int) -> bool:
        """Whether this piece is a text that could name a file"""
        return i < len(words) and words[i] == "'" and bool(re.search(r"[@\\]", sql[slice(*found[i][:2])]))

    opened, opener, vparens, ctx, braces, squares = [], {}, set(), [], 0, 0  # open parens, where each began, those of VALUES, what each word stands in, and how deep in { and [
    frames = [["", False, False, False]]  # for each open paren: its kind (from, arg or neither), and whether GROUP BY, CASE and a clause after FROM came in it
    for i, word in enumerate(words):
        before, after = words[i - 1] if i else "", words[i + 1] if i + 1 < len(words) else ""
        if word in _CHANGES or word == '"nextval"':
            raise ReadError(f"mentat only reads, and {word.upper()} can do more than that. Take it out, or put a column's name like that in \"quotes\", in capitals.")
        squares += (word == "[") - (word == "]")
        if word in ("{", "}"):
            braces += 1 if word == "{" else -1
        elif word == ":" and after and not (braces > 0 and before == "'"):  # v:name is a part of v, {'a': 1} an object. Any other : is a place for an input
            part = before in (")", "]") or bool(re.match(r'[a-z_$"]', before)) and (before not in _NO_VAL - {"at", "before"} or i >= 2 and words[i - 2] in (":", "."))
            if after == "'" and sql[found[i + 1][0]] not in "'$" or re.match(r'[a-z_$"]', after) and not part:
                raise ReadError(f": {_MARKS['?']}.")
        compares = i >= 2 and words[i - 1] == "distinct" and words[i - 2] in ("is", "not") or i >= 3 and words[i - 2] == "distinct" and words[i - 3] in ("is", "not")  # IS DISTINCT FROM
        table = before == "from" and frames[-1][0] != "arg" and not compares or before in ("join", "lateral") or frames[-1][0] == "from" and before in (",", "(")
        if table and stage(i):  # a file in a text: FROM '@stage/file'
            raise ReadError(f"@ {_MARKS['@']}.")
        if word == "from" and frames[-1][0] != "arg" and before not in (".", ":") and not compares:
            frames[-1][0], frames[-1][3] = "from", False
        elif word == "select" and (before in ("", "(", "union", "all", "distinct", "intersect", "except", "minus", ")", "name") or frames[-1][0] == "arg"):
            frames[-1][0] = ""
        if word == "by" and before == "group":
            frames[-1][1] = True
        elif word in ("having", "qualify", "order", "union", "intersect", "except", "minus", "select"):
            frames[-1][1] = False
        frames[-1][2] = frames[-1][2] or word == "case"
        frames[-1][3] = frames[-1][3] or word in ("where", "having", "qualify", "limit", "offset", "fetch", "by")
        ctx.append((frames[-1][1] and squares <= 0, frames[-1][2], squares <= 0 and table and (before == "join" or not frames[-1][3])))
        if word == "(":
            opened.append(i)
            is_val = before == "values" or before == "," and i >= 2 and words[i - 2] == ")" and opener[i - 2] in vparens
            if is_val:
                vparens.add(i)
            kind = "from" if table and not is_val and before != "table" else "arg" if re.match(r'[a-z_$"]', before) and before not in _LANGUAGE and before not in _PLACED else ""
            frames.append([kind, before == "sets", False, False])
            if before == "table" and stage(i + 1):
                raise ReadError(f"@ {_MARKS['@']}.")
            if before == "table" and not (after in _TABLES and words[i + 2:i + 3] == ["("] or after == "'" and sql[found[i + 1][0]] in "'$" and words[i + 2:i + 3] == [")"]):
                raise ReadError(f"mentat only reads, and it doesn't know the function {after.upper()}. Take it out of the query.")
        elif word == ")":
            if not opened:
                raise ReadError("A parenthesis in the query closes nothing.")
            opener[i] = opened.pop()
            frames.pop()
    if opened:
        raise ReadError("A parenthesis in the query isn't closed.")
    ends = {start: end for end, start in opener.items()}
    for i, word in enumerate(words[:-1]):
        if words[i + 1] != "(" or not re.match(r'[a-z_$"]', word):
            continue
        before, (in_group, in_case, in_from) = words[i - 1] if i else "", ctx[i]
        # A type as in a::number(9, 2), or a name that only gives columns theirs: AS t (a, b), (...) t (a, b), WITH t (a, b) AS (...)
        named = word in _TYPES and before == "::" or before in ("as", "sample", "tablesample", ")") or words[ends[i + 1] + 1:ends[i + 1] + 3] == ["as", "("]
        tfunc = word in _TABLES and (before in ("from", "join", ",", "lateral") or words[i - 2:i] == ["table", "("])
        placed = word in _PLACED and (word == "case" or words[max(0, i - 2)] != "top") and {"case": word != "case" or "when" in words[ends[i + 1]:], "when": in_case, "cube": in_group, "rollup": in_group, "lateral": in_from}.get(word, True)
        if placed:
            pre = " ".join("V" if w in ("'", "]") or re.match(r'[a-z_$"@]', w) and (w not in _NO_VAL or j and words[j - 1] in (".", ":")) else w for j, w in enumerate(words[max(0, i - 3):i], max(0, i - 3)))
            placed = bool(re.search(_PLACED[word][0], pre) and re.search(_PLACED[word][1], " ".join(words[i + 2:ends[i + 1]])))
        if before in (".", "!", ":") or not (word in _LANGUAGE or word in _READS or tfunc or placed or named):
            raise ReadError(f"mentat only reads, and it doesn't know the function {word.upper()}. Take it out of the query.")
    return sql, found


def databases(sql: str, found: list[tuple[int, int, str]]) -> set[str]:
    """Every name that could be a database: the first of three, as in FAB.PUBLIC.LOTS, or of two with .. between. It can also be the schema of a column, as in
    PUBLIC.LOTS.NM. `sql` and `found` come from one(). Without quotes a name is in capitals, as Snowflake reads it."""
    named, words = set(), [word for *_, word in found]
    for i, word in enumerate(words):
        if words[i:i + 3] == ["table", "(", "'"]:  # a table's name as a text
            named.add(sql[slice(*found[i + 2][:2])])
        elif re.match(r'[a-z_$"]', word) and words[i + 1:i + 2] == ["."] and (not i or words[i - 1] not in (".", ":")) and "." in words[i + 2:i + 4]:
            name = sql[slice(*found[i][:2])]
            named.add(name[1:-1].replace('""', '"') if name[0] == '"' else name.upper())
    return named


def bind(sql: str, inputs: Mapping | None = None) -> tuple[str, list[tuple[str, str]]]:
    """The query with a ? for each value, and the values in their order, each with its type and as text. The rules for inputs are those of SQL Server.
    A long list is one text, which Snowflake takes apart."""
    (sql, found), out, values, at = one(sql), [], [], 0
    spots = list(places(sql, found, inputs))
    far = long({name: value for _, _, name, value in spots})
    for start, end, name, value in spots:
        if name in far:
            values += [("varchar", json.dumps(value, ensure_ascii=False))]
            out += [sql[at:start], "SELECT VALUE::VARCHAR FROM TABLE(FLATTEN(PARSE_JSON(?)))"]
            at = end
            continue
        every = [typed(name, v) for v in (value if isinstance(value, (list, tuple)) else [value])]
        values += [(re.match(r"[a-z]+", kind)[0], text) for kind, text in every]
        out += [sql[at:start], ", ".join("?" * len(every))]
        at = end
    return "".join([*out, sql[at:]]), values
