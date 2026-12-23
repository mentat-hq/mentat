# Saying what the person meant (switches MEANS and CHOOSE)

- **Built, both off by default:** `src/mentat/meaning.py`. MEANS: one line on what the person means, shown first and put
  in the worker's brief. CHOOSE: merge, push, delete or format with two or more targets asks first.
- **Panel:** the "Which one?" card, approved Dec 23 with the send arrow in place of "Reply" (also on plain question
  cards). Recipe `scripts/uicheck/recipes/which-one.json`. The CLI asks for the number.
- **Waiting:** the before/after test on odin's GPU. Private script and its keep rule: `~/.cache/mentat/vague-check/ab.py`.
- **Known gap:** after a window reload the card is gone, and the restored chat shows the plain list instead.
