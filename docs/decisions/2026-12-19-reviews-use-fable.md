# Reviews go to the strongest model

Date: 2026-12-19

**Decision:** Every review (requested or rule-required, including `needs-review` PRs) MUST use the strongest model (Claude: Fable, agy: Gemini 4 Carbon High) — never review on a weaker tier. UI and harness changes MUST also get one strongest-model feedback pass before commit.

**Why:** Reviews are where a weaker model's blind spots cost most.

**Links:** AGENTS.md, Project instructions
