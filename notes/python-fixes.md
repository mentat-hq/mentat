kind: better

An update also brings Python's security fixes
mentat runs on a Python 3.14 of its own. `mentat update` now fetches the newest one that your uv knows.
- If that download fails, the update goes on and says so.
- It also removes old Pythons that nothing uses any more, 100 MB each.
