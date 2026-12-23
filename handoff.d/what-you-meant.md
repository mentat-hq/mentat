# Saying what the person meant (switches MEANS and CHOOSE)

- **Built, both off by default:** `src/mentat/meaning.py`. MEANS: one line on what the person means, shown first and put
  in the worker's brief. CHOOSE: merge, push, delete or format with two or more targets asks first.
- **Panel:** the "Which one?" card, approved Dec 23 with the send arrow in place of "Reply" (also on plain question
  cards). Recipe `scripts/uicheck/recipes/which-one.json`. The CLI asks for the number.
- **MEANS result (Dec 23, 36 saved messages, off/on, 3 samples, 216 calls, no errors):** right in 29 of 36 cases both
  ways, wrong thing named in 2 (off) and 3 (on), 85 workers started both ways, same time per call. It fails the keep rule
  (3 net cases gained), so it stays off. Graded by the author, whose sheet didn't fully hide which arm a row came from.
- **Waiting:** the person's choice to drop MEANS or keep it switched off. CHOOSE still needs its own test: 5 of the
  117 saved messages would even be considered.
- **Known gap:** after a window reload the card is gone, and the restored chat shows the plain list instead.
