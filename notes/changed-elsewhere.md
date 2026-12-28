kind: fixed

mentat no longer loses changes you make beside it
- When you change a file in another editor, mentat reads it again before it replaces all of it.
- What you save while a command runs is not taken back by an undo.
- A full disk leaves your file as it was, and undo still works after `git init` in a folder of the project.
