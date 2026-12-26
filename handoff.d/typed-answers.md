# Answering a waiting worker by typing in the chat

- On main with this PR: `src/mentat/typedanswer.py`. A `task` or `steer` with `re` (the open card's id) answers that card
  if it is a plain yes or no, or any text for a question. Plain code decides, never the model. Passwords, new SSH hosts and
  credentials take a yes only on the card. Without `re` nothing is answered and mentat says what still waits.
- The panel sends `re` when a card is open: its id only if it is the only one, the typing began at least a second after it
  came, and nothing in the box was put there (recalled, restored, a starter, undo); else null. A new worker (`run_start`)
  drops the cards before it. Card ids start at 1 again after a restart: with a leftover card two are open, so none is named.
- Check on the maintainer's PC with `--my-profile`: `scripts/uicheck/recipes/typed-answer.json`. typed-answer-limits is headless only: it
  reads the messages the test page records.
- The full-size terminal chat keeps its question row. The plain fallback takes the same words.
