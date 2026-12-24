# Plan: mentat beside VS Code's own editor, showing its edits live

**Next issue:** slice 1, the `edit` event. Approved from pictures by the person on Dec 24 2026.

**Goal:** people see each change as mentat makes it, in the real editor, without giving up the chat.

## Rules
- mentat uses the editor only while the person isn't using it. No setting.
- One reused diff tab, against the file as it was when the task started. The new side is the real file, so it can be
  typed in. VS Code draws the + and − signs and picks side by side or one column.
- In Auto and Shai-Hulud it follows each finished edit and never takes the keyboard. In Edit the approval card stays.
- It holds once the person opens a file, clicks a row, types in an editor or closes the diff tab. The eye icon gets a dot
  on the next edit. A click on it catches up and follows again.
- With several workers it follows the one whose view is open. None open and two or more running: it holds.
- The eye sits at "Changed" when mentat is wide. In the side bar it is in the mode row beside the Overview icon, and in the
  worker view's header.
- The worker's output is the record: a row per edit with `+N −N`, folded to "Edited 2 files +13 −2". A row, or a file name
  in the report, opens the file's diff at that edit. If the old text is gone, the plain file opens.
- mentat never writes VS Code settings such as `workbench.editor.closeEmptyGroups`.

## Slices
1. S, agent core: the `edit` event `{path, file, old, created, undone, line, added, removed}`, sent after the edit check.
2. 2a, M: following, holding and the eye. The extension keeps the first `old` per file and strips it before the panel.
   2b, S: edit rows, counts, links in the report. Undo, rollback, restored checkpoints and commands send no `edit` event,
   so totals come from the start text against the file on disk.
3. M: a run outlives its view, and a view can attach to a running chat.
4. M: mentat as an editor tab in a locked group, with an Overview tab that always stands on the right.
5. S: remove the read-only file pane, "Open in editor", the two corner buttons, Alt+Shift+B and Alt+M.
6. M: Context as a tab on the right. Needs its own pictures.

## Tests that decide slice 4
- Mid-run: the tab's X, Ctrl+W, Close All and a window reload. The run goes on and the side bar shows it.
- Closing the last file 20 times moves nothing.

If either fails, mentat stays in the side bar with the real editor next to it (slices 1 and 2). The read-only pane still goes.
