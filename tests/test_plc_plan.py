"""bench/ladder/plc-check.py: its hidden tests take right blocks, with a timer or with a counter, and catch wrong ones, and its rule.

The blocks need the RuSTy compiler: `bench/plc/install.sh DIR` builds it (3 minutes), and RUSTY=DIR runs those tests too.
"""
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
RIGHT = {  # variables, body
    "debounce": ("t : TON;", """t(IN := raw <> clean, PT := hold);
IF t.Q THEN
    clean := raw;
    IF clean THEN presses := presses + 1; END_IF
END_IF"""),
    "tank": ("was : BOOL;", """bad_limits := low >= high;
IF bad_limits OR NOT sensor_ok OR level >= high THEN pump := FALSE;
ELSIF level <= low THEN pump := TRUE; END_IF
IF pump AND NOT was THEN starts := starts + 1; END_IF
was := pump;"""),
    "pulses": ("was : BOOL := TRUE; n, edges : INT;", """n := n + 1;
IF pulse AND NOT was THEN edges := edges + 1; total := total + 1; END_IF
was := pulse;
IF reset THEN total := 0; END_IF
IF n >= 100 THEN per_second := edges; edges := 0; n := 0; END_IF"""),
    "analog": ("", """broken_wire := raw < -4864;
overflow := raw > 32511;
IF NOT broken_wire THEN
    value := at_zero + (at_full - at_zero) * INT_TO_REAL(LIMIT(0, raw, 27648)) / 27648.0;
END_IF"""),
    "average": ("kept : ARRAY[0..19] OF INT; pos, last, k, now : INT; sum : DINT;", """now := LIMIT(1, size, 20);
IF now <> last THEN last := now; used := 0; pos := 0; END_IF
IF take THEN
    kept[pos] := sample;
    pos := (pos + 1) MOD now;
    IF used < now THEN used := used + 1; END_IF
END_IF
sum := 0;
FOR k := 0 TO used - 1 DO sum := sum + kept[k]; END_FOR
IF used > 0 THEN mean := DINT_TO_REAL(sum) / INT_TO_REAL(used); ELSE mean := 0.0; END_IF"""),
    "conveyor": ("go, clear : R_TRIG; warn, jam : TON;", """go(CLK := start);
clear(CLK := reset);
IF (state = 1 OR state = 2) AND (stop OR NOT safe) THEN state := 0; END_IF
CASE state OF
    0: IF go.Q AND NOT stop AND safe THEN state := 1; END_IF
    3: IF clear.Q THEN state := 0; END_IF
END_CASE
warn(IN := state = 1, PT := T#2s);
IF warn.Q THEN state := 2; END_IF
jam(IN := state = 2 AND blocked, PT := T#3s);
IF jam.Q THEN state := 3; END_IF
motor := state = 2;
horn := state = 1;
lamp := state = 3;"""),
    "pid": ("i, last, e, d, raw, new : REAL; known : BOOL;", """e := setpoint - actual;
IF known THEN d := kd * (last - actual) / 0.01; ELSE d := 0.0; END_IF
last := actual;
known := TRUE;
IF manual THEN
    out := LIMIT(0.0, manual_out, 100.0);
    limited := FALSE;
    i := out - kp * e;
ELSE
    new := i + ki * e * 0.01;
    raw := kp * e + new + d;
    out := LIMIT(0.0, raw, 100.0);
    limited := raw < 0.0 OR raw > 100.0;
    IF NOT limited THEN i := new; END_IF
END_IF"""),
    "recipe": ("go : R_TRIG; times : ARRAY[1..5] OF TIME; heats : ARRAY[1..5] OF REAL; spent : TIME; next : BOOL;", """go(CLK := start);
done := FALSE;
IF abort THEN
    step := 0;
ELSE
    next := FALSE;
    IF step > 0 THEN next := spent >= times[step];
    ELSIF go.Q THEN times := durations; heats := temperatures; next := TRUE; END_IF
    IF next THEN
        REPEAT
            step := step + 1;
            IF step > 5 THEN step := 0; done := TRUE; EXIT; END_IF
        UNTIL times[step] > T#0ms END_REPEAT
        spent := T#0ms;
    END_IF
    IF step > 0 AND NOT pause THEN spent := spent + T#10ms; END_IF
END_IF
IF step > 0 THEN temperature := heats[step]; ELSE temperature := 0.0; END_IF"""),
}
ALSO = {  # the same with a counter of calls, or in another order
    "debounce": ("n : DINT;", """IF raw = clean THEN n := 0;
ELSE
    n := n + 1;
    IF n * T#10ms >= hold THEN clean := raw; n := 0; IF clean THEN presses := presses + 1; END_IF END_IF
END_IF"""),
    "conveyor": ("was, wasr : BOOL; n : INT;", """IF state = 3 THEN
    IF reset AND NOT wasr THEN state := 0; END_IF
ELSIF stop OR NOT safe THEN state := 0;
ELSIF state = 0 THEN
    IF start AND NOT was THEN state := 1; n := 0; END_IF
ELSIF state = 1 THEN
    n := n + 1;
    IF n >= 200 THEN state := 2; n := 0; END_IF
ELSIF blocked THEN
    n := n + 1;
    IF n >= 300 THEN state := 3; END_IF
ELSE n := 0; END_IF
was := start; wasr := reset;
motor := state = 2; horn := state = 1; lamp := state = 3;"""),
}
WRONG = [  # (block, what is changed in the right one, into what)
    ("debounce", "IN := raw <> clean", "IN := raw"),
    ("debounce", "PT := hold", "PT := T#50ms"),
    ("debounce", "IF clean THEN presses", "IF TRUE THEN presses"),
    ("tank", "low >= high", "low > high"),
    ("tank", "level <= low", "level < low"),
    ("tank", "OR NOT sensor_ok", ""),
    ("pulses", "was : BOOL := TRUE", "was : BOOL"),
    ("pulses", "was := pulse;", "IF NOT reset THEN was := pulse; END_IF"),
    ("pulses", "n >= 100", "n > 100"),
    ("analog", "LIMIT(0, raw, 27648)", "raw"),
    ("analog", "< -4864", "<= -4864"),
    ("analog", "IF NOT broken_wire THEN", "IF TRUE THEN"),
    ("average", "sum : DINT", "sum : INT"),
    ("average", "now <> last", "now < last"),
    ("average", "LIMIT(1, size, 20)", "LIMIT(1, size, 10)"),
    ("conveyor", "IN := state = 2 AND blocked", "IN := blocked"),
    ("conveyor", "go(CLK := start);", "go(CLK := start AND NOT stop);"),
    ("conveyor", "(stop OR NOT safe)", "stop"),
    ("conveyor", "T#3s", "T#2900ms"),
    ("pid", "IF NOT limited THEN i := new; END_IF", "i := new;"),
    ("pid", "kd * (last - actual) / 0.01; ELSE d := 0.0; END_IF\nlast := actual", "kd * (e - last) / 0.01; ELSE d := 0.0; END_IF\nlast := e"),
    ("pid", "IF known THEN", "IF TRUE THEN"),
    ("pid", "    i := out - kp * e;", ""),
    ("recipe", "AND NOT pause", ""),
    ("recipe", "times := durations;", "times := durations; times[1] := T#50ms;"),
    ("recipe", "spent >= times[step]", "spent > times[step]"),
    ("recipe", "UNTIL times[step] > T#0ms", "UNTIL TRUE"),
]


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.chdir(ROOT)
    return runpy.run_path("bench/ladder/plc-check.py")


def graded(plan, tmp_path, task, code, seed=42):
    if not os.environ.get("RUSTY"):
        pytest.skip("RUSTY names a folder that bench/plc/install.sh made")
    variables, body = code
    text = (ROOT / f"bench/plc/{task}.st").read_text().replace("\n\nEND_FUNCTION_BLOCK", f"\nVAR\n{variables}\nEND_VAR\n{body}\nEND_FUNCTION_BLOCK")
    if not variables:
        text = text.replace("VAR\n\nEND_VAR\n", "")
    (tmp_path / f"{task}.st").write_text(text)
    return plan["grade"]("done", task, seed, tmp_path, tmp_path / "test")


@pytest.mark.parametrize("seed", [42, 43])
@pytest.mark.parametrize("task", RIGHT)
def test_a_right_block_passes(plan, tmp_path, task, seed):
    for code in filter(None, (RIGHT[task], ALSO.get(task))):
        assert (row := graded(plan, tmp_path, task, code, seed))["pass"], row


@pytest.mark.parametrize(("task", "old", "new"), WRONG)
def test_a_wrong_block_is_caught(plan, tmp_path, task, old, new):
    variables, body = RIGHT[task]
    assert (variables + body).count(old) >= 1
    row = graded(plan, tmp_path, task, (variables.replace(old, new), body.replace(old, new)))
    assert row["compiles"] and row["why"].startswith("scene"), row


def test_a_block_that_does_not_compile_says_why(plan, tmp_path):
    row = graded(plan, tmp_path, "tank", ("", "pump := levle < low;"))
    assert not row["compiles"] and "levle" in row["errors"] and row["why"].startswith("doesn't compile")


def test_an_error_that_only_shows_while_compiling_counts(plan, tmp_path):
    """`plc --check` takes this block, so it can't be the check."""
    row = graded(plan, tmp_path, "analog", ("", "value := (at_full - at_zero) * REAL(raw) / 27648.0;"))
    assert not row["compiles"] and "no type hint" in row["errors"]


def test_a_round_whose_runs_got_a_compiler_has_no_answer(plan):
    rows = [{"arm": "alone", "task": t, "seed": 42, "pass": True, "compiles": True, "why": "", "looked": ["plc-lang"] if t == "pulses" else []} for t in plan["TASKS"][:3]]
    assert plan["step"](rows[:2]) == ("alone", plan["TASKS"][2], 42)
    assert plan["step"](rows).startswith("No answer: a run")


def walk(plan, result):
    rows = []
    while not isinstance(at := plan["step"](rows), str):
        assert at not in [(r["arm"], r["task"], r["seed"]) for r in rows]
        ok = result(*at)
        rows.append(dict(zip(("arm", "task", "seed"), at, strict=True)) | {"pass": ok is True, "compiles": ok is not None, "why": "x"})
    return at, len(rows)


def test_the_rule(plan):
    """A result is True for right, False for wrong, None for code that doesn't compile."""
    hard = plan["TASKS"][:5]
    assert walk(plan, lambda *_: True) == ("No room: 16 of 16 right without the compiler. nothing failed", 16)
    said, n = walk(plan, lambda *_: False)
    assert said.startswith("No: 0 of 16 right without the compiler, and only 0 don't compile") and n == 16
    said, n = walk(plan, lambda a, t, s: None if t in hard else True)
    assert said.startswith("No: 0 of 7 right") and n == 16 + 7  # 9 are left, 10 are needed
    said, n = walk(plan, lambda a, t, s: None if t == "recipe" or s == 43 and t in hard[:3] else t != "tank" and t != "pid" and t != "pulses")
    assert said.startswith("No: none of the blocks that didn't compile is won")
    said, n = walk(plan, lambda a, t, s: a == "checked" or (None if t in hard else True))
    assert said.startswith("Yes: 10 of 10 right with the compiler, 6 of 16 without") and n == 16 + 10
    said, n = walk(plan, lambda a, t, s: True if t not in hard else None if a == "alone" else t == hard[0])
    assert said.startswith("No: 2 of 9 right") and n < 32
