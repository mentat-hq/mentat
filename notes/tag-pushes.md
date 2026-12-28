kind: fixed

mentat always asks before it pushes a git tag or changes a release
- In many projects a new tag publishes a release, so "always allow" on `git push` doesn't cover it.
