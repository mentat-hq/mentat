# Long Snowflake tables stay long: what the chat will need

No model writes Snowflake queries in mentat (Jan 1 2027): only `mentat run` asks Snowflake, with a query from a person or a JMP script.
So there is no guidance for Qwen yet. `fetched._wide` says one sentence after a slow, very wide query, and docs/mentat-file.md has the numbers.

**When a pull request lets the chat's model write or change a database query, run this first** (Fable's test, no Snowflake needed, under $1):
- 10 requests as a person types them, on a described long table (unit, parameter, value; 5,000 parameters), Qwen, one run each.
- Passes: the query fetches at most 20 columns, has no PIVOT, and its values are right on a small DuckDB copy.
- Without guidance first. 8 or more of 10: no guidance, ever.
- Else the guidance has to reach 9 of 10, with at most one task less correct, and must not stand in the prompts of 10 chats about coding.
- Two tasks that can't be scored: back to Fable.

Also if Qwen's own script pivots that wide in two real chats.

**Tried and dropped (Dec 31 2026):** looking up the role's rights beside the query, not after it. 4 million rows on the real account: median 3.35 s against 3.13 s before; it had to be 0.5 s faster.
