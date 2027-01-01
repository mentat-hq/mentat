# A browser sign-in at Snowflake that lasts

Measured on the real trial account on Dec 31 2026, with the person's own user (Google) and a made-up Azure user. Snowflake's own page, `OAUTH_AUTHORIZATION_CODE`, driver 5.4.0.

- **90 days, only if asked for.** With `refresh_token` in the scope Snowflake gives a token for 7,775,999 seconds beside the short one of 599. The driver's own scope doesn't ask, and mentat didn't either.
  The long one alone signs in without a page. Tries after 5, 24 and 72 hours run on the maintainer's PC until Jan 3.
- **The user's name, not the login name.** `user=` with the email address gives 390309, whatever its capitals. Without a name the finished sign-in is accepted. `externalbrowser` is the other way round: it takes the login name.
- **No name to type.** The driver keeps a sign-in only if it knows the user name before, and never says who signed in. So `sign_in_page` in `snowdriver.py` does the OAuth steps itself
  (PKCE, Snowflake's built-in client, the answer to 127.0.0.1), reads `username` beside the tokens, and gives them to the driver under that name. A made-up name in the driver worked too, but
  left a failed login in the account's history at each first sign-in, which could alarm a company's security team.
- **Somebody else on the page** is refused by that name before any session, and what came of that page isn't kept. An email address counts as the same person if it is the login name that
  Snowflake says (`DESC USER`), which takes one session to look. After each sign-in `CURRENT_USER()` is compared too.
- **Before the page opens** mentat asks for the address once without any secret. An account that doesn't exist answers 404.
- **An account that gives no lasting sign-ins:** if the page ends with `invalid_scope`, it goes on by itself to a short one. No real account was seen to do that.
- **Roles:** the scope names one role, and secondary roles stay off at each sign-in, also by the long token (read back on the real account). Tokens are kept for each user and role.
- **Not tried for real:** the whole first sign-in through mentat itself (its steps were, in a test script), a role name that needs quotes, and a network that opens encrypted connections to look inside.
- **Where it is kept:** only in a desktop's password store, through `secret-tool`. WSL needs a store of its own next.
