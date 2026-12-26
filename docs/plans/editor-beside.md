# Plan: mentat beside VS Code's own editor, showing its edits live

**Built:** all but 2b, the edit rows in the worker's output (no issue filed). Approved from pictures by the person on Dec 24 2026.

**Goal:** people see each change as mentat makes it, in the real editor, without giving up the chat.

## Rules
- mentat uses the editor only while the person isn't using it. No setting.
- One reused diff tab, against the file as it was when the task started. The new side is the real file, so it can be
  typed in. VS Code draws the + and − signs and picks side by side or one column.
  A new file opens as it is, since a diff against nothing starts with an empty red line.
- In Auto and Hands-off it follows each finished edit and never takes the keyboard. In Edit the approval card stays.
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
3. M: a run outlives its view, and a view can attach to a running chat. The agent keeps the run (`runlog.py`): a new view
   sends `attach` and gets the chat and the run's events so far. Closing the window still ends it, `continue` picks it up.
4. M: mentat as a pinned editor tab in a locked group, with files and Details to its right.
   4a the tab, its return after a reload, the tests below. 4b one helper that opens everything beside mentat, also the ssh
   and run terminals and the log. 4c the start: every window opens with mentat big on the left over the full height (62% of
   the editor area, half with several columns of files), and files that are open stand to its right in the columns and rows
   they had. Only a window without a folder that shows a loose file, such as a commit message, is left alone. A tab the
   person closes stays closed until the next start; a window reload brings the chat back, without Details. No VS Code setting is written.
   With nothing open mentat has the whole width. Only a click of the person opens the right side, in one step at VS Code's
   half; an edit of mentat then waits with a dot on the eye. Once the right side is open, edits show there by themselves.
   Overview opens a tab called "Details" there, with mentat's row (Overview, Context, Hosts).
5. The maximized side bar is only a wide side bar: its file list, read-only file pane, chat list, corner buttons, Alt+Shift+B
   and Alt+M are gone. Alt+B opens mentat's section in VS Code's Explorer.
6. S/M: the list of chats is a section of VS Code's Explorer ("mentat", `chats.js`), above the files: New chat, Search,
   Ghost chat, Overview, Settings, then the chats by day. The tab has no list and no icons of its own; with the section out
   of view one icon there brings it back. mentat puts it on top once, on its first start, and VS Code draws that order from
   the next start on. After that it stays where the person puts it. mentat never closes the Explorer.
   VS Code shares the height by weight: `initialSize` counts only in a container of mentat's own, so the section is listed there
   and moved once (`vscode.moveViews`). With the weight the files have (80) both get about half in new folders and where the update arrives. In
   another folder that VS Code knows it gets its least height until a drag, or a click on the files' header.
7. S: a faint button in the corner of mentat's tab that touches the code swaps chat and code ("mentat: Swap Sides"). Each
   keeps its width, new files open on the code's side, and the side stays. With files stacked in rows it isn't offered.

## Tests that decide slice 4
- Passed on Dec 24 2026, VS Code 1.151.1, clean profile and the person's own on their PC: the message box moved in 0 frames while
  a file, a diff and an editor terminal opened, over 20 last-file closes and on Close All. The bottom panel takes height
  while it is open, and Explorer takes width; VS Code offers no way around that.
- Passed on Dec 24 2026 in the cloud (clean profile): the start with nothing open, with VS Code's Welcome page, one file,
  several columns, rows, unsaved text and a 1000 px window; two editor columns; a window reload; closing the tab; a narrow tab with Explorer open. VS Code's logo shows
  1.2 to 1.6 s on a first start, until extensions run. Later starts bring the tabs back at once.
- Open: mid-run, the tab's X, Ctrl+W, Close All and a window reload. The run goes on and the side bar shows it.

If either fails, mentat stays in the side bar with the real editor next to it (slices 1 and 2).
