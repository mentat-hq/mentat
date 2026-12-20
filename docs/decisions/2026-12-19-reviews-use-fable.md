# Reviews go to the strongest model

Date: 2026-12-19

**Decision:** Every review (requested or rule-required, including `needs-review` PRs) MUST use the strongest model family — never review on a weaker tier. UI and harness changes MUST also get one strongest-family feedback pass before commit.

Tier mapping across agents:
- **Fast (Effort S):** Claude Haiku / agy Gemini 4 Hydrogen
- **Strong (Effort M/L):** Claude Sonnet / agy Gemini 4 Neon
- **Strongest (Reviews, pre-commit passes, or after strong fails 2x):** Claude Fable / agy Gemini 4 Carbon (`Low` for routine and pre-commit reviews, `High` for deep and strategic reviews)

**Why:** Reviews are where a weaker model's blind spots cost most, while Carbon Low gives fast pre-commit turnaround and Carbon High covers deep architectural reviews.

**Links:** AGENTS.md, Project instructions
