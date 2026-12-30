kind: fixed

Undo and uninstall no longer leave something undone without a word
- Undoing a run says so when git could not save the result.
- `mentat uninstall --chats` also removes the copies that were kept for undo.
- Setup and uninstall change only mentat's own line in your .zshrc, whatever else is in it.
