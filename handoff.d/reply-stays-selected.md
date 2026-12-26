# Streaming replies: only what changed is drawn again

- `ui/src/shared/Markdown.tsx` reads the whole reply on every update, compares it with the page and changes only the nodes
  that differ. Selected text and a code block scrolled sideways stay, in the chat and in a worker's transcript.
- No rule for "this block is finished": a later line can change an earlier one. Reading takes under 1 ms at 20,000 characters.
  Replacing the page's nodes was the slow part.
- Rows in the worker's view count from 1 again for each job, so `Worker.tsx` draws the transcript afresh for another job.
- The chat (`renderStable`) no longer takes a last line that is still empty for a blank line: list items came, went and came back.
- An error keeps the last words said before it.
- Test: `scripts/uicheck/recipes/reply-stays-selected.json`.
- Not faster: one huge table in the chat. The time goes into the table's layout.
