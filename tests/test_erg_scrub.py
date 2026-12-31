"""JMP scripts lose their passwords before anybody sees them, and nothing else (src/mentat/erg/scrub.py)."""
import time

import pytest

from mentat.erg.scrub import GONE, clean, clean_value

P = "Hunter2x"  # the password of every script here

TWELVE = {  # the ways in the plan for converting scripts
    "PWD=": f'Open Database("DSN=fab;UID=qc;PWD={P};DATABASE=lots", "SELECT lot FROM t", "Lots")',
    "Password=": f'dbc = Create Database Connection("Server=sql01;User ID=qc;Password={P}");',
    "lower case": f'open database("dsn=fab;uid=qc;pwd={P}")',
    "joined from pieces": f'Open Database("DSN=fab;UID=qc;P" || "W" || "D=" || "{P[:4]}" || "{P[4:]}" || ";DATABASE=lots")',
    "in a variable": f'p = "{P}"; Open Database("DSN=fab;PWD=" || p || ";UID=qc")',
    "in a comment": f'// 8" wafers, password is {P}\nx = 1;',
    "in Execute SQL": f'Execute SQL(dbc, "ALTER LOGIN qc WITH PASSWORD = \'{P}\', CHECK_POLICY = OFF")',
    "in a table's stored connection": f'New Script("Source", Open Database("DRIVER=SQL Server;SERVER=sql01;PWD={{{P};a}};UID=qc", "SELECT 1", "T"))',
    "as an argument": f'Open Database(Data Source("fab"), Username("qc"), Password(/* production */ "{P}"))',
    "in a list of names": f'c = ["user" => "qc", "password" => "{P}"]; d = {{"pwd", "{P}"}}; c["password"] = "{P}";',
    "through a function": f'connect = Function({{u, w}}, {{x}}, Open Database("DSN=fab;UID=" || u || ";PWD=" || w)); connect("qc", "{P}");',
    "in an address": f'New HTTP Request(URL("https://me@corp.example:{P}@api.example/v1?a=1"))',
}
MORE = [
    f'// 8" wafer\nPassword("{P}")', f'/* 8" */ pwd = "{P}";', f'"DSN=x;PWD=\\!"a;{P}\\!";UID=q"', f'"\\[{{"password": "{P}"}}]\\"',
    f'Headers({{"X-API-Key: {P}", "Authorization: Basic {P}"}})', f'"Authorization" => "Basic {P}"', f'h = {{"Authorization", "Bearer {P}"}};',
    f'passphrase = "{P}"', f'"SERVER=a;api_key={P}"', f'my pw = "{P}"', f'"password"n = "{P}"', f'Name("Pass Word") = "{P}"', f'::pwd = "{P}"', f'here:db_password = "{P}"',
    f'q = "{P}"; p = q; Connect("pwd=" || p)', f'{{u, p}} = {{"qc", "{P}"}}; x = "PWD=" || p;', f'c = {{"qc", "{P}"}}; x = "UID=" || c[1] || ";PWD=" || c[2];',
    f't = "DSN=a;PWD="; t ||= "{P}"; Open Database(t)', f't = "DSN=a;PWD="; u = t || "{P}" || ";UID=q";', f't = "PWD="; Insert Into(t, "{P}");',
    f't = "UID=q;PWD=XX;"; Open Database(Substitute(t, "XX", "{P}"))', f'Substitute("UID=q;PWD=XX;", "XX", "{P}")', f'p = "{P}"; Eval Insert("DSN=a;PWD=^p^;")',
    f'Concat("DSN=a;PWD=", "{P}")', f'Concat Items({{"DSN=a", "PWD=", "{P}"}}, "")', f'"PWD=" || Char To Blob("{P}", "base64")', f'"PW\\!U0044={P}"',
    f'k = "PW"; v = "D={P}"; Open Database(k || v)', f'Run Program(Executable("sqlcmd"), Options({{"-U", "qc", "-P", "{P}"}}))', f'Run Program(Executable("sqlcmd"), Options("-U qc -P {P}"))',
    f'Text Box("the password is {P}")', f'dlg:pwd box << Set Text("{P}")', f'If(p == "{P}", 1); x = "PWD=" || p', f'If("{P}" == pwd, 1)', f'"IDENTIFIED BY {P}"',
    f'// ask IT for the password\n// it was {P}\nx = 1', f'pwd = "{P}"; // not {P} any more', f'x = "{P}"; pwd = "{P}"', f'"mssql://qc:" || "{P}" || "@sql01/F"', f'p = "{P}"; "mssql://qc:" || p || "@sql01/F"',
    f'/* a /* b */ 8" */ Password("{P}")', f'Password("{P}', f'Password("{P}"))', f'New Custom Function("a", "b", Function({{pwd}}, 1)); a:b("{P}")',
    f'pwd = If(prod, "{P}", "x")', f'pwd[1] = "{P}"', f'f = Function({{a, b}}, Open Database(a || b)); f("DSN=x;PWD=", "{P}")', f'"UID=qc;pw={P}"', f'"PWD=it\'s {P};UID=q"',
    f'f = Function({{}}, "{P}"); x = "PWD=" || f();', f'p = Trim("{P}"); Open Database("PWD=" || Trim(p))', f'"DSN=a;" || "PWD=" || (x = "{P}")', f'Password("a", "{P}")', f'"token": "{P}"',
    f'For Each({{p}}, {{"a", "{P}"}}, Open Database("PWD=" || p))', f'Eval(Substitute(Name Expr(Open Database("PWD=_P_")), Expr(_P_), "{P}"))', f'c["p"] = "{P}"; "PWD=" || c["p"]',
    f'New Table Variable("pwd", "{P}")', f'Set Environment Variable("PGPASSWORD", "{P}")', f'Header("X-API-Key", "{P}")', f'aa << Insert("password", "{P}")', f'f("pwd", 12345); x = "{P}"; pwd = x',
    f'Open Database("DSN=x", "SELECT * FROM OPENROWSET(\'SQLNCLI\', \'Server=s;Uid=q;Pwd={P};\', \'SELECT 1\')")', f't = "DSN=a;PWD="; Concat To(t, "{P}")',
    f'Run Program(Executable("plink -ssh qc@h -pw {P} ls"))', f'If(Trim(pwd) == "{P}", 1)', f'Match(password, "{P}", 1, 0)', f'entered = pwd box << Get Text; If(entered == "{P}", 1)',
    f'Associative Array({{"user", "password"}}, {{"qc", "{P}"}})', f'x = "PWD"; y = "="; Open Database("DSN=a;" || x || y || "{P}")', f'x = "user: qc pw: {P}"', f'/* pass {P} */ x',
    f'If(pw == "{P}", 1)', f'pw = tb << Get Text; If(pw != "{P}", Throw("no"))', f'If(pwd == ("{P}"), 1)', f'pwd == "{P[:4]}" || "{P[4:]}"', f'ok = "{P}"; If(pwd == ok, 1)', f'Equal(pwd, "{P}")',
    f'Print("Your password is " || x); x = "{P}"', f'Substitute(t, "%password%", "{P}")', f't = If(a, "DSN=p;PWD=", "PWD="); x = t || "{P}"', f'aa << Insert("pw", "{P}")',
    f'Headers({{"Ocp-Apim-Subscription-Key: {P}"}})', f'URL("https://a.example/b?x=1&sig={P}")', "pwd ==", "pwd =", "== pwd", "pwd[", '"pwd"', '"pwd",',
]
SAME = [
    'If(type == "PWR", 1500, 2500)', 'cols = {"PW", "Period", "Duty"}', 'If(Contains(n, "Token"), 1); dt = Open("lots.jmp");', '["Passivation" => "PV"]', 'Text Box("Password"), Text Box(":")',
    'If(pwd == "" & :Site == "Fab1", 1)', 'If(type == "PWD", 1500, 2500)',
    'cols = {"Pass", "Fail"}; Value Colors({"Pass" = 4, "Fail" = 3})', 'pwd = Text Edit Box("", <<Password Style(1)); x = "PWD=" || pwd;', 'If(!Is Empty(pwd), 1); pwd == "";',
    'dt << Select Where(:Status == "Pass"); cols = {"Pass", "Code"}; x = {"API", "Key"};',
    'Bivariate(Y(:Thickness), X(:Temp), Fit Line)', 'If(:Result == "Pass", 1, 0)', ':a + 1 // 8" wafers', '"bypass" || "x"', 'pw = 10 * tau; pass = 0;', 'New Column("Pass Rate", Numeric)',
    'Open Database("DSN=fab;Trusted_Connection=yes", "SELECT token, lot FROM t WHERE t.token = s.token AND lot = \'5\'", "Lots")',
    'w = New Window("Sign in", Text Box("Password:"), p = Text Edit Box("", <<Password Style(1)), Button Box("OK"));', 'Web("https://example.com/a?b=1")', '"\\[raw " text]\\"',
    'p = edit << Get Text; Open Database("DSN=fab;UID=" || u || ";PWD=" || p || ";DATABASE=lots", "SELECT 1", "T");', '/* a */ x = {1, 2}; // b', 'Text Box("Please enter your password")',
]


@pytest.mark.parametrize("script", [*TWELVE.values(), *MORE], ids=[*TWELVE, *map(str, range(len(MORE)))])
def test_no_password_comes_out(script):
    out = clean(script)
    assert out is None or P not in out and P[4:] not in out and P[:4] not in out and clean(out) is not None


@pytest.mark.parametrize("script", SAME)
def test_other_scripts_stay_as_they_are(script):
    assert clean(script) == script


@pytest.mark.parametrize("name", [n for n in TWELVE if n != "in a comment"])
def test_the_twelve_ways_are_followed_and_not_only_refused(name):
    assert GONE in clean(TWELVE[name])


def test_what_stands_beside_a_password_stays():
    assert clean(TWELVE["PWD="]) == f'Open Database("DSN=fab;UID=qc;PWD={GONE};DATABASE=lots", "SELECT lot FROM t", "Lots")'
    assert clean(TWELVE["in a variable"]) == f'p = "{GONE}"; Open Database("DSN=fab;PWD=" || p || ";UID=qc")'
    assert clean(f'x = "DSN=a;UID=q;PWD={P}"; Open Database(x, "SELECT 1")') == f'x = "DSN=a;UID=q;PWD={GONE}"; Open Database(x, "SELECT 1")'
    assert clean(TWELVE["in a comment"]) == f"/* {GONE} */\nx = 1;"
    assert clean(f'"DSN=x;PWD=\\!"a;{P}\\!";UID=\\!"q\\!""') == f'"DSN=x;PWD={GONE};UID=\\!"q\\!""'
    assert clean(f'x = "\\[{{"password": "{P}", "a": "b"}}]\\";') == f'x = "\\[{{"password": {GONE}, "a": "b"}}]\\";'


def test_a_value_under_a_name():
    assert clean_value("private_key", P) == clean_value("My Password", P) == GONE
    assert clean_value("conn", f'8" SERVER=a;PWD={P};UID=q') == f'8" SERVER=a;PWD={GONE};UID=q'
    assert clean_value("note", f"the password is {P}") == GONE and clean_value("note", 'an 8" wafer') == 'an 8" wafer'


@pytest.mark.parametrize("script", ['"' + "\\!N" * 50_000, '"\\[' * 50_000, '"a" ' * 50_000, "\\" * 100_000 + '"', "password " * 30_000, "password(" * 30_000 + ")" * 30_000,
                                    "pwd = " * 30_000, '"pwd=" || ' * 30_000 + '"a"', "a = b; " * 30_000 + 'x = "PWD=" || a', "/*" * 50_000, "ab-" * 40_000 + "pwd",
                                    '{"password", ' * 20_000 + "1" + "}" * 20_000, '"' + "pwd={a " * 30_000 + '"', '"' + "mssql://" * 20_000 + '"', "".join(f"a{i} = a{i + 1}; " for i in range(3000)) + '"PWD=" || a0',
                                    '"' + "-p " * 50_000 + '" || pwd', "pwd " + "f({" * 15_000 + "})" * 15_000, "pwd" + "\n\t " * 50_000 + "1",
                                    'u = "user"; ' + '{"fail"};' * 40_000 + '"pass";' * 40_000, "pw = " * 8000 + "1", "pass=1;x=Concat(" + "a," * 100_000 + "a)", "{" + "pwd, password(1), " * 8000 + "x} = {" + "1, " * 8000 + "1}", '"' + "pwd={a;" * 8000 + '\nx"', '"' + "password" * 8000 + '!"',
                                    "".join(f'pwd = "abc{i}def"; ' for i in range(9000)) + '"' + "x" * 50_000 + '"', "f(" * 20_000 + "pwd" + ") == 1" * 20_000, "pw; " + "f(" * 8000 + "x" + ") == 1" * 8000])
def test_a_long_odd_script_takes_no_time(script):
    start = time.monotonic()
    clean(script)
    assert time.monotonic() - start < 5


def test_passwords_in_a_selects_text_or_comment_go_and_columns_stay():
    secret = f'Open Database("DSN=fab", "SELECT * FROM t WHERE auth = \'Bearer {P}\' AND conn = \'PWD={P}\' -- password is {P}")'
    plain = 'Open Database("DSN=fab", "SELECT token, lot FROM t WHERE t.token = s.token AND note = \'ok\' -- lot filter")'
    out = clean(secret)
    assert (out is None or P not in out) and clean(plain) == plain
    commented = clean(f'"SELECT lot /* token: {P} */ FROM t"')
    assert commented == f'"SELECT lot /* token: {GONE}*/ FROM t"' and clean(f'"SELECT lot -- password is {P}"') == f'"SELECT lot --{GONE}"'


def test_a_wrapped_password_with_a_line_break_goes_and_other_lines_stay():
    secret = rf'Open Database("DSN=fab;PWD={{first\!n{P}}};UID=qc", "SELECT 1")'
    plain = r'Open Database("DSN=fab;UID=qc", "SELECT \'a\!nb\' FROM t")'
    out = clean(secret)
    assert (out is None or P not in out) and clean(plain) == plain


def test_concatenate_and_concat_follow_passwords_like_bars():
    for secret in (f'Open Database(Concatenate("DSN=fab;PWD=pre", "{P}"), "SELECT 1")',
                   f'x = Concat("DSN=fab;PWD=", "pre"); Open Database(x || "{P}", "SELECT 1")'):
        out = clean(secret)
        assert out is None or P not in out
    plain = 'label = Concatenate("Lot ", :lot); title = Concat("Pass", " Rate");'
    assert clean(plain) == plain


def test_split_or_slashed_urls_lose_their_passwords_and_ports_stay():
    for secret in (f'New HTTP Request(URL("https:" || "//qc:{P}@api.example/v1"))',
                   f'New HTTP Request(URL("https://qc:a/{P}@api.example/v1"))',
                   f'Open Database("mssql://ana@corp.example:Qc" || "{P}@sql01.corp.example/Factory", "SELECT 1")',
                   f'a = "mssql://ana@corp.example:Qc"; a ||= "{P}@sql01.corp.example/Factory"; Open Database(a, "SELECT 1")'):
        out = clean(secret)
        assert out is None or P not in out
    assert clean(f'Open Database("mssql://ana@corp.example:Qc@{P}@sql01.corp.example/Factory", "SELECT 1")') == (
        f'Open Database("mssql://ana@corp.example:{GONE}@sql01.corp.example/Factory", "SELECT 1")')
    plain = ('New HTTP Request(URL("https:" || "//api.example/v1")); Web("http://localhost:8080/a@b"); '
             'Open Database("jdbc:sqlserver://sql01.corp.example:1444;user=ana@corp.example;databaseName=Factory", "SELECT 1")')
    assert clean(plain) == plain


def test_a_copy_of_a_password_inside_if_goes_and_other_copies_stay():
    for secret in (f'If(ok, entered = pwd, entered = ""); If(entered == "{P}", 1);',
                   f'entered = If(ok, pwd, ""); If(entered == "{P}", 1);'):
        out = clean(secret)
        assert out is None or P not in out
    plain = 'If(ok, entered = lot, entered = ""); If(entered == "L123", 1);'
    assert clean(plain) == plain


def test_pass_in_a_map_and_pw_as_a_column_stay_while_sign_ins_go():
    plain = ('status = ["Pass" => "Good", "Fail" => "Bad"];\n'
             'dt << New Column("PW", "Numeric", Formula(Match(:param, "PW", "Pulse Width", "VT", "Threshold")));\n'
             'dt << New Column("PW", Numeric); dt:PW << Set Property("Units", "ns"); dt:Pass << Set Values({"Pass", "Fail"}); dt:PW << Format("Fixed Dec", 6, 2);')
    assert clean(plain) == plain
    for secret, left in ((f'conn = ["user" => "qc", "pass" => "{P}"];', f'conn = ["user" => "qc", "pass" => "{GONE}"];'),
                         (f'conn["user"] = "qc"; conn["pass"] = "{P}";', f'conn["user"] = "qc"; conn["pass"] = "{GONE}";'),
                         (f'"SELECT a FROM t WHERE password = N\'{P}\' AND token <> \'{P}\'"', f'"SELECT a FROM t WHERE password = N{GONE} AND token <> {GONE}"')):
        assert clean(secret) == left
    labels = 'dt:Pass << Value Labels({"P" = "Pass", "F" = "Fail"}); u = ["user" => "x"]; s = ["Pass" => "Good", "Fail" => "Bad"];'
    assert clean(labels) == labels
    for secret in (f'Pass = "{P}";', f'Open Database("DSN=fab;Pass={P}", "SELECT 1")', f'aa << Insert("pw", "{P}")',
                   f'Insert(m, "PW", "{P}")', f'dt:password << Set Property("Units", "{P}")'):
        out = clean(secret)
        assert out is None or P not in out


def test_a_map_or_a_call_with_pass_or_pw_loses_it_without_a_user_named():
    for secret in (f'conn = Associative Array(); conn["pass"] = "{P}";', f'cred = ["id" => "qc", "pass" => "{P}"];', f'cred = ["db_user" => "qc", "db_pass" => "{P}"];',
                   f'cred = ["user" => "qc", "pass" => "{P}", "retry" => "fail"];', f'Insert Into(aa, "pw", "{P}");',
                   f'Open Database(Substitute(tmpl, "%PW%", "{P}"), "SELECT 1");', f'Open Database(Substitute(tmpl, "__PW__", "{P}"), "SELECT 1");',
                   f'Run Program(Executable("x"), Options(Concat("-u qc PW=", Char To Hex("{P}"))));'):
        out = clean(secret)
        assert out is None or P not in out, secret
    for plain in ('Match(key, "PW", "Pulse Width");', 'x = Substitute(name, "PW", "Pulse Width");', 'counts["Pass"] = "12"; counts["Fail"] = "3";',
                  'dt << New Column("First Pass", "Numeric", "Continuous", Formula(:Good / :N)); dt << New Column("PASS_FLAG", "Character", "Nominal");',
                  'url = "http://[::1]:8080/api/lots?owner=qc@fab.example";'):
        assert clean(plain) == plain
