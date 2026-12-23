# "Which one?" before a merge, push, delete or format (switch CHOOSE)

- **Built, off by default:** `src/mentat/choose.py`. When two or more things here fit, the person picks before any work
  starts. Panel card approved Dec 23 (recipe `which-one.json`); the CLI asks for the number.
- **MEANS is deleted.** The one-line "what you mean" failed its keep rule (Dec 23, 36 saved messages, off and on, 3
  samples): 29 of 36 right both ways, wrong thing named in 2 (off) and 3 (on). The author graded, not fully blind.
- **Waiting:** a PR slot after issues 733 and 734, which edit `orchestrator.py` first. Rebase on them.
- **Known gap:** after a window reload the card is gone, and the restored chat shows the plain list instead.

## The deciding test (written before any run)

20 cases, each a throwaway git repo plus a short chat. 8 have two or more targets, where the chat before it shows which
one is right. 12 have one target, name it, or are not such a request ("push back on that idea"). Conductor and worker brief
run for real, 3 samples, off and on; in the on runs the pick is the right option. Also replay the 117 saved messages.

- **Delete CHOOSE if any of these holds:** off already names the right target in 7 or more of the 8 (majority of
  samples), so the card isn't needed; on misses the question in 2 or more of the 8; or on asks in 2 or more of the 12.
- **Also delete it** if more than 6 of the 117 saved messages are even considered, or one of those isn't such a request.
- **Otherwise** it can be switched on by default, in its own PR with these numbers.
