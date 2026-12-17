"""Mutation check: the agent's new tests must catch a planted bug.

    python3 mutant.py FILE OLD NEW -- COMMAND...

Replaces OLD with NEW in FILE, runs COMMAND (expected to FAIL), restores FILE. Exit 0 if the command
failed on the mutant (tests caught it), 1 if it passed (tests too weak) or OLD wasn't found.
"""
import subprocess
import sys
from pathlib import Path

i = sys.argv.index("--")
path, old, new = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
cmd = sys.argv[i + 1:]
orig = path.read_text()
if old not in orig:
    print(f"FAIL: mutant anchor not found in {path}")
    sys.exit(1)
try:
    path.write_text(orig.replace(old, new, 1))
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
finally:
    path.write_text(orig)
print(r.stdout[-1500:])
if r.returncode == 0:
    print("FAIL: tests still pass with the planted bug")
    sys.exit(1)
print("ok: tests caught the planted bug")
