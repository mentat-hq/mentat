# Reviews go to the strongest model

Date: 2026-12-19 (tier mapping updated 2026-12-22)

**Decision:** Every review (requested or rule-required, including `needs-review` PRs) MUST use the strongest model family — never review on a weaker tier. UI and harness changes MUST also get one High (`Carbon High` / `review-high`) feedback pass before commit.

Tier mapping across agents:
- **Recon and mechanical S:** Claude Haiku / agy Gemini 4 Helium, Hydrogen
- **Scoped pass/fail (S that is stateful or multi-file):** Claude Sonnet / agy Gemini 4 Neon Medium
- **Core M/L and UI:** Claude Opus / agy Gemini 4 Neon High (the person's choice, Dec 22: Opus for core work)
- **Strongest (advises and reviews; Claude Fable codes only as `rescuer`, after Opus failed twice, or for edits of 15 lines or fewer):** Claude Fable / agy Gemini 4 Carbon (`High` for UI/harness pre-commit, deep, and strategic reviews; `Low` only for docs, scripts, and mechanical diffs)

**Why:** Reviews are where a weaker model's blind spots cost most, so UI/harness pre-commit and deep reviews go to High (`Carbon High` / `review-high`), while `Low` is reserved for docs, scripts, and mechanical diffs.

**Links:** AGENTS.md, CLAUDE.md, `.claude/agents/`, Project instructions
