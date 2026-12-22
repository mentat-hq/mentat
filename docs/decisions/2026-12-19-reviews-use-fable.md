# Reviews go to the strongest model

Date: 2026-12-19

**Decision:** Every review (requested or rule-required, including `needs-review` PRs) MUST use the strongest model family — never review on a weaker tier. UI and harness changes MUST also get one High (`Carbon High` / `review-high`) feedback pass before commit.

Tier mapping across agents:
- **Fast (Effort S):** Claude Haiku / agy Gemini 4 Hydrogen
- **Strong (Effort M/L):** Claude Sonnet / agy Gemini 4 Neon
- **Strongest (Advises & reviews ONLY — never implements):** Claude Fable / agy Gemini 4 Carbon (`High` for UI/harness pre-commit, deep, and strategic reviews; `Low` only for docs, scripts, and mechanical diffs)

**Why:** Reviews are where a weaker model's blind spots cost most, so UI/harness pre-commit and deep reviews go to High (`Carbon High` / `review-high`), while `Low` is reserved for docs, scripts, and mechanical diffs.

**Links:** AGENTS.md, Project instructions
