kind: fixed

Work in git submodules is kept
- A submodule you just added or moved to another commit is in mentat's copy of the project from the start.
- A copy with changes inside a submodule is no longer deleted as unused.
- `git reset --hard` no longer breaks git in that copy when `submodule.recurse` is on.
