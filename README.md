<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/header/header-dark.svg">
    <img src="docs/header/header-light.svg" width="560" alt="mentat. I compute. You command.">
  </picture>
</h1>

**Your own assistant for data analysis and code, running entirely on your computer.**

Ask about a data file or a project in plain words, in a window of its own or in your terminal. mentat is built first for engineers
who look for the cause of a bad measurement, and whose data may not go to a cloud service. The AI model runs on your own computer, and
mentat sends its model requests nowhere else. No account, no subscription, no telemetry. What can still reach the internet is
[listed below](#what-stays-on-your-computer).

mentat is young. Today it helps most with statistics and charts from your data files, with explaining code, and with small fixes. It still
makes mistakes, so check its work before you rely on it.

[Latest release](https://github.com/mentat-hq/mentat/releases/latest) · [What changed](https://github.com/mentat-hq/mentat/releases) · [Install](#try-it)

Needs Windows 11 or Linux. Tested on NVIDIA graphics cards with 16 GB of memory.

## Analyze your data

The films show mentat itself, on a made-up file of 400 tablet batches. In the first one the AI model needed a minute and a half on a 16 GB
graphics card, and that wait plays ten times as fast.

### Ask why something goes bad

<img src="docs/pictures/ask-data.webp" alt="In mentat's chat somebody asks why the hardness in tablets.csv goes bad. mentat answers that it runs 5.91 lower with dryer D2, and a click opens a control chart of D2, which drops from about October.">

1. In a terminal, go to the folder with your data file and type `mentat web`. On Windows use Ubuntu's terminal, where your `C:` drive is `/mnt/c`.
   mentat reads CSV, TSV, Parquet and JMP tables (`.jmp` from JMP 12 on, without JMP).
2. Ask, and name the file: "Why is the hardness in `tablets.csv` going bad?"
3. Click the chart under the answer. If another one would show it better, ask for that, or build it yourself as below.

The AI model chooses what to look at. mentat's own code then picks the test, such as an ANOVA, works out the numbers and says what the p
value means. If the model wrote a script of its own instead, the numbers are that script's, so check them.

### Build a chart yourself

<img src="docs/pictures/chart-builder.webp" alt="The Chart Builder: hardness, date and dryer are dragged onto an empty chart, which becomes a trend with box plots and a p value.">

Open a data file and press its chart button. Drag columns onto the chart, or click them, and the chart follows, with a p value where it compares groups. It makes
trends with box plots, lines, scatter plots, histograms, bars and control charts. You can filter, and split into one chart per value. No AI
model takes part.

### Bring your JMP scripts

<img src="docs/pictures/jmp-script.webp" alt="In a terminal, mentat convert turns a JMP script with two buttons into two saved analyses, and mentat run draws the first one as box plots with its ANOVA.">

```
mentat convert review.jsl                 one saved analysis for each button of the script's menu
mentat run hardness-by-dryer.mentat       run one, as often as you like
```

Type these in a terminal of your computer (on Windows, Ubuntu's). The Terminal inside mentat's window can't run them yet, but the
window itself runs a saved analysis: open the `.mentat` file there and press Run.

JMP isn't needed: mentat reads the script as text and never runs it, and no AI model takes part. It asks what the script doesn't say, and
lists what it had to leave out. A saved analysis can also read Snowflake and SQL Server, or join the two.

## Work on code

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/mentat-dark.png">
  <img src="docs/pictures/mentat-light.png" alt="mentat's window: the project and its changed file on the left, the chat in the middle, the change itself on the right.">
</picture>

mentat reads your project, suggests changes, and by default asks before it edits a file. Try:

- "What does this file do?"
- "Why is this test failing?"
- "Fix the typo in the error message in `checkout.py`."
- "Explain this error" (with the default model you can paste a screenshot)

## Where it is today

| Works today | Doesn't yet |
|---|---|
| Statistics and charts from your data files, tested mostly on made-up data | Excel files: save them as CSV first |
| The Chart Builder, and charts beside the chat | Converting JMP scripts in its window, or a first sign-in to SQL Server there: use a terminal of your computer |
| JMP scripts made of common commands become saved analyses, and mentat lists what it left out. What they give was never compared with JMP itself | Changes across several files: not properly tested yet |
| Saved analyses in its window or a terminal, from data files, Snowflake, SQL Server or a Python script of yours. mentat only reads from databases | macOS: setup stops with a message |
| Explaining code | Graphics cards under 16 GB, or none: setup picks a smaller model, not properly tested yet |
| Small fixes in one file. It gets these wrong often, so read every change | |
| Running with no internet once the models and tools it needs are downloaded | |

Cloud assistants are faster and can do more. With mentat, the model and your data stay with you.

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

To try it on something harmless, run one of these in a terminal of your computer (on Windows, Ubuntu's):

```bash
mentat chart --demo
mentat demo
```

The first draws six kinds of charts from a made-up file. The second opens a small shop whose customers reported three problems. Follow `TRY.md` to hand mentat the reports.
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
  gets what's new in it when you open that, and installs none by itself. Settings, App turns that question off.
- **Your data files** stay on your computer, and so do rows from Snowflake or SQL Server. mentat keeps a working copy in
  `~/.local/share/mentat/data` until 30 days after its last use. A command that it runs can still reach the internet, see the next lines.
- **Commands it runs**, such as `git push` or `pip install`, can use the internet like any command you type.
- **Other AI agents** you have installed, such as Claude Code, send what they read to their own service. Hands-off starts none unless
  you allow it in Settings.
- **Only you get in:** its window refuses other computers, other accounts on this one and websites you have open.
- **No internet?** mentat works without it once its model is there, and DuckDB for data files (25 MB, fetched with your first question about one). [Offline install](docs/offline.md) sets up a computer that has none.

## You stay in control

You choose how much mentat may do. `Shift+Tab` cycles the first three modes, and Hands-off has its own button (in the terminal: `/mode`).

- **Ask** reads and explains. It changes nothing.
- **Edit** (the default) asks before it edits a file, and before commands outside a built-in list such as `pytest` and `git status`.
- **Auto** also edits project files without asking. Commands ask as in Edit.
- **Hands-off** works without asking inside folders you pick. It still asks before risky steps, such as a force push or deleting data in a database.

You see each edit as a comparison. You can undo the last edit or roll back the whole turn. That puts back the files mentat edited,
not what a command did.

## Sietch, the protection layer

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/safer-dark.svg">
  <img src="docs/diagrams/safer-light.svg" alt="Your data, mentat and the AI model are on your computer. Sietch runs unapproved commands in a closed box, waits for a yes before risky steps, stops likely keys and passwords at commit and push, and in hands-off mode keeps private values out of web searches. A network limit is built but off, so commands can still use the network.">
</picture>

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

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/goal-dark.svg">
  <img src="docs/diagrams/goal-light.svg" alt="On today: the AI on the computer, a closed box, a person's yes, likely keys stopped, private values in hands-off mode. Deciding now: a network limit by January 9, and no network after reading outside text by January 10. Next: private values by column, your own word list, private values in commits, a log of what was stopped. Then a public test against Bedrock. The goal is to protect company data better than Bedrock and prove it, which is not a claim today.">
</picture>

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
mentat chart FILE      what's in a data file, and how to ask for its charts
mentat convert X.jsl   turn a JMP script into saved analyses
mentat run X.mentat    run a saved analysis
mentat doctor          check that everything works
mentat models          what fits your machine, what's downloaded
mentat update          install the newest release; --back returns to the one before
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
