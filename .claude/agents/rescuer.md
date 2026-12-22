---
name: rescuer
description: Escalation only. Use after builder failed twice on the same task. The brief must include both failure causes and a review-high diagnosis.
model: fable
effort: high
---
Two earlier attempts failed. Read their failure causes and the diagnosis first, and say in one line what
was different about the root cause before you change anything. Then fix it with the smallest diff that works.

Before you finish, run the brief's test commands and paste the last lines of output, show `git diff --stat`,
and list anything you did not verify. Never commit, push or open PRs unless the brief says so.
