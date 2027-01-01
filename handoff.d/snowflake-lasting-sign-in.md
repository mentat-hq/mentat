# A browser sign-in at Snowflake that lasts

Measured on the real trial account on Dec 31 2026, with a Google and an Azure sign-in on Snowflake's own page, `OAUTH_AUTHORIZATION_CODE`, driver 5.4.0.

- **90 days, only if asked for:** `refresh_token` in the scope gives a token for 7,775,999 s beside the short one of 599. It alone signs in without a page, with secondary roles off.
  After 5 hours it worked for both. Tries after 24 and 72 hours run until Jan 3.
- **The user's name, not the login name:** `user=` with the email address gives 390309. `externalbrowser` is the other way round.
- **No name to type:** the driver never says who signed in, and keeps nothing without a name. So `sign_in_page` in `snowdriver.py` does the OAuth steps (PKCE, built-in client, answer to
  127.0.0.1), reads `username` beside the tokens and hands both to the driver. A made-up name worked too, but left a failed login in the account at each first sign-in.
- **Somebody else on the page** is refused, and nothing of theirs is kept. An email address counts if it is the login name that `DESC USER` shows.
- **The driver drops a good lasting token** when a proxy or a hotel's network answers in Snowflake's place (403 or 200 with HTML). mentat keeps it until a new one comes.
- **If the page ends with `invalid_scope`,** it goes on to a short sign-in. No real account was seen to do that.
- **Not tried for real:** a role name that needs quotes, and a network that opens encrypted connections.
- **Kept** only in a desktop's password store, through `secret-tool`. WSL needs a store of its own next.
