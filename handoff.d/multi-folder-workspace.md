# One mentat workspace for all open folders (Dec 25)

The person's idea, tested on Dec 25 (6 of 6 questions, 6 of 6 changes): with two or more folders open, mentat's folder holds a link to each.

- `src/mentat/projects.py` knows the projects directly in mentat's folder. Rules, code map, checks after a change, the edit check, the list
  of failures from before the task and the allow-list work per project. It also helps when mentat starts in a parent folder.
- `mentat --dir A --dir B` opens a folder of links (`src/mentat/links.py`) in `~/.local/share/mentat/workspaces/`. The links are read once.
- The first edit in a project moves its checkout to a `mentat/` branch. Commands that write there do not yet: that comes with the worktrees.
- Two projects' test runs still share one entry in `Workspace.checks_seen`. The PR gate per folder has to split them.
- `localise.locate` and `checks.verify_exports` find nothing through the links yet.
- `src/mentat/worktrees.py`: one chat's worktrees over the projects, with undo points over all. `Workspace` uses them behind
  `many_worktrees`; the conductor, going back in a chat and the panel's undo come next (branch `claude/conductor-worktrees`), and drop that flag.
- `mentat --dir etl --dir frontend` did 6 of 6 changes right with qwen3.8:27b-q3 (evals run 51783063040, plan on branch `claude/project-thread-a9ki2e`).
- Next, one pull request each: the conductor with undo over all, push and PR per folder, and VS Code last.
