<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/header/icon-dark.svg">
    <img src="docs/header/icon-light.svg" width="96" alt="mentat logo">
  </picture>
</p>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/header/header-dark.svg">
    <img src="docs/header/header-light.svg" width="420" alt="mentat. I compute. You command.">
  </picture>
</h1>

**Your own AI coding helper, running entirely on your computer.**

Ask in plain words, in a window of its own or in your terminal. mentat reads your project, suggests changes, and by
default asks before it edits a file. The AI model runs on your own computer, and mentat sends its
model requests nowhere else. No account, no subscription, no telemetry.

It isn't very good yet. We're working on making it better.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/mentat-dark.png">
  <img src="docs/pictures/mentat-light.png" alt="mentat's window: your projects and chats on the left, the conversation in the middle, the files on the right.">
</picture>

[Latest release](https://github.com/mentat-hq/mentat/releases/latest) · [What changed](https://github.com/mentat-hq/mentat/releases)

## What you can ask

- "What does this file do?"
- "Why is this test failing?"
- "Fix the typo in the error message in `checkout.py`."
- "Add a test for the empty-list case."
- "Explain this error" (with the default model you can paste a screenshot)

## Where it is today

| Works today | Doesn't yet |
|---|---|
| Explaining code | Changes across several files: not properly tested yet |
| Small fixes in one file. It gets these wrong often, so read every change | macOS: setup stops with a message |
| Running with no internet once setup has downloaded the models | Computers without an NVIDIA graphics card, or with under 6 GB on it: setup picks a smaller model, not properly tested yet |

It is slower and less capable than cloud assistants.

## Try it

You need a Windows 11 or Linux computer with an NVIDIA graphics card. It has been tested on two
machines, both with 16 GB of graphics memory. The default model is a 14 GB download.

**Windows:** open PowerShell and paste this. It sets up everything. If Windows asks for a restart, restart and paste it again.

```powershell
irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1 | iex
```

**Linux:** paste this in a terminal. If `mentat` isn't found afterwards, open a new terminal.

```bash
curl -fsSL https://github.com/mentat-hq/mentat/releases/latest/download/install.sh | sh
```

**Then, your first five minutes:** search for **mentat** in your apps, as for any other program, or run `mentat web`. It opens
in a window of its own. On Linux it starts with the computer and loads no model until you write.

To try it on something harmless, run this in a terminal (on Windows, in Ubuntu's):

```bash
mentat demo
```

This opens a small shop whose customers reported three problems. Follow `TRY.md` to hand mentat the reports.
`mentat demo --check` tells which ones are really fixed. The demo lives in its own folder, `~/mentat-demo`, and `mentat demo --reset`
puts it back to the start.

Something not working? Run `mentat doctor`, or see [Install help and repair](docs/install.md).

> Install only from this page. The name `mentat` on PyPI is a different, unrelated tool, so
> `pip install mentat` gets you that one.

## What stays on your computer

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/privacy-dark.svg">
  <img src="docs/diagrams/privacy-light.svg" alt="You, mentat, the AI model and your code are on your computer. Downloads come in from the internet. Commands mentat runs, SSH hosts and AI agents can send data out.">
</picture>

- The model runs on your computer. Model requests go only to your own machine; any other address
  is refused in code, and tests check this.
- mentat itself uses the internet for setup, downloads and `mentat update`, and for pull requests: `mentat try` and
  `mentat pr watch` ask GitHub.
  If a default model is missing, mentat downloads it when its page opens. On
  Windows, `mentat doctor` tests the connection to GitHub and the model registry.
- mentat can work over SSH, only on hosts already in your `~/.ssh/config`. Commands there that only look, such as `ls`, run
  without asking.
- mentat has no MCP support: it ignores `.mcp.json` and other tools' MCP settings, and starts no MCP server.
- A command you let mentat run, such as `git push` or `pip install`, can use the internet like any
  command you type.
- Another AI agent you have installed, such as Claude Code, sends what it reads to its own service. Hands-off doesn't
  start one unless you allow that agent in Settings.
- `mentat offline on` stops mentat's own downloads of models and the engine.
- mentat has no account and sends no telemetry.
- mentat's page answers only this computer and only you: another computer, another account on this one and a website you have
  open are refused, and tests check this.
- A machine that has no internet at all can be set up from files you copy to it: see [Offline install](docs/offline.md).

## Sietch, the protection layer

A model can be wrong, and text it reads can try to trick it. Sietch, named after the hidden rock shelters in *Dune*, is the part of mentat that decides what a command may do and see. Its checks are ordinary code, not another model, so they can't be persuaded.

**Today**
- It is on by default: a command you haven't approved runs in a closed box. Setup and update install the `bubblewrap` package that this needs, and ask for your password only if it is missing. The command can write only in your project, the folders you picked and a few cache folders.
- In that box it can't see your other projects and folders in your home folder, unless the command itself names one. The common browsers, mail and chat apps, mentat's own files and Docker are out of its reach, and it can't see or stop your other running programs.
- It can't use your GitHub sign-in or SSH keys. A plain `git push`, `git fetch` or `gh` command to a repository you trust still works, because mentat runs that one step outside the box.
- It can't change git's hooks and settings, which could start a program later, outside the box.
- A force push, and deleting a repository, release or branch on GitHub, ask every time in every mode that runs commands, where mentat can see them in the command. "Always allow" doesn't skip them.
- In Hands-off, a command that deletes data in a database asks every time: `DROP`, `TRUNCATE` or a `DELETE` without `WHERE` in `psql`, `sqlcmd`, `snow`, `mysql` and similar tools, also when it stands in a SQL file or a pipe. Reading, adding and changing rows doesn't ask, nor do sqlite and duckdb files. A script that connects by itself isn't seen.
- Values from your project's `.env` files are masked in what the model reads. mentat asks before it opens a credentials file itself, such as an SSH key.
- A command that prints a saved password, such as `gh auth token` or `pass show`, asks every time in every mode. A script that reads one isn't seen.
- A git commit or push holding what looks like an API key, a private key or a long random password is stopped. mentat names the file and line, never the value.
- In Hands-off, `curl`, `wget` and similar tools ask before they send data to another computer in the usual ways. A script that sends isn't seen. A plain `curl` to a site you trust doesn't ask: your project's own repositories, taken from its git remotes the first time, and those you add on the card, in Settings or with `mentat sietch sites add harbor.corp:8443`. Adding one is off until you allow it, in Settings under Security or with `mentat sietch trust on`, and that ends after 10 minutes. It can send your project's files, but `.env` and key files still ask.
- In Hands-off, a search, an address or a public post with `gh` that holds a number or an email address from the data mentat read in this chat doesn't run, unless you trust the site or repository. A gist never counts as trusted. It finds exact figures in data files and in what your scripts print, not rounded ones, and not what a script sends itself.

**Doesn't yet**
- Limit the network. A command that runs can reach any site, and programs on this computer that listen on a port.
- Hide what npm or a cloud tool signs in with.
- Work on every Linux computer. Ubuntu 24.04 outside WSL blocks `bwrap`: setup asks before it adds Ubuntu's own rule that allows it. Where another system doesn't let it start, or where the package isn't installed, there is no box, so mentat checks a command's text and asks more often. `mentat sietch` says whether it is on, and `mentat sietch on` installs the package.

It is a safety net, not a guarantee. For data that must never leave, use a computer without internet.

## You stay in control

mentat has four modes. `Shift+Tab` cycles Ask, Edit and Auto. Hands-off has its own button on the page, which asks for the folders; in the terminal you pick it with `/mode` or start with `mentat --hands-off PATH`.

- **Ask**: reads and explains. Changes nothing.
- **Edit** (the default): asks before it edits a file or runs a command. A built-in list runs without asking: test, lint and type-check commands (such as `pytest` or `npm test`), read-only git commands (such as `git status`) and read-only shell commands (such as `grep` and `ls`), and only inside your project. The list grows when you choose "always allow" for a command. Note that `npm test` and similar run whatever your project defines for them.
- **Auto**: edits project files without asking and runs the same list; it asks before other commands. An optional preset, Aggressive, runs most commands inside the project and still asks for risky ones and before it starts another AI agent.
- **Hands-off**: works without asking inside folders you pick. Your home folder and system folders can't be picked, and it still asks before a write outside the picked folders. It also asks before a git push that overwrites or deletes something on the remote, such as `git push --force`, before deleting a repository, a release or a branch on GitHub, and before `curl`, `wget` and similar tools send data to another computer. It doesn't start another AI agent, such as `claude`, because that sends your code out and uses your plan: the step is listed at the end. You can change that in Settings under Security, for each agent by itself, or with `mentat config otherAgents claude=ask` in the terminal (`reject`, `ask` or `allow`). An agent you allow can start others itself. A question that nobody answers within 15 seconds is skipped and listed at the end. Where Sietch's box is on, commands can't write outside those folders. Without it, mentat also asks for any command it can't check.

`docker` and `ssh` run outside Sietch if you allow them, and so does a command you approve on a card.

Where Sietch's box is on, a calculation on your project's files with `awk`, `bc` or a few lines of Python also runs without asking, in a stricter sandbox. It can read only your project (not its `.env`) and the system's programs. It can't write files and has no network.

The page shows a proposed edit as a comparison, and you can undo the last change or roll back the last turn. This puts back the files mentat edited, not what a command did.

---

## For developers

All pages: [documentation](docs/README.md). Found a security problem? [Report it privately](SECURITY.md).

**How it works.** A local model server runs an open-weight model on your GPU. mentat's agent talks to it on localhost only, and
you talk to the agent on mentat's page or in the terminal. An orchestrator talks to you and hands each task to a
worker, whose changes go through mentat's own checks. More in
[ARCHITECTURE.md](ARCHITECTURE.md) and [design decisions](docs/decisions/README.md).

**Everyday commands**

```
mentat                 chat in this folder
mentat web             the same in a window of its own
mentat demo            open the practice project
mentat doctor          check that everything works
mentat models          what fits your machine, what's downloaded
mentat use MODEL       download a model and make it your model
mentat update          install the newest release
mentat offline on|off  download no models and no engine
mentat uninstall       remove mentat; asks about your chats, models and settings
```

More commands and options: [Commands](docs/commands.md), or run `mentat --help`.

**Models.** Setup picks a model that fits your graphics card (`qwen3.8:27b-q3` on 16 GB or more). You can
pick another one from mentat's list: see [Models and download sources](docs/models.md).

**Project rules.** mentat loads the first 3000 characters of `.mentat/rules.md` and of `AGENTS.md` from your project
(without an `AGENTS.md`: `CLAUDE.md`, else `README.md`).
See [Rules and attribution](docs/rules.md).

**Tested on.** Linux with an RTX 4060 Ti 16 GB, and Windows with WSL2 on an RTX A4000 16 GB.
How we measure mentat, including where it fails: [the self-hosting benchmark](docs/self-hosting-benchmark.md).

**Contributing.** [Set up your machine](docs/maintainers.md), then send a pull request.
See also [AGENTS.md](AGENTS.md) and [testing](docs/testing.md).

Free and open source under the [Apache-2.0 licence](LICENSE).
