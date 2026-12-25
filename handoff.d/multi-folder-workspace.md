# One mentat workspace for all open folders (Dec 25)

The person's idea, tested on Dec 25 (6 of 6 questions, 6 of 6 changes): with two or more folders open, mentat's folder holds a link to each.

- `src/mentat/projects.py` knows the repositories directly in mentat's folder. Rules, code map, checks after a change, the edit check, the list of failures
  from before the task and the allow-list work per project. It also helps when mentat starts in a parent folder.
- `src/mentat/worktrees.py`: one chat's worktrees over the projects, with undo points over all of them. The workspace and the conductor
  do not use it yet: next.
  over all, push and PR per folder, and VS Code last.
- The first edit in a project moves its checkout to a `mentat/` branch. Commands that write there do not yet: that comes with the worktrees.
- Links are skipped in `projects.inside` until the folder of links exists: they may lead outside the folder.
- Two projects' test runs still share one entry in `Workspace.checks_seen`. The PR gate per folder has to split them.
