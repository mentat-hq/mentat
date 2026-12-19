"""Spike (#418): the reviewer verdict eval as an inspect-ai task, to compare with bench/selfhost/review_eval.py --run.

    INSPECT_CASES=DIR/cases.json inspect eval bench/inspect_spike/review_task.py --model ollama/nemotron-3-nano:4b --epochs 3
    inspect view          # the log viewer

Same cases, same prompt (mentat's reviewer.PROMPT) and same parser (reviewer.parse) as the custom eval. Not run
on a real model in this PR (no GPU in the cloud); see docs/inspect-ai-spike.md for what was checked and the verdict.
"""
import json
import os
import sys
from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import GenerateConfig
from inspect_ai.scorer import Score, Target, accuracy, mean, scorer, stderr
from inspect_ai.solver import generate

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat import reviewer  # noqa: E402

DEFAULT = Path(__file__).with_name("sample_cases.json")


def samples() -> list[Sample]:
    cases = json.loads(Path(os.environ.get("INSPECT_CASES", DEFAULT)).read_text())
    out = []
    for c in cases:
        prompt = reviewer.PROMPT.format(request=c["request"][:3000], plan="", diff=c["diff"],
                                        code=f"\nCODE AROUND THE CHANGES (whole functions, after the change):\n{c['code']}\n" if c.get("code") else "")
        out.append(Sample(id=c["id"], input=prompt, target=c["label"], metadata={"task": c["task"]}))
    return out


@scorer(metrics={"caught_bad": [mean(), stderr()], "flagged_good": [mean(), stderr()]})
def verdict():
    """caught_bad is 1 when a bad diff is failed; flagged_good is 1 when a good diff is failed. Each applies to its own label."""
    async def score(state, target: Target) -> Score:
        passed, problems = reviewer.parse(state.output.completion)
        flagged = not passed
        label = target.text
        return Score(value={"caught_bad": float(flagged) if label == "bad" else float("nan"),
                            "flagged_good": float(flagged) if label == "good" else float("nan")},
                     answer="fail" if flagged else "pass", explanation="; ".join(problems)[:300])
    return score


@task
def reviewer_verdict():
    # temperature 0 and JSON-ish output like reviewer.ask; num_ctx for Ollama comes from the provider's model args
    return Task(dataset=MemoryDataset(samples()), solver=[generate()], scorer=verdict(),
                config=GenerateConfig(temperature=0, max_tokens=800))
