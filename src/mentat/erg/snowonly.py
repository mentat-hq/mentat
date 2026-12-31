"""Whether a query for Snowflake is one SELECT and nothing else, before it goes out, and its inputs (inputs.py) beside it.

What readonly.py is for SQL Server. Snowflake takes one statement at a time, but `->>` chains several, a WITH can hold a procedure, and a function
can send mail or start something that costs money. So functions pass only if they are listed here. Where it isn't sure how the server takes the
text apart, such as // or a comment in a comment, the query is refused. The other two checks are the server's own: the session has the one role
that was asked for (snowdriver.py), and `Table.writes` says when that role could change something."""
from __future__ import annotations

import re
from collections.abc import Mapping

from .inputs import places, typed
from .readonly import _ODD, ReadError

_PIECE = re.compile(r"""(?sa)(?P<text>'(?:[^'\\]|''|\\.)*+'|\$\$.*?\$\$)|(?P<name>"(?:[^"]|"")*+")|(?P<space>\s+|--[^\n]*|/\*(?:(?!/\*|\*/).)*+\*/)"""
                    r"""|(?P<word>[A-Za-z_$][\w$]*|@[A-Za-z_]\w*)|(?P<number>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(?![\w$])|(?P<mark>->>|::|=>|//|.)""")
_MARKS = {"->>": "chains one more statement. Take one query at a time", ";": "ends the query. Take one query at a time", "//": "isn't clear here. Write -- before a comment",
          "?": "stands for an input. Write @name instead", "@": "reads a file of Snowflake's. mentat reads tables only", "'": "opens a text that isn't closed", '"': "opens a name that isn't closed",
          "\\": "isn't clear here. Take it out"}
_CHANGES = set("""into insert update delete merge truncate drop create alter grant revoke set unset call execute copy procedure function begin commit rollback
    undrop remove nextval match_recognize""".split())
# Words of the language that a parenthesis may follow. Not those that never have one, such as FIRST: somebody could have made a function of that name
_LANGUAGE = set("""all and any as at before between by case cube distinct else except exclude exists from group having ilike in inner intersect
    is join lateral left like limit match_condition minus not offset on or order over partition pivot qualify rename replace right rlike rollup sample
    select sets some table tablesample then top union unpivot using values when where with""".split())
_TYPES = set("""binary char character datetime decimal nchar number numeric nvarchar string text time timestamp timestamp_ltz timestamp_ntz timestamp_tz varbinary varchar""".split())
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
    jarowinkler_similarity len length lower lpad ltrim md5 md5_hex octet_length parse_ip position regexp_count regexp_instr regexp_like regexp_replace regexp_substr regexp_substr_all repeat
    reverse rpad rtrim rtrimmed_length sha1 sha2 soundex space split split_part startswith strtok strtok_to_array substr substring translate trim unicode upper uuid_string
    array_agg array_append array_flatten array_cat array_compact array_construct array_contains array_distinct array_intersection array_max array_min array_position array_size array_slice
    array_sort array_to_string array_unique_agg arrays_overlap as_char as_varchar as_date as_double as_integer as_number as_real as_boolean check_json get get_ignore_case get_path is_array is_boolean is_char is_date
    is_decimal is_double is_integer is_object is_real is_varchar object_agg object_construct object_construct_keep_null object_keys parse_json strip_null_value to_array to_json to_object
    to_variant try_parse_json typeof
    flatten generator split_to_table strtok_split_to_table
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
        if m["mark"] and re.match(r"[\w$]|[^\x00-\x7f]", m[0]) or m["word"] and "$$" in m[0]:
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
    opened, opener, clause = [], {}, [""]  # where each parenthesis was opened that closes at a place, and in each open one whether tables are named there
    for i, word in enumerate(words):
        if word in _CHANGES or word == '"nextval"':
            raise ReadError(f"mentat only reads, and {word.upper()} can do more than that. Take it out, or put a column's name like that in \"quotes\", in capitals.")
        table = clause[-1] == "from" and words[i - 1] in ("from", "join", ",", "(")
        if table and word == "'" and re.search(r"[@\\]", sql[slice(*found[i][:2])]):  # a file in a text: FROM '@stage/file'
            raise ReadError(f"@ {_MARKS['@']}.")
        if word in ("select", "from", "where", "group", "order", "having", "qualify", "union", "limit"):
            clause[-1] = word
        if word == "(":
            opened.append(i)
            clause.append("from" if table else "")
        elif word == ")":
            if not opened:
                raise ReadError("A parenthesis in the query closes nothing.")
            opener[i] = opened.pop()
            clause.pop()
    if opened:
        raise ReadError("A parenthesis in the query isn't closed.")
    ends = {start: end for end, start in opener.items()}
    for i, word in enumerate(words[:-1]):
        if words[i + 1] != "(" or not re.match(r'[a-z_$"]', word):
            continue
        before = words[i - 1] if i else ""
        named = word in _TYPES and before == "::" or before in ("as", "sample", "tablesample") or before == ")" and words[opener[i - 1] - 1] != "top"  # AS t (a, b), and (SELECT ...) t (a, b)
        named = named or words[ends[i + 1] + 1:ends[i + 1] + 3] == ["as", "("]  # WITH t (a, b) AS (SELECT ...)
        if before in (".", "!", ":") or word not in _LANGUAGE and word not in _READS and not named:
            raise ReadError(f"mentat only reads, and it doesn't know the function {word.upper()}. Take it out of the query.")
    return sql, found


def bind(sql: str, inputs: Mapping | None = None) -> tuple[str, list[tuple[str, str]]]:
    """The query with a ? for each value, and the values in their order, each with its type and as text. The rules for inputs are those of SQL Server."""
    (sql, found), out, values, at = one(sql), [], [], 0
    for start, end, name, value in places(sql, found, inputs):
        every = [typed(name, v) for v in (value if isinstance(value, (list, tuple)) else [value])]
        values += [(re.match(r"[a-z]+", kind)[0], text) for kind, text in every]
        out += [sql[at:start], ", ".join("?" * len(every))]
        at = end
    return "".join([*out, sql[at:]]), values
