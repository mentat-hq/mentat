# Error messages (Jan 1 2027, Claude)
Done: the installers, a missing `uv`, a setup that breaks off, a model download that fails (checksum, Docker Hub's
limit) and `mentat try` with a wrong word now say what to do next. Groups 1, 2, 3, 10 and 15 of agy's list.
Next: the other groups of that list (project files: handoff/agy/jan1/messages.md), in small pull requests.
- Its sentences are drafts. Check each in the code: name no cause that the code doesn't know, no command that isn't
  installed yet at that point (`mentat doctor` during setup), and no way around Sietch.
- The page shows only the last line of a failed update or download (`_last` in webengine.py, 300 characters). When
  `mentat update` stops, that line is "mentat X stays. Run this again...", so the page leaves out the reason. Do that
  with groups 13 and 14.
- Groups 21 to 28 are Sietch, approvals, secrets and SSH: a pull request of their own, with a Fable review.
