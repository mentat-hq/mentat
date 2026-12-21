# KiroCrew architecture review: adopt five local-fit patterns, skip gateway machinery

Date: 2026-12-20

**Decision:** Adopt five narrow patterns from KiroCrew (`kirodotdev/KiroCrew`), staged around the `M1 >= 35% --heldout` gate:
- **Now (protects M1):** Cap `PYTEST_XDIST_AUTO_NUM_WORKERS` by free RAM in `workspace.command_env()` (`#579`) so `pytest -n auto` cannot OOM-freeze 16–32 GB hosts, and enforce the review BLOCK BAR (*"a blocking defect needs a concrete trigger, call path, and observable wrong outcome in changed lines — the absence of a mechanism is never a defect"*).
- **In `#397` (Phase 1 PR 3):** Keep a compact deterministic state summary (files read/edited and last check status) when sliding-window masking evicts older tool outputs.
- **Post-M1:** Shed optional startup blocks whole on 8k windows with a `[Context budget: omitted ...]` pointer (`#517`), enforce a two-exit turn invariant (closing text or explicit silent-exit tool, never a bare post-tool stop), gate `mentat update` / window reload behind an idle-session check (`#577`), scrub forged harness-note fences in tool outputs (`#581`), and wrap Linux `run_command` trees in optional `systemd-run --user --scope` ceilings (`#581`).

**Skipped:** Persistent `aiohttp`/WebSocket multi-channel gateway, ACP JSON-RPC indirection, vendored `llama-cpp` vector memory and background LLM consolidators, cron/heartbeat/autonudge loops, `POLICY ∩ PROFILE` enterprise governance, `"everything is an app"` UI plugin manifests, and multi-bot blocking CI review ladders.

**Why:** `mentat` is a single-user, zero-dependency, offline (`127.0.0.1` Ollama) coding agent targeting a 12B model on 12–16 GB VRAM and 16–32 GB RAM. Background LLM loops contend for the single GPU queue, dynamic 30-block prompts bust Ollama's KV prefix cache, and heavy PR review ladders break the 10-minute PR SLA.

**References:** [docs/references.md](../references.md), `https://github.com/kirodotdev/KiroCrew`

**Links:** [2026-12-20-switches-default-off.md](2026-12-20-switches-default-off.md), [2026-12-19-dev-tooling-simplify.md](2026-12-19-dev-tooling-simplify.md), `#397`, `#517`, `#553`, `#577`, `#579`, `#581`
