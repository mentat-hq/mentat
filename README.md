<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/header/header-dark.svg">
    <img src="docs/header/header-light.svg" width="560" alt="mentat. I compute. You command.">
  </picture>
</h1>

**Your own AI coding helper, running entirely on your computer.**

Ask in plain words, in a window of its own or in your terminal. mentat reads your project, suggests changes, and by
default asks before it edits a file. The AI model runs on your own computer, and mentat sends its
model requests nowhere else. No account, no subscription, no telemetry.

It isn't very good yet. We're working on making it better.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/mentat-dark.png">
  <img src="docs/pictures/mentat-light.png" alt="mentat's window: the project and its changed file on the left, the chat in the middle, the change itself on the right.">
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
| Running with no internet once setup has downloaded the models | Graphics cards under 16 GB, or none: setup picks a smaller model, not properly tested yet |
| Reading and editing files in its own window | Charts in its own window: it answers there in words, and draws only in the terminal |
| Statistics and charts from your data files (CSV, TSV, Parquet, JMP tables), tested mostly on made-up data | |

It is slower and less capable than cloud assistants.

## Try it

You need Windows 11 or Linux. The default model has been tested only on NVIDIA graphics cards with 16 GB of memory, where it is a
14 GB download.

Setup may ask for your password to install one system package. It stops where mentat can't protect the computer, and says what to
update: on Ubuntu 24.04 often a newer kernel, on Windows `wsl --update`.

**Windows:** open PowerShell and paste this. It sets up everything. If Windows asks for a restart, copy the
line that setup shows, restart, and paste it.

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
`mentat demo --check` tells which ones are really fixed, and `mentat demo --reset` starts it over.

Something not working? Run `mentat doctor`, or see [Install help and repair](docs/install.md).

> Install only from this page. The name `mentat` on PyPI is a different, unrelated tool, so
> `pip install mentat` gets you that one.

## What stays on your computer

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/privacy-dark.svg">
  <img src="docs/diagrams/privacy-light.svg" alt="You, mentat, the AI model and your code are on your computer. Downloads come in from the internet. Commands mentat runs, SSH hosts and AI agents can send data out.">
</picture>

- **The model** runs on your computer. mentat refuses to send model requests to any other address.
- **mentat itself** uses the internet for setup, downloads, updates and pull requests. It asks GitHub whether a newer version is out,
  gets what's new in it when you open that, and installs none by itself.
- **Commands it runs**, such as `git push` or `pip install`, can use the internet like any command you type.
- **Other AI agents** you have installed, such as Claude Code, send what they read to their own service. Hands-off starts none unless
  you allow it in Settings.
- **Only you get in:** its window refuses other computers, other accounts on this one and websites you have open.
- **No internet?** `mentat offline on` stops its model downloads and that question. [Offline install](docs/offline.md) sets up a
  computer that has none.

## You stay in control

You choose how much mentat may do. `Shift+Tab` cycles the first three modes, and Hands-off has its own button (in the terminal: `/mode`).

- **Ask** reads and explains. It changes nothing.
- **Edit** (the default) asks before it edits a file, and before commands outside a built-in list such as `pytest` and `git status`.
- **Auto** also edits project files without asking. Commands ask as in Edit.
- **Hands-off** works without asking inside folders you pick. It still asks before risky steps, such as a force push or deleting data in a database.

You see each edit as a comparison. You can undo the last edit or roll back the whole turn. That puts back the files mentat edited,
not what a command did.

## Sietch, the protection layer

A model can be wrong, and text it reads can try to trick it. Sietch, named after the hidden rock shelters in *Dune*, decides what a
command may do and see. Its checks are ordinary code, not another model, so they can't be persuaded.

**Today**
- A command you haven't approved runs in a closed box. It writes only in your project, the folders you picked and a few caches.
- In the box it can't see your other projects, unless the command itself names one.
- A force push, and deleting a repository, release or branch on GitHub, ask every time.
- A commit or push with what looks like a key or a password is stopped.
- Values from your project's `.env` are masked in what the model reads.

**Doesn't yet**
- Limit the network: a command that runs can reach any site.
- Limit a command you approve on a card: it runs outside the box, with your rights.
- Work on every Linux computer. Setup tests it for real and stops where it doesn't hold. `mentat doctor` runs that test again.

It is a safety net, not a guarantee. For data that must never leave, use a computer without internet.
[Security](docs/security.md) has every rule with the code and the test behind it.

---

## For developers

All pages: [documentation](docs/README.md). Found a security problem? [Report it privately](SECURITY.md).

**How it works.** An orchestrator talks to you and hands each task to a worker, whose changes go through mentat's own checks. Both use
one open-weight model on your computer. More in [Architecture](ARCHITECTURE.md), [Code map](docs/code-map.md) and
[Decisions](docs/decisions/README.md).

**Everyday commands**

```
mentat                 chat in this folder
mentat web             the same in a window of its own
mentat demo            open the practice project
mentat doctor          check that everything works
mentat models          what fits your machine, what's downloaded
mentat use MODEL       download a model and make it your model
mentat update          install the newest release; --back returns to the one before
mentat offline on|off  download no models and no engine
mentat uninstall       remove mentat; asks about your chats, models and settings
```

More commands and options: [Commands](docs/commands.md), or run `mentat --help`.

**Models.** Setup picks a model that fits your graphics card (`qwen3.8:27b-q3` on 16 GB or more). You can
pick another one from mentat's list: see [Models and download sources](docs/models.md).

**Project rules.** mentat reads `.mentat/rules.md` and `AGENTS.md` from your project: see [Rules and attribution](docs/rules.md).

**Tested on.** Linux with an RTX 4060 Ti 16 GB, and Windows 11 with WSL2 in a virtual machine
without a graphics card, running a small model.
How we measure mentat, including where it fails: [the self-hosting benchmark](docs/self-hosting-benchmark.md).

**Contributing.** [Set up your machine](docs/maintainers.md), then send a pull request.

Free and open source under the [Apache-2.0 licence](LICENSE).
