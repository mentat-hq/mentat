# Questions wait while somebody types
- `ui/src/shared/typing.ts` knows the last typed key, whether a text was ended, and whether a button is in sight. Cards (`Field`,
  `acceptKey` in Cards.tsx) and boxes (`keySays` in YesNo.tsx) both ask it, so a new kind of question should too.
- The GitHub box pages its labels with the text: 22 px lines, and a label of two lines never stands on two pages.
- Recipes: typing-goes-on, enter-answers, box-over-message, long-labels.
- Left open: a red box that ignores a first Ctrl+Enter says nothing to a screen reader.
