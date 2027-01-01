# Error messages (Jan 1 2027, Claude)
Agy's list: project files, handoff/agy/jan1/messages.md. Groups 1 to 3, 10 and 15 were done in PR 1741. Groups 4, 6 to 9, 11 to
14, 16 to 20 and 29 to 31 are done since: engine, models, updates, start with the computer, links, files, settings, saved chats.
Next: groups 5 and 21 to 28 (Sietch, approvals, secrets, SSH), a pull request of their own, with a Fable review.
- Its sentences are drafts. Check each in the code: name no cause that the code doesn't know, no command that isn't
  installed yet at that point (`mentat doctor` during setup), and no way around Sietch.
- The page shows only the last line of a failed update or download (`_last` in webengine.py, 300 characters), so the
  reason and the next step stand in one line there.
- `agent._ollama_transient` reads the text of engine errors: "connection", "reset" or "EOF" in one makes mentat wait and try again.
- Left as they were: "NAME is still there: REASON" and "NAME wasn't downloaded: REASON", since the reason now says what to do.
