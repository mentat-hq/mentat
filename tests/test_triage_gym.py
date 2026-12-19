"""scripts/dev/triage_gym.py scores triage picks: misses count, intervals count items, all-runs-agree subset."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("triage_gym", Path(__file__).parent.parent / "scripts/dev/triage_gym.py")
gym = importlib.util.module_from_spec(spec); spec.loader.exec_module(gym)
SPEC = {"fields": {"size": ["S", "M", "L"]}, "ordinal": ["size"]}
ITEMS = [{"id": 1, "truth": {"size": "S"}}, {"id": 2, "truth": {"size": "M"}}, {"id": 3, "truth": {"size": "L"}},
         {"id": 4, "truth": {"size": None}}]


def test_misses_baseline_off_by_one_and_agreement():
    runs = [{1: {"size": "S"}, 2: {"size": "L"}, 3: None, 4: {"size": "S"}},
            {1: {"size": "S"}, 2: {"size": "M"}, 3: {"size": "XL"}, 4: {"size": "S"}}]
    r = gym.score(ITEMS, runs, SPEC)["size"]
    assert r["n"] == 3 and r["unscored"] == 1
    assert r["accuracy"] == round(3 / 6, 3) and r["per_run"] == [0.333, 0.667] and r["spread_points"] == 33.3
    assert r["off_by_one"] == round(4 / 6, 3)               # S, L~M, S, M; the miss and XL don't count
    assert r["majority"]["accuracy"] == 0.333
    assert r["all_runs_agree"] == {"coverage": 0.333, "accuracy": 1.0, "wilson95": gym.wilson(1, 1)}
    assert r["confusion"]["L"] == {"(miss)": 2}


def test_wilson_counts_items_not_runs():
    assert gym.wilson(0, 0) == (0.0, 0.0)
    lo, hi = gym.wilson(8, 10)
    assert 0.49 <= lo < 0.8 < hi <= 0.95


def test_v2_asks_one_field_at_a_time_and_allows_unsure(monkeypatch):
    asked = []
    def fake_ask(item, spec, *rest):
        (f, values), = spec["fields"].items()
        asked.append(f)
        assert values[-1] == "unsure" and spec["rules"] == gym.FIELD_PROMPTS[f]
        return ({f: "unsure"}, None) if f == "Effort" else ({f: values[0]}, None)
    monkeypatch.setattr(gym, "ask", fake_ask)
    pick, err = gym.ask_v2({"id": 1}, gym.GITHUB, ["mentat"], "m", 0, 1, ["Type", "Effort"])
    assert asked == ["Type", "Effort"] and err is None
    assert pick == {"Type": "Bug", "Priority": None, "Effort": "unsure", "Agent": None}
