# A browser sign-in at Snowflake that lasts

Measured on the real trial account on Dec 31 2026, with the person's own user (Google) and a made-up Azure user. Snowflake's own page, `OAUTH_AUTHORIZATION_CODE`, driver 5.4.0.

- **90 days, only if asked for.** With `refresh_token` in the scope Snowflake gives a token for 7,775,999 seconds beside the short one of 599. The driver's own scope doesn't ask, and mentat didn't either.
  The long one alone signs in without a page. Tries after 5, 24 and 72 hours run on the maintainer's PC until Jan 3.
- **The user's name, not the login name.** `user=` with the email address gives 390309, whatever its capitals. Without a name the finished sign-in is accepted. `externalbrowser` is the other way round: it takes the login name.
- **No name to type.** The driver keeps a sign-in only if it has a user name, so mentat gives it one that nobody has. Snowflake refuses that, and the driver has kept the tokens before. mentat then
  signs in with the short token, asks `CURRENT_USER()`, and keeps the tokens under that name. So the first sign-in leaves one failed login of `mentat-first-sign-in` in the account's login history.
  The order is the driver's own: `tests/snowflake_check.py` shows it if a newer driver changes it.
- **Somebody else on the page** is refused, and what came of that page isn't kept. An email address counts as the same person if it is the login name that Snowflake says (`DESC USER`).
- **Roles:** the scope names one role, and secondary roles stay off at each sign-in, also by the long token (read back on the real account). Tokens are kept for each user and role.
- **Not tried for real:** the whole first sign-in through mentat itself, and a role name that needs quotes.
- **Where it is kept:** only in a desktop's password store, through `secret-tool`. WSL needs a store of its own next.
