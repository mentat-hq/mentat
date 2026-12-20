-- DuckDB views over mentat's local JSONL trace files and bench summary.json results (#510).
-- Usage: duckdb -init bench/analysis/views.sql
-- JSONL/JSON files remain the source of truth; any .duckdb file is a throwaway cache.
-- Set MENTAT_TRACES_GLOB to override the default user traces glob (e.g. bench traces).

CREATE OR REPLACE VIEW runs AS
SELECT *
FROM read_json_auto(
    coalesce(nullif(getenv('MENTAT_TRACES_GLOB'), ''), getenv('HOME') || '/.local/share/mentat/traces/*.jsonl'),
    format = 'newline_delimited',
    union_by_name = true,
    ignore_errors = true
);

CREATE OR REPLACE VIEW bench_runs AS
SELECT *
FROM read_json_auto(
    getenv('HOME') || '/.cache/mentat-bench/traces/*.jsonl',
    format = 'newline_delimited',
    union_by_name = true,
    ignore_errors = true
);

CREATE OR REPLACE VIEW turns AS
SELECT
    run_id,
    parent_id,
    task_id,
    source,
    model,
    role,
    outcome,
    "end",
    t.idx AS turn_idx,
    prompt_chars[t.idx] AS prompt_chars,
    prompt_tokens[t.idx] AS prompt_tokens,
    prompt_eval_ms[t.idx] AS prompt_eval_ms,
    eval_tokens[t.idx] AS eval_tokens,
    eval_ms[t.idx] AS eval_ms,
    done_reasons[t.idx] AS done_reason
FROM runs,
     generate_series(1, CAST(turns AS BIGINT)) AS t(idx)
WHERE turns > 0;

CREATE OR REPLACE VIEW reviews AS
SELECT
    run_id,
    parent_id,
    task_id,
    source,
    "end",
    unnest(reviews) AS review
FROM runs
WHERE len(reviews) > 0;

CREATE OR REPLACE VIEW bench_tasks AS
SELECT
    filename AS summary_path,
    agent,
    model,
    commit,
    unnest(results) AS task
FROM read_json_auto(
    [
        getenv('HOME') || '/.cache/mentat-bench/results/*/summary.json',
        getenv('HOME') || '/.cache/mentat-bench/results/*/*/summary.json'
    ],
    union_by_name = true,
    filename = true,
    ignore_errors = true
);

CREATE OR REPLACE VIEW experiments AS
SELECT *
FROM read_json_auto(
    coalesce(nullif(getenv('MENTAT_BENCH_DIR'), ''), getenv('HOME') || '/.cache/mentat-bench') || '/experiments.jsonl',
    format = 'newline_delimited',
    union_by_name = true,
    ignore_errors = true
);

CREATE OR REPLACE VIEW milestones AS
SELECT *
FROM read_json_auto(
    'bench/milestones.jsonl',
    format = 'newline_delimited',
    union_by_name = true,
    ignore_errors = true
);
