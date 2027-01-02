# Commands

```
mentat [--dir PATH] [--model NAME] [--plan] [--sysops] [--auto-edit] [--once] [TASK]   chat in this folder
mentat --dir A --dir B     one chat for several projects, each with its own rules, tests and branch
mentat --hands-off PATH    work without asking inside PATH (repeatable)
mentat --auto-preset NAME  start in Auto mode with this preset: default, aggressive or one of your own
mentat --incognito         don't save this chat
mentat --no-notify         no desktop notification (else a silent one while you're in another app; the terminal must know OSC 99)
mentat -c ["MESSAGE"]     open the folder's last chat, and send it a message
mentat -r [NAME ["MESSAGE"]]   pick an older chat from a list, or open the one with NAME in its title
mentat setup [--tier auto|cpu|small|small+|medium|large] [--model NAME] [--dry-run] [--yes]
                 [--fresh] [--app-only]   --app-only: the entry in your apps, the page's port, the start with the computer
mentat web [--dir PATH] [--no-open]   the chat as a page, for this folder: a window of its own with Chromium, Chrome or Edge, else a tab
mentat web --app           the same without a terminal, as mentat's icon opens it
mentat web --boot on|off   start the page with the computer, or no longer
mentat update              update to the newest release (`mentat try main` runs the newest code beside it)
mentat update --notes      say what's new since the version you had, as What's new on the page
mentat update --notes all|VERSION|WORDS   list all versions, show an older one, or find the versions that say WORDS
                           VERSION can be a newer one that mentat says is out
mentat update --back       go back to the release that was here before the last update
mentat models              tiers, what fits, what's downloaded
mentat demo [--reset|--check]   open a small shop with three bugs to try the agent on; --check: which are fixed
mentat demo --test [--model NAME]   mentat fixes a fresh copy alone, then the check (exit 0 = all fixed)
mentat use MODEL           download a model and switch mentat to it
mentat config [NAME [VALUE]]   show or save your settings; --reset takes one back, `allowCommands --remove COMMAND` one command
mentat config otherAgents AGENT=ask   may Hands-off start this AI agent, such as claude? reject (the default), ask or allow
mentat sietch              is the sandbox around commands on? `sietch on` installs what it needs
mentat sietch sites [add|remove SITE]   the sites mentat may send to; `sietch trust on` allows adding some for 10 minutes
mentat doctor [--speed] [--fix]   check everything; --fix puts mentat back in your apps
mentat doctor --database [SERVER/DATABASE]   in WSL: can mentat read this SQL Server with your Windows sign-in? An ODBC source's name is looked up once
mentat uninstall [--models] [--chats] [--settings]   remove mentat; --ollama: only Ollama and its models
mentat engine [status|start|stop|install|models|get|unload|remove] [NAME]   the model server; unload --force: also mid-reply
mentat try [NUMBER|main]   open one of mentat's own pull requests, or its newest code, beside your mentat; --list shows them
mentat pr watch NUMBER     wait for a pull request of this folder's GitHub project and say how it ended
mentat gpu                 who uses the graphics card now, and what waits
mentat chart FILE          what is in a CSV, TSV or Parquet file, and how to ask for numbers and tests, or why a measurement goes bad
mentat chart --demo        every chart on a made-up file, each with the command that made it
mentat run FILE.mentat     run a saved analysis on its data files or its Snowflake database; --with NAME=VALUE fills in what it asks, --with lots=@lots.txt a list from a file
mentat run FILE.mentat --only "lot=L0001,L0002" "made>=today-30d"   only these rows, by any column of its data; the database filters, so only they travel
mentat run [FOLDER]        list the saved analyses of a folder, each under the menu that it comes from
mentat convert MENU.jsl    turn a JMP script into saved analyses, one for each button of its menu; it asks what the script doesn't say
mentat run FILE.mentat --role ROLE   the first time with a Snowflake database: your browser opens to sign in; --user NAME with --key-file is the way without a browser
mentat loops               started jobs whose result nobody has read yet
```

This is not every option: Tab shows what fits next ([in bash, zsh and fish](install.md)), and `mentat --help` and `mentat COMMAND -h` print the current list.

`mentat uninstall` removes the program, its engine, its icon and its start with the computer. It then asks about the downloaded models,
your chats and your settings, and keeps what you don't say yes to. With `--yes` it asks nothing and deletes only what an option names.

Your settings are in `~/.config/mentat/settings.json`. An option such as
`--model` or `--no-auto-edit` counts for that chat only. mentat always asks before it changes this folder itself.

## In a terminal chat

Type `/` and the commands show in a list, each with a short explanation: up and down move, Tab or Enter puts one in the row, a second
Enter runs it, Escape closes the list. `/help` lists every command and key. The ones you need most: `/mode` (ask, edit, auto, hands-off), `/model`, `/resume` (older chats),
`/undo`, `/rollback`, `/thoughts` (the model's thinking of the last run), `/paste` (a copied picture) and `/clear` (new chat).

`/news` says what an update brought for the terminal, each with what to type. The first chat after an update has a line that points to it.

`/wafer lots.csv 3 thickness_nm` draws wafer 3 of a data file, colored by that column, with the counts for its center, edge and halves. No model is
involved. The wafer and the column can be left out where the file has only one. Where it isn't clear which one you mean, it asks, with a command to copy.
For bins and passes and fails, `pass=1,2` says what good dies have; bin 1 counts as good by itself only if most dies are in it. If dies were
measured more than once, `first`, `last` or `all` says which reading counts. The center is the inner 40% of the map's radius, the edge the outer 15%,
and the dies on a middle line belong to neither half. It doesn't judge whether fails make a pattern: that is for you to see.
Typed on mentat's page, the same command gives the same counts and questions. The map itself is drawn only in the terminal chat.

`/rollback` takes back all that the last request did to the project's files, also what commands changed or deleted, and still
can after you closed mentat ([its limits](security.md)). A file that someone changed since stays as it is.

`/undo run` lists the files that the last run changed, by number. `/undo run 1 3` or `/undo run all` takes them back, `/undo run back all`
brings them again, `/undo run show 1` shows the changed lines, and `@2` is the run before. On the page the button after "Done" does the same.

`/copy` copies the last answer. `/quote` starts your next message with it. `/edit` undoes the last turn and its file
edits at once, like `/rollback`, and puts your message back in the input to change and send again.

You can ask mentat things while it works. An orchestrator answers at once, and its worker goes on in the background. A change
to the task reaches the worker at its next step. In a git repository the worker changes files in its own worktree and branch, so
your files stay as they are, as on the page. `mentat --no-worktrees` lets it work in the folder itself. With
`mentat --no-orchestrator` one agent does everything: a message then waits as "queued" until its next step, and Up takes it back.

`/mode`, `/status`, `/help`, `/news` and `/thoughts` also work during a run, the other commands after it. Ctrl-C stops the run.
Pipes, `TERM=dumb` and windows under 7 rows get plain text without the input box.

## The model server

llama.cpp's server is the only model server ([why](decisions/2026-12-22-llama-cpp-engine.md)). It answers this computer only. mentat
doesn't support pointing a laptop at a remote one: the agent, files and chats would be on the wrong machine. To work on
another computer, connect to it with SSH and run `mentat` there.
