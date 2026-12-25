# Reviews go to the strongest model

Date: 2026-12-19 (tier mapping updated 2026-12-22; UI pass moved to the mockup 2026-12-22, see CLAUDE.md; agy fallback added 2026-12-22; diagnosis rule added 2026-12-25)

**Decision:** Every review (requested or rule-required, including `needs-review` PRs) MUST use the strongest model family — never review on a weaker tier while the strongest is reachable. Harness changes and UI mockups MUST also get one High (`Carbon High` / `review-high`) feedback pass before commit. UI code of 150 lines or fewer built from an approved mockup relies on the real VS Code check and the fidelity gate instead.

Tier mapping across agents:
- **Recon and mechanical S:** Claude Haiku / agy Gemini 4 Helium, Hydrogen
- **Scoped pass/fail (S that is stateful or multi-file):** Claude Sonnet / agy Gemini 4 Neon Medium
- **Core M/L and UI:** Claude Opus / agy Gemini 4 Neon High (the person's choice, Dec 22: Opus for core work)
- **Strongest (advises and reviews; Claude Fable codes only as `rescuer`, after Opus failed twice, or for edits of 15 lines or fewer):** Claude Fable / agy Gemini 4 Carbon (`High` for mockups, harness pre-commit, deep, and strategic reviews; `Low` only for docs, scripts, and mechanical diffs)

**When agy can't reach Fable or Carbon** (the person, Dec 22: this has only happened in agy):
- The strongest model agy can reach reviews, in a new session, never the one that wrote the code.
- The PR says which model reviewed it.
- Agent core, steering, security and CI changes get `needs-review` and no auto-merge, so Claude can run a `review-high` pass before they merge.

**When a check fails on pull requests that did not cause it** (the person, Dec 25, after Fable and Gemini Neon were each asked):
- After the second such pull request, `review-high` (agy: Carbon High) diagnoses it before the next re-run.
- Fable or Carbon may write and run a throwaway test to reproduce it. The test goes in the report, never in a commit.
- A `rescuer` diff always gets a `review-high` pass in a new session.
- This came from a rare keyboard failure at the panel's start that hit #1095, #1097 and #1100 before Fable was asked for the cause (#1105).

**Why:** Reviews are where a weaker model's blind spots cost most, so mockup, harness pre-commit and deep reviews go to High (`Carbon High` / `review-high`), while `Low` is reserved for docs, scripts, and mechanical diffs.

**Links:** AGENTS.md, CLAUDE.md, `.claude/agents/`, Project instructions
