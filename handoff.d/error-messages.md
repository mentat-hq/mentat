# Error messages (Jan 1 2027, Claude)
Done: all 31 groups of agy's list (project files, handoff/agy/jan1/messages.md), each checked in the code that shows it.
For the next message that somebody writes:
- Name no cause that the code doesn't know, no command that isn't installed yet at that point (`mentat doctor` during
  setup), and no way around Sietch.
- The page shows only the last line of a failed update or download (`_last` in webengine.py, 300 characters), so the
  reason and the next step stand in one line there.
- `agent._ollama_transient` reads the text of engine errors: "connection", "reset" or "EOF" in one makes mentat wait and try again.
- Left as they were: "NAME is still there: REASON" and "NAME wasn't downloaded: REASON", since the reason now says what to do,
  the short reasons beside a blocked site, and the two SSH messages about a password that nobody can be asked for.
