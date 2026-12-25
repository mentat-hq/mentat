# mentat

**AI coding agent whose model runs on your own computer.**

`mentat` talks to its own llama.cpp server on this computer, never to a cloud model. No account, no telemetry. It uses the internet to download a missing model or an update, and commands you allow can use it too.

---

## Features

- **Local model** — Your chat and code go only to the model server on your computer. Once the model is downloaded, mentat works without internet.
- **Vision-first models** — Paste screenshots directly (`Ctrl+V`) or attach images. mentat picks the model for your graphics card, `qwen3.8:27b-q3` on 16 GB or more.
- **Four permission modes** (`Shift+Tab` cycles the first three):
  - **Ask** — Read-only analysis, code review, and planning.
  - **Edit** — Asks before editing files or running shell commands *(default)*.
  - **Auto** — Auto-applies file edits inside the workspace and runs safe test/lint checks; still asks before arbitrary shell commands.
  - **Hands-off** — Works without asking inside folders you pick; still asks before a write outside them, before it reads credentials, and before a force push.
- **Safety & recovery** — Side-by-side VS Code diff previews, 1-click **Undo**, per-turn **Rollback**, and **Chat History** to resume any past session.
- **Prompt queuing** — Press Enter while `mentat` is computing to queue your next follow-up.
- **Overview** — The inbox icon beside the mode switch opens this chat's work grouped as Waiting on you, Working, Queued and Done. It turns spice with a count when something waits on you.
- **Stats for Nerds** — Live `tok/s` sparkline, circular context ring gauge, GPU/VRAM status, and local all-time history.
- **Local stdio MCP** — Auto-discovers local MCP servers from `.mentat/mcp.json`, `.kiro/settings/mcp.json`, and `.kirocrew/mcp.json`.

---

## Quick Tips

- **Show or hide mentat:** `Ctrl+Alt+B` (it opens in the right side bar). To move it, right-click its title → **Move To**.
- **Search the chat:** `Ctrl+F` in mentat's tab, then Enter for the next match (`Cmd+F` on a Mac).
- **Another model:** mentat picks one for your graphics card. To use another from its list, open mentat's Settings and set **Model**.
- **Slash commands:** `/init`, `/undo`, `/rollback`, `/clear`, `/stats`, `/update`.
- **Update anytime:** Click the `mentat` icon in the panel title bar → **Update mentat**.
