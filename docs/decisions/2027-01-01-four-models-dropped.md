# Only the four models that mentat picks itself are left

Date: 2027-01-01

**Decision:** mentat no longer has `qwen3:8b`, `qwen3-coder:30b`, `ornith:9b` and `nemotron-nano-9b-v2`. `mentat use` stays for the other four, but not in the README. Someone with a dropped model saved gets the pick for their computer and is told so once. Files on their disk and the copy on Docker Hub stay.

**Why:** They were old defaults and test candidates. Nobody needs to choose a model in normal use, since mentat picks one for the graphics card.

**Links:** `src/mentat/model_sources.json` (`dropped`), docs/models.md
