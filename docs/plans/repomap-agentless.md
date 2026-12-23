# Phase 2 Design Spec: `RepoMap` + `Agentless` Pre-Turn-1 Localisation

**Status:** Shovel-ready design spec (for Phase 2 after `M1 >= 35% --heldout`, or as an M1 gap-closer if Phase 1 lands at 28–34%).  
**Refs:** `#432` (Haiku → Sonnet harness plan), `docs/decisions/2026-12-20-switches-default-off.md`.

---

## 1. Evidence from `M0` (`hb5-s1..s5`, 67 `--heldout` runs)

Audit of `~/.cache/mentat-bench/results/hb5-s{1..5}-vast-5090/heldout/` (`25db86c`, `gemma4:12b`, 15 heldout PR tasks, `11/67` = **16.4%** pass):

| Failure Class (`n=56`) | Count | Share |
|---|---:|---:|
| `wrong_fix` | 35 | 62.5% |
| `timeout` | 14 | 25.0% |
| `no_change` | 4 | 7.1% |
| `stall` | 2 | 3.6% |
| `regression` | 1 | 1.8% |

### Tool-Call Budget Crisis (`8,630` total calls)
- **86.8%** of all tool calls in failed runs went to Search/List/Read (`read_file` 4,315, `search` 1,231, `outline` 625, `list_files` 223, plus `run_command` grep/find/ls/git-show 11.9%).
- **Passed runs (11):** median `51.0` total tools (`35.0` SLR, `4.0` edits, **`3.0` test runs**).
- **Failed runs (56):** median `150.0` total tools (`126.5` SLR, `6.0` edits, **`0.0` test runs**).
- Failed runs burn almost their entire turn and wall-time budget hunting for files and call sites, leaving no time to run tests or repair regressions.

### Multi-File Localisation Gap
Comparing `summary.json["changed"]` against `pr_tasks.json["scope"]` across the 56 failed runs:
- **25/56** failed runs missed at least one target file in the final diff (`20` partial multi-file + `4` `no_change` + `1` wrong file only).
- **22/29** multi-file task runs failed to edit all target files (e.g., `pr410` edited `toolfmt.py` but missed `agent.py`; `pr332` edited `churn.py` but missed `agent.py` and `orchestrator.py`; `pr326` ran 79 SLR calls with 0 edits).

### Current `src/mentat/localise.py` Recall on the 15 Heldout Prompts
Running `localise.locate()` at `HEAD` against all 15 heldout prompts:
- **ALL targets found:** `4/15` (`pr342`, `pr250`, `pr230`, `pr206`)
- **PARTIAL targets found:** `5/15` (`pr410`, `pr332`, `pr326`, `pr248`, `pr204`)
- **MISS (wrong files only):** `5/15` (`pr264`, `pr257`, `pr255`, `pr210`, `pr201`)
- **EMPTY (`""`):** `1/15` (`pr261`)

**Why `localise.py` misses:** `_extract_paths` requires a slash (`dir/file.ext`), missing bare filenames (`agent.py`). `_extract_symbols` only matches backticked/`snake_case`/dotted identifiers against strict definition regexes, missing plain-English concepts and call-site / cross-file import relationships.

---

## 2. Proposed Architecture (Two Composable Switches)

Both switches default OFF until proven net positive on `--hinge` and `--heldout`, and **never mutate `messages[0]`** (preserving PR 3's frozen prefix cache).

### Slice A: `src/mentat/repomap.py` (Switch: `REPOMAP`)
Deterministic, zero-LLM, stdlib-only repo map (`<150 ms` on `mentat`):
1. **Symbol extraction:** Reuse `outline.symbols(path, text)` (`Sym` dataclass) for Python (`ast`), JS/TS/C-like, and Markdown.
2. **Import graph:** Add lightweight `_py_imports(text)` (`ast.Import` / `ast.ImportFrom`) and `_js_imports(text)` (`import ... from` / `require(...)`) to build a directed file dependency graph `G = (V, E)`.
3. **In-memory cache:** Keyed by `(root, git HEAD sha, dirty file mtimes)` so repeated turns or tasks in the same repo pay `0 ms`.
4. **Query-personalized ranking:** Score files with BM25 over `(path tokens, bare filename, symbol names)` + 1-hop Personalized PageRank / import-neighbor boost so naming `toolfmt.py` or `churn.py` automatically surfaces its importer `agent.py` and `orchestrator.py`.
5. **Compact rendering:** Emit a byte-stable `<= 1,200`-token (`~4,800`-char) map of the top-K files (`path`, top `class`/`def`/`function` names with line numbers, and `imported by:` / `imports:` edges) inside the initial user turn.

### Slice B: `Agentless` Pre-Turn-1 Localisation (`src/mentat/localise.py`, Switch: `AGENTLESS_LOC`)
Two-stage pre-Turn-1 localisation that eliminates the first 30–60 exploratory tool calls:
1. **Stage 1 (Deterministic, `0` LLM calls):**
   - Add bare-filename resolution (`agent.py` → `src/mentat/agent.py`).
   - Query `repomap` BM25 + 1-hop import expansion for plain-English prompts and multi-file caller/callee pairs.
   - Attach `edittx.nearest_tests(root, p)` for every candidate file so the worker knows the exact pytest target before Turn 1.
2. **Stage 2 (Optional 1-shot structured shortlist, `1` fast LLM call):**
   - Given the user request + compact `RepoMap`, make one non-tool JSON call (`temperature=0`, schema `{"files": [str], "symbols": [str]}`) to pick up to 3 target files and 6 symbols.
   - Pre-load the exact `outline.symbols` line spans (`<= 120` lines total, hard-capped at `<= 2,500` tokens combined with the map) into the Turn-1 user context.
3. **Guardrails:**
   - Strictly read-only, offline, stdlib-only, no new dependencies.
   - Prefix-cache safe: all injected context lives in the Turn-1 user message, never in `messages[0]`.

---

## 3. Validation & Promotion Gate

Since Dec 23, steps 2 and 3 below are replaced by the fail-fast ladder in [self-hosting-benchmark.md](../self-hosting-benchmark.md).

1. **Offline CPU recall test (`$0`, `<5 s`):** Add a deterministic unit test running `localise.locate()` (with `REPOMAP`) across all 15 `bench/selfhost/pr_tasks.json` heldout prompts. Gate before any Vast rental: improve recall from `4 ALL / 5 PARTIAL / 6 MISS+EMPTY` to **`>= 10 ALL`, `>= 13 ALL+PARTIAL`, `0 EMPTY`**.
2. **Vast `--hinge` screen (`s42, s43`, `--limit 360`, `~$0.50`):** Compare `REPOMAP` solo and `REPOMAP + AGENTLESS_LOC` against M1 baseline. Target: `median_tools` reduced by `>= 35%`, `median_tests >= 2`, and net positive pass flips.
3. **Full `--heldout` gate (`5 seeds`, `--limit 600`):** Promote default ON only if net positive on `--heldout` with zero regression on single-file tasks.
