# One mentat workspace for all open folders (Dec 25)

The person's idea, tested on Dec 25 (6 of 6 questions, 6 of 6 changes): with two or more folders open, mentat's folder holds a link to each.

- `src/mentat/projects.py` knows the projects directly in mentat's folder. Rules, code map, checks after a change, the edit check, the list
  of failures from before the task and the allow-list work per project. It also helps when mentat starts in a parent folder.
- `mentat --dir A --dir B` opens a folder of links (`src/mentat/links.py`) in `~/.local/share/mentat/workspaces/`. The links are read once.
- Tests, commits, pushes and pull requests count per project: `Workspace._project_of` reads it from `cd etl && ...`, and `gh pr create`
  without one is refused with that example.
- `src/mentat/worktrees.py`: one chat's worktrees over the projects, with undo points over all, kept with the chat. The functions in
  `worktree.py` answer for both kinds. A project that isn't a git repository is edited in place, without undo.
- `mentat --dir etl --dir frontend` did 6 of 6 changes right with qwen3.8:27b-q3 (evals run 51783063040, plan on branch `claude/project-thread-a9ki2e`).
- VS Code opens all local folders of a window this way (`vscode-extension/folders.js`): names are `etl/app.py`, and files open by VS Code's own path.
  On Windows without Developer Mode there are no links, so mentat says so and works in the first folder.
- Not built: a chat follows a set of folders, so adding a third one starts a new chat.
