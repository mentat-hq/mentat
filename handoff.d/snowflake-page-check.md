# The Snowflake sign-in on mentat's page, on a real account (Jan 1 2027)

`node scripts/uicheck/page_snowflake.mjs [--shots DIR]` opens a `.mentat` file on mentat's own page, headless, signs in with a key file and compares the chart
with what Snowflake itself computes. About 30 seconds. It passed on odin on Jan 1 2027, with both faults below fixed.

- **Needs** a folder with `env` (`ACCOUNT=`, `TEST_USER=`) and `key.p8`: `~/.config/mentat-snowflake-test`, or `MENTAT_SNOWFLAKE_TEST`. The user needs a default role
  and warehouse, and may read `MENTAT_TEST.FAB.WAFERS`. Chromium from elsewhere: `MENTAT_UICHECK_CHROME`. CI has no account, so it is run by hand, after a change to
  `analysispage.py`, `runfile.py`, `snow*.py` or `SignIn.tsx`.
- **It checks** that nothing that could reach Snowflake starts before a real click, a wrong user, a wrong key, the numbers, what is remembered, and that a changed query is
  asked about again. Whether a query went out comes from Snowflake's own list of queries.
- **It hides** the account and the user in what it prints and in pictures. It has a home of its own, so it never touches saved sign-ins.

Found with it:
- A query that changed since the file was opened: Run's question was there for a moment and went away (`openIt`). The pull request about Python's window repairs it. Until then the check stops at its last part, the changed query.
- A wrong user name was told to fix its key. Snowflake gives the same answer for both, so the sentence now names both.

Not tested on the page with a real account: the sign-in in the browser, which needs a person's own click there, and a key file with a password.
