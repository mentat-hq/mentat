# Answering a waiting worker by typing in the chat

- On main with this PR: `src/mentat/typedanswer.py`. A `task` or `steer` with `re` (the open card's id) answers that card
  if it is a plain yes or no, or any text for a question. Plain code decides, never the model. Passwords, new SSH hosts and
  credentials take a yes only on the card. Without `re` nothing is answered and mentat says what still waits.
- Next, extension UI, its own PR: the panel sends `re` only when exactly one card is open and the typing began after it
  appeared, handles `card_answered`, and drops cards that were open before a restart (ids start at 1 again).
- The full-size terminal chat keeps its question row. The plain fallback takes the same words.
