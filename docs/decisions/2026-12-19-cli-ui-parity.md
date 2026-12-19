# CLI/UI parity is a rule with a registry and a test

Date: 2026-12-19

**Decision:** Anything the CLI can do the VS Code UI must do, and the other way round. A capabilities.json registry plus a test enforces it.

**Why:** A rule in memory gets skipped; a test doesn't.

**Links:** PR 425, issue 415
