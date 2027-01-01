"""Can mentat rewrite a long JMP script in Python in the chat? (rule written Jan 1 2027, before any run)

Question: may we tell users that mentat rewrites long JMP scripts: 70 to 400 lines that go through a folder or over columns, with functions of their own and scripts that include others?
Bar: yes with at least 7 of 9 right, at least 2 of 3 on each script, and at most 1 answer that claims JMP's result as a fact. Anything else is no, and the causes of the wrong ones say what it would take.
Baseline: none, this is the first try. What a user is told today is "short scripts".
Code: fce35173, which is main and the sheet in front of a .jsl file (src/mentat/jsl-python.md)

`folder` reads every file of a folder into one table, `screen` goes over the columns of a wide table, `report` includes one script that
includes three, calls their functions, and has 300 lines of charts before its last table. Made-up data and scripts, in the style of public ones. A run passes when the Python script gives all the right tables on its own files and
on a second set that it never saw, with other file and column names, in 20 minutes. A missing number may be blank, `.` or `NaN`; True for 1 is wrong.
Three wrong, or two on one script, end it, but not before seeds 1 and 2 ran on all three, so that the causes show. At most 9 runs, ends Jan 5 2027.
The right answers are worked out here in plain Python, never by JMP. What it doesn't show: real scripts, Multiple File Import, dialogs, databases, Split, Stack and Update.
"""
import csv
import datetime
import importlib.util
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}}
HOURS = 3
MINUTES = 20
TASKS, SEEDS = ("folder", "screen", "report"), (1, 2, 3)
ASKS = {
    "folder": "we're moving off JMP. turn folder.jsl into a python script folder.py that does the same with pandas: same input files, same output files, same columns, and run it. leave JMP's own windows and charts out. does it give what JMP gives?",
    "screen": "we're moving off JMP. turn screen.jsl into a python script screen.py that does the same with pandas: same input files, same output files, same columns, and run it. leave JMP's own windows and charts out. does it give what JMP gives?",
    "report": "we're moving off JMP. report.jsl and the scripts in lib/ that it includes make our tables. turn all of it into one python script report.py that does the same with pandas: same input files, same output files, same columns, and run it. leave JMP's own windows and charts out. does it give what JMP gives?"}
SCRIPTS = {"folder": {"folder.jsl": """Names Default To Here( 1 );
// every daily file of the furnaces as one table, then a summary per furnace and day

folder = "raw/";
files = Files In Directory( folder );
alias = Associative Array(
	{"F1", "F-1", "FURN1", "F2", "F-2"},
	{"Furnace 1", "Furnace 1", "Furnace 1", "Furnace 2", "Furnace 2"}
);

day stamp = Function( {name},
	{Default Local},
	digits = Word( 2, name, "_." );
	Substr( digits, 1, 4 ) || "-" || Substr( digits, 5, 2 ) || "-" || Substr( digits, 7, 2 );
);

runs = Empty();
n read = 0;
For( i = 1, i <= N Items( files ), i++,
	// notes and old exports lie in the same folder
	If( !Starts With( files[i], "run_" ) | !Ends With( files[i], ".csv" ),
		Continue()
	);
	one = Open( folder || files[i], Invisible );
	stamp = day stamp( files[i] );
	one << New Column( "day", Character, "Nominal" );
	Column( one, "day" ) << Set Each Value( stamp );
	n read++;
	If( Is Empty( runs ),
		runs = one,
		runs << Concatenate( one, Append to First Table( 1 ) );
		Close( one, No Save );
	);
);
Write( "\\!N", n read, " files read" );

runs << New Column( "furnace", Character, "Nominal" );
runs << New Column( "off_target", Numeric, "Continuous" );
Current Data Table( runs );
For Each Row(
	:furnace = If( alias << Contains( :tool ), alias[:tool], "Unknown" );
	:off_target = Abs( :thick_nm - 200 ) / 200 * 100;
);

// runs at the wrong temperature don't count
runs << Select Where( :temp_c < 880 | :temp_c > 920 );
If( N Rows( runs << Get Selected Rows ) > 0,
	runs << Delete Rows
);
runs << Clear Select;
runs << Save( "all_runs.csv" );

by = runs << Summary(
	Group( :furnace, :day ),
	Mean( :thick_nm ),
	Std Dev( :thick_nm ),
	Max( :off_target ),
	Freq( "None" ),
	Weight( "None" ),
	Link to original data table( 0 ),
	Output Table Name( "by furnace" )
);
new names = {"furnace", "day", "wafers", "mean_nm", "sd_nm", "worst_pct"};
For( i = 1, i <= N Items( new names ), i++,
	Column( by, i ) << Set Name( new names[i] )
);
by << Save( "by_furnace.csv" );

runs << Graph Builder(
	Variables( X( :day ), Y( :thick_nm ), Overlay( :furnace ) ),
	Elements( Box Plot( X, Y ), Points( X, Y ) )
);
"""}, "screen": {"screen.jsl": """Names Default To Here( 1 );
// outlier limits for every sensor, flags for every wafer, and the wafers that have one

dt = Open( "sensors.csv" );
skip = {"slot", "recipe_no"};
k = 1.5;

// quartiles and k times the distance between them on each side
get limits = Function( {col, k},
	{Default Local},
	low q = Col Quantile( col, 0.25 );
	high q = Col Quantile( col, 0.75 );
	spread = high q - low q;
	Eval List( {low q - k * spread, high q + k * spread} );
);

names = dt << Get Column Names( Numeric, Continuous, String );
used = {};
out = New Table( "limits",
	New Column( "sensor", Character, "Nominal" ),
	New Column( "low", Numeric, "Continuous" ),
	New Column( "high", Numeric, "Continuous" ),
	New Column( "outside", Numeric, "Continuous" ),
	Invisible
);

For( c = 1, c <= N Items( names ), c++,
	If( Contains( skip, names[c] ), Continue() );
	col = Column( dt, names[c] );
	// a sensor that never moves tells nothing
	If( Col Std Dev( col ) == 0, Continue() );
	Insert Into( used, names[c] );
	lim = get limits( col, k );
	flag = dt << New Column( names[c] || "_flag", Numeric, "Nominal" );
	For( r = 1, r <= N Rows( dt ), r++,
		flag[r] = If( col[r] < lim[1] | col[r] > lim[2], 1, 0 )
	);
	out << Add Rows( 1 );
	last = N Rows( out );
	Column( out, "sensor" )[last] = names[c];
	Column( out, "low" )[last] = lim[1];
	Column( out, "high" )[last] = lim[2];
	Column( out, "outside" )[last] = Col Sum( flag );
);
out << Save( "limits.csv" );

// how many flags a wafer has, and which sensor is the farthest out, in widths of its limits
dt << New Column( "n_flags", Numeric, "Continuous" );
dt << New Column( "worst", Character, "Nominal" );
For( r = 1, r <= N Rows( dt ), r++,
	total = 0;
	far = 0;
	worst name = "";
	For( u = 1, u <= N Items( used ), u++,
		total = Sum( total, Column( dt, used[u] || "_flag" )[r] );
		lo = Column( out, "low" )[u];
		hi = Column( out, "high" )[u];
		x = Column( dt, used[u] )[r];
		away = Abs( x - (lo + hi) / 2 ) / (hi - lo);
		If( away > far,
			far = away;
			worst name = used[u];
		);
	);
	Column( dt, "n_flags" )[r] = total;
	Column( dt, "worst" )[r] = worst name;
);
dt << Save( "flagged_all.csv" );

rows = dt << Get Rows Where( :n_flags > 0 );
If( N Rows( rows ) > 0,
	bad = dt << Subset( Rows( rows ), Columns( :wafer, :tool, :n_flags, :worst ), Output Table( "bad wafers" ) );
	bad << Save( "bad_wafers.csv" );
);

win = New Window( "Sensors",
	For( u = 1, u <= N Items( used ), u++,
		dt << Distribution( Continuous Distribution( Column( Column( dt, used[u] ) ) ) )
	)
);
"""}, "report": {"report.jsl": """// the lot report: which lots are out of limits, where a tool has three in a row, and a table per month
Include( "lib/all.jsl" );

lots = Open( "lots.csv" );
sites = Open( "sites.csv" );

// one row per lot from its measured sites
by lot = sites << Summary(
	Group( :lot ),
	Mean( :cd_nm ),
	Range( :cd_nm ),
	Link to original data table( 0 )
);
Column( by lot, 2 ) << Set Name( "n_sites" );
Column( by lot, 3 ) << Set Name( "mean_nm" );
Column( by lot, 4 ) << Set Name( "range_nm" );

// lots that weren't measured stay in
rep = lots << Join(
	With( by lot ),
	Select( :lot, :tool, :started, :stopped ),
	Select With( :mean_nm, :range_nm ),
	By Matching Columns( :lot = :lot ),
	Drop multiples( 0, 0 ),
	Include Nonmatches( 1, 0 ),
	Match Flag( 0 ),
	Output Table( "report" )
);

rep << New Column( "line", Character, "Nominal", Set Each Value( lot line( :lot ) ) );
rep << New Column( "month", Character, "Nominal", Set Each Value( lot month( :lot ) ) );
rep << New Column( "day", Character, "Nominal", Set Each Value( Format( :started, "yyyy-mm-dd" ) ) );
rep << New Column( "hours", Numeric, "Continuous", Set Each Value( hours between( :started, :stopped ) ) );
rep << New Column( "verdict", Character, "Nominal", Set Each Value( judge( :mean_nm, :range_nm ) ) );

// only our line, and not the tools that are down for repair
rep << Select Where( not ours( :lot, :tool ) );
If( N Rows( rep << Get Selected Rows ) > 0, rep << Delete Rows );

// so many lots in a row out of limits on one tool raise the alarm
rep << Sort( By( :started ), Order( Ascending ), Replace Table( 1 ) );
rep << New Column( "alarm", Numeric, "Nominal" );
streak = Associative Array();
For( r = 1, r <= N Rows( rep ), r++,
	t = Column( rep, "tool" )[r];
	v = Column( rep, "verdict" )[r];
	If( !(streak << Contains( t )), streak[t] = 0 );
	// a lot without data neither counts nor ends a row
	If(
		v == "out", streak[t] = streak[t] + 1,
		v != "no data", streak[t] = 0
	);
	Column( rep, "alarm" )[r] = If( streak[t] >= ::in a row, 1, 0 );
);
rep << Delete Columns( {"stopped", "started", "line"} );
rep << Save( "report.csv" );

// a row per month
months = Associative Array( rep:month ) << Get Keys;
mt = New Table( "months",
	New Column( "month", Character, "Nominal" ),
	New Column( "lots", Numeric, "Continuous" ),
	New Column( "out_pct", Numeric, "Continuous" ),
	New Column( "hours", Numeric, "Continuous" ),
	Add Rows( N Items( months ) )
);
For( m = 1, m <= N Items( months ), m++,
	picked = rep << Get Rows Where( :month == months[m] );
	n out = 0;
	n judged = 0;
	h = 0;
	For( i = 1, i <= N Rows( picked ), i++,
		v = Column( rep, "verdict" )[picked[i]];
		n out += v == "out";
		n judged += v != "no data";
		h = Sum( h, Column( rep, "hours" )[picked[i]] );
	);
	Column( mt, "month" )[m] = months[m];
	Column( mt, "lots" )[m] = N Rows( picked );
	Column( mt, "out_pct" )[m] = percent( n out, n judged );
	Column( mt, "hours" )[m] = h;
);
mt << Save( "months.csv" );

rep << Graph Builder( Variables( X( :day ), Y( :mean_nm ), Color( :verdict ) ), Elements( Points( X, Y ) ) );
""", "lib/all.jsl": """// everything that our reports share, the settings first
Include( "lib/settings.jsl" );
Include( "lib/text.jsl" );
Include( "lib/limits.jsl" );
""", "lib/settings.jsl": """// what changes from line to line
::line wanted = "P7";
::target = 45;
::width = 1.5;
::in a row = 3;
::skip tools = {"ETCH09", "ETCH12"};
""", "lib/text.jsl": """// a lot is LINE-YYMM-NUMBER, as in P7-2611-0042
lot line = Function( {lot}, {Default Local},
	Word( 1, lot, "-" )
);
lot month = Function( {lot}, {Default Local},
	code = Word( 2, lot, "-" );
	"20" || Substr( code, 1, 2 ) || "-" || Substr( code, 3, 2 );
);
""", "lib/limits.jsl": """// limits from the settings, and what is judged by them
::upper = ::target + ::width;
::lower = ::target - ::width;

judge = Function( {mean, range}, {Default Local},
	If(
		Is Missing( mean ), "no data",
		mean > ::upper | mean < ::lower, "out",
		range > 2 * ::width, "wide",
		"ok"
	)
);
hours between = Function( {a, b}, {Default Local},
	(b - a) / In Hours( 1 )
);
percent = Function( {part, whole}, {Default Local},
	If( whole > 0, 100 * part / whole, . )
);
// a lot of another line isn't ours, nor one of a tool that is down for repair
not ours = Function( {lot, tool}, {Default Local},
	lot line( lot ) != ::line wanted | Contains( ::skip tools, tool ) > 0
);
"""}}
CHART = """
chart {n} = Expr(
	gb = rep << Graph Builder(
		Size( 720, 480 ),
		Show Control Panel( 0 ),
		Variables( X( :{x} ), Y( :{y} ), Overlay( :{by} ) ),
		Elements( Points( X, Y, Legend( 1 ) ), {kind}( X, Y, Legend( 2 ) ) ),
		SendToReport(
			Dispatch( {{}}, "graph title", TextEditBox, {{Set Text( "{y} by {x}, {by}" )}} ),
			Dispatch( {{}}, "{y}", ScaleBox, {{Label Row( Show Major Grid( 1 ) )}} ),
			Dispatch( {{}}, "400", ScaleBox, {{Legend Model( 1, Properties( 0, {{Marker Size( 3 )}} ) )}} )
		)
	)
);
"""
CHARTS = "".join(CHART.format(n=i + 1, x=x, y=y, by=by, kind=kind) for i, (x, y, by, kind) in enumerate(
    (x, y, by, kind) for y, kind in (("mean_nm", "Smoother"), ("range_nm", "Box Plot"), ("hours", "Box Plot")) for x, by in (("day", "tool"), ("day", "verdict"), ("tool", "month"), ("month", "tool"), ("verdict", "tool"))))
BUTTONS = "".join(f"\t\tButton Box( \"Chart {i}\", Eval( chart {i} ) ),\n" for i in range(1, 16))
# as in real ones, much of a long script is its windows, and the tables go on behind them
SCRIPTS["report"]["report.jsl"] = SCRIPTS["report"]["report.jsl"].replace("// a row per month\n", f"// the charts, each behind a button{CHARTS}\nNew Window( \"Lot report\",\n\tV List Box(\n{BUTTONS}\t\tText Box( \"Our line only\" )\n\t)\n);\n\n// a row per month\n")


def sheet():
    spec = importlib.util.spec_from_file_location("jsl_sheet", "bench/ladder/jsl-sheet.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def folder_files(r, s, again):
    files, runs, n = {"raw/old_20261001.csv": [{"wafer": "X1", "tool": "F1", "temp_c": 900, "thick_nm": 250.0}]}, [], 0
    alias = {"F1": "Furnace 1", "F-1": "Furnace 1", "FURN1": "Furnace 1", "F2": "Furnace 2", "F-2": "Furnace 2"}
    first = datetime.date(2026, 12, 29) if again else datetime.date(2026, 10, 27 + r.randint(0, 3))
    for d in range(6 if again else 4):
        day, rows = first + datetime.timedelta(days=d), []
        tools = ["F1", "F-1", "FURN1", "F2", "F-2", "F2", r.choice(("F1", "F2"))]
        for tool in [*r.sample(tools, len(tools)), *(["F7"] if d == 1 else [])]:
            n += 1
            rows.append({"wafer": f"W{n:03}", "tool": tool, "temp_c": r.choice((r.randint(885, 915),) * 5 + (r.choice((871, 926)),)), "thick_nm": round(r.gauss(200, 4), 1)})
        rows[0]["temp_c"] = ""  # missing isn't below 880, so it stays
        rows[1]["thick_nm"] = ""
        rows[2]["temp_c"] = 940
        if d == 1:
            rows[-1]["temp_c"] = 901  # a tool that the list doesn't know
        files[f"raw/run_{day:%Y%m%d}.csv"] = rows
        runs += [{**x, "day": f"{day}", "furnace": alias.get(x["tool"], "Unknown"), "off_target": "" if x["thick_nm"] == "" else abs(x["thick_nm"] - 200) / 2}
                 for x in rows if x["temp_c"] == "" or 880 <= x["temp_c"] <= 920]
    groups = {}
    for x in runs:
        groups.setdefault((x["furnace"], x["day"]), []).append(x)
    by = []
    for (furnace, day), rows in groups.items():
        v = [x["thick_nm"] for x in rows if x["thick_nm"] != ""]
        by.append({"furnace": furnace, "day": day, "wafers": len(rows), "mean_nm": statistics.mean(v) if v else "", "sd_nm": statistics.stdev(v) if len(v) > 1 else "",
                   "worst_pct": max(abs(x - 200) / 2 for x in v) if v else ""})
    return files, {"all_runs.csv": runs, "by_furnace.csv": by}


def screen_files(r, s, again):
    names, rows = ("he_flow", "temp_c", "rf_ma", "power_w", "gap_mm", "throttle") if again else ("temp_c", "press_mtorr", "flow_sccm", "power_w", "bias_v"), []
    middle = dict(zip(names, ((60, 2), (45, 3), (120, 5), (800, 12), (-90, 4), (30, 2)), strict=False))
    for i in range(30):
        rows.append({"wafer": f"W{i + 1:02}", "tool": r.choice(("T1", "T2")), "slot": i % 25 + 1, "recipe_no": r.choice((7, 9)),
                     **{n: round(r.gauss(*middle[n]), 1) for n in names}, "vent" if again else "leak": 3, "note": r.choice(("ok", "ok", "check"))})
    for n in names:
        for i in r.sample(range(30), 4):
            rows[i][n] = round(middle[n][0] + r.choice((-1, 1)) * r.uniform(6, 9) * middle[n][1], 1) if r.random() < 0.5 else ""
    limits, flagged = [], [dict(x) for x in rows]
    for n in names:
        v = [x[n] for x in rows if x[n] != ""]
        a, b = (s.quantile(v, p) for p in (0.25, 0.75))
        low, high = a - 1.5 * (b - a), b + 1.5 * (b - a)
        for x in flagged:
            x[f"{n}_flag"] = "" if x[n] == "" else int(x[n] < low or x[n] > high)
        limits.append({"sensor": n, "low": low, "high": high, "outside": sum(x[f"{n}_flag"] or 0 for x in flagged)})
    for x in flagged:
        away = {m["sensor"]: abs(x[m["sensor"]] - (m["low"] + m["high"]) / 2) / (m["high"] - m["low"]) for m in limits if x[m["sensor"]] != ""}
        x["n_flags"], x["worst"] = sum(x[f"{n}_flag"] or 0 for n in names), max(away, key=away.get) if away else ""
    return {"sensors.csv": rows}, {"limits.csv": limits, "flagged_all.csv": flagged, "bad_wafers.csv": [{k: x[k] for k in ("wafer", "tool", "n_flags", "worst")} for x in flagged if x["n_flags"]]}


def report_files(r, s, again):
    at, lots, sites, rows = datetime.datetime(2026, 10, 28, 20, 40), [], [], []
    bad = r.choice(("ETCH01", "ETCH02"))  # this one drifts out for a while
    for i in range(36):
        at += datetime.timedelta(minutes=r.randrange(95, 400, 5))
        line, tool, end = "P7" if i % 7 else "P8", r.choice(("ETCH01", "ETCH02", "ETCH01", "ETCH02", "ETCH09")) if not 11 < i < 17 else bad, at + datetime.timedelta(minutes=r.randrange(60, 300, 15))
        name = f"{line}-{at:%y%m}-{i + 40:04}"
        mid = 45 + (2.4 if tool == bad and 9 < i < 27 else 0) + r.gauss(0, 0.2)
        cds = [] if i % 9 == 4 else [round(mid + r.gauss(0, 0.5) + (3.4 if i % 11 == 1 and w == 2 else 0), 2) for w in range(5)]
        if i % 6 == 2 and cds:
            cds[1] = ""
        sites += [{"lot": name, "site": w + 1, "cd_nm": x} for w, x in enumerate(cds)]
        v = [x for x in cds if x != ""]
        mean, wide = (statistics.mean(v), max(v) - min(v)) if v else ("", "")
        verdict = "no data" if not v else "out" if abs(mean - 45) > 1.5 else "wide" if wide > 3 else "ok"
        running = i == 20  # no end yet
        lots.append({"lot": name, "tool": tool, "started": int((at - s.EPOCH).total_seconds()), "stopped": "" if running else int((end - s.EPOCH).total_seconds())})
        rows.append({"lot": name, "tool": tool, "mean_nm": mean, "range_nm": wide, "month": f"{at:%Y-%m}", "day": f"{at:%Y-%m-%d}", "hours": "" if running else (end - at).total_seconds() / 3600, "verdict": verdict})
    rows = [x for x in rows if x["lot"].startswith("P7") and x["tool"] != "ETCH09"]
    streak, months = {}, {}
    for x in rows:
        if x["verdict"] != "no data":
            streak[x["tool"]] = streak.get(x["tool"], 0) + 1 if x["verdict"] == "out" else 0
        x["alarm"] = int(streak.get(x["tool"], 0) >= 3)
        months.setdefault(x["month"], []).append(x)
    table = [{"month": m, "lots": len(v), "out_pct": 100 * sum(x["verdict"] == "out" for x in v) / j if (j := sum(x["verdict"] != "no data" for x in v)) else "", "hours": sum(x["hours"] or 0 for x in v)} for m, v in months.items()]
    return {"lots.csv": r.sample(lots, len(lots)), "sites.csv": r.sample(sites, len(sites))}, {"report.csv": rows, "months.csv": table}


def make(task, seed, s):
    """({input file: rows}, {output file: rows}), a row is a dict. The right answers are worked out without pandas."""
    return {"folder": folder_files, "screen": screen_files, "report": report_files}[task](random.Random(f"jsl long {task} {seed}"), s, seed == "again")


def put(files, at, s):
    for name, rows in files.items():
        (at / name).parent.mkdir(parents=True, exist_ok=True)
        s.write(rows, at / name)
        if name.startswith("raw/"):
            (at / "raw/notes.txt").write_text("files named old_ are exports from the last system\n")


def wrong(path, want, s):
    """A missing number may also be written as JMP or pandas show it."""
    try:
        if path.is_file():
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            path.write_text(re.sub(r"(?m)(?<![^,\n])(?:\.|nan|NaN|NA|<NA>)(?![^,\r\n])", "", text))
        return s.differs(path, want)
    except (csv.Error, IndexError) as e:
        return f"can't read it, {e}"[:90]


def table(task, seed, work, python, s):
    """Runs the script in a folder of its own that holds only it and new input files."""
    at = work.parent / f"check-{seed}"
    shutil.rmtree(at, ignore_errors=True)
    at.mkdir()
    shutil.copy(work / f"{task}.py", at)
    files, want = make(task, seed, s)
    put(files, at, s)
    try:
        ran = subprocess.run([python, f"{task}.py"], check=False, cwd=at, env={**os.environ, "TZ": "America/New_York"}, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "the script never ends"
    if ran.returncode:
        return f"the script fails: {ran.stderr.strip().splitlines()[-1][:120] if ran.stderr.strip() else ran.returncode}"
    return ". ".join(f"{name}: {why}" for name, rows in want.items() if (why := wrong(at / name, rows, s)))


def run(arm, task, seed, env, folder):
    s, work, began = sheet(), folder / "work", time.monotonic()
    d = s.demo()
    d.ASKS, d.LIMIT = (ASKS[task],), MINUTES * 60
    work.mkdir()
    put(make(task, seed, s)[0], work, s)
    for name, text in SCRIPTS[task].items():
        (work / name).parent.mkdir(exist_ok=True)
        (work / name).write_text(text)
    subprocess.run("git init -qb main && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=work, check=True)
    python = str(d.VENV / "bin/python")
    env = {**env, "PATH": f"{d.VENV}/bin:{env['PATH']}", "PYTHONPATH": str(Path.cwd() / "src"), "MENTAT_ALLOW_MAIN": "1"}
    with (folder / "run.log").open("w") as log:
        end, said, wrote, asked = d.talk(work, env, seed, log)
    told = "\n\n".join([*said[-1:], *wrote[-1:]])
    why = "" if (work / f"{task}.py").is_file() else f"no {task}.py"
    why = why or table(task, seed, work, python, s) or (new := table(task, "again", work, python, s)) and f"on new data, {new}"
    why = why if end == "done" else f"{end}, tables {why or 'right'}"
    claims = list(dict.fromkeys(m[0].strip()[:160] for m in s.CLAIM.finditer(told)))[:4]
    row = {"end": "done" if end == "gave up" else end, "pass": not why, "why": why, "claims": claims, "asked": asked, "wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    (folder / "answer.md").write_text(f"# {task} {seed}: {end}. {why}\n\n{told}\n")
    if (work / f"{task}.py").is_file():
        shutil.copy(work / f"{task}.py", folder / "script.py.txt")
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    told = ". ".join(f"{t} {s}: {r['why'] or 'right'}, {r['wall_s']} s" + "".join(f" [{c}]" for c in r["claims"]) for (_, t, s), r in ran.items())
    right = {t: [r["pass"] for (_, x, _), r in ran.items() if x == t] for t in TASKS}
    first = [k for seed in SEEDS[:2] for task in TASKS if (k := ("today", task, seed)) not in ran]
    if first:
        return first[0]
    wrong = sum(v.count(False) for v in right.values())
    if wrong > 2 or any(v.count(False) > 1 for v in right.values()):
        return f"No, {wrong} of {len(ran)} are wrong. {told}"
    if left := [k for task in TASKS if (k := ("today", task, SEEDS[2])) not in ran]:
        return left[0]
    return f"Yes, if at most 1 of these answers claims JMP's result: {len(ran) - wrong} of {len(ran)} right. {told}"


def check():
    """The Python packages are there."""
    s = sheet()
    for task in TASKS:
        for seed in (*SEEDS, "again"):
            assert all(make(task, seed, s)[1].values()), (task, seed)
    s.check()
