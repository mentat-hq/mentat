# mentat

**100% local-only AI coding agent for VS Code.**

`mentat` talks exclusively to your local Ollama server (`127.0.0.1:11434`). Zero cloud APIs, zero telemetry, zero outbound network calls at runtime.

---

## Features

- **Local-only by construction** — Hard-locked to `127.0.0.1` / `localhost`. Safe for air-gapped and corporate-firewalled machines.
- **Vision-first models** — Paste screenshots directly (`Ctrl+V`) or attach images. Powered by `gemma4:12b` (30/30 coding benchmark, 72 tok/s, Vision) and `qwen3.5:9b`.
- **Three clear permission modes (`Shift+Tab`)**:
  - **Ask** — Read-only analysis, code review, and planning.
  - **Edit** — Asks before editing files or running shell commands *(default)*.
  - **Auto** — Auto-applies file edits inside the workspace and runs safe test/lint checks; still asks before arbitrary shell commands.
- **Safety & recovery** — Side-by-side VS Code diff previews, 1-click **Undo**, per-turn **Rollback**, and **Chat History** to resume any past session.
- **Prompt queuing** — Press Enter while `mentat` is computing to queue your next follow-up.
- **Stats for Nerds** — Live `tok/s` sparkline, circular context ring gauge, GPU/VRAM status, and local all-time history.
- **Local stdio MCP** — Auto-discovers local MCP servers from `.mentat/mcp.json`, `.kiro/settings/mcp.json`, and `.kirocrew/mcp.json`.

---

## Quick Tips

- **Dock on the right:** Right-click the `mentat` icon → **Move to Secondary Side Bar** (`Ctrl+Alt+B` to toggle).
- **Switch / download models:** Click the model pill at the bottom of the chat composer.
- **Slash commands:** `/ask`, `/edit`, `/compact`, `/rollback`, `/undo`, `/stats`, `/clear`.
- **Update anytime:** Click the `mentat` icon in the panel title bar → **Update mentat**.
