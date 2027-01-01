# Install help and repair

## Install and run

**Linux / WSL**

```bash
curl -fsSL https://github.com/mentat-hq/mentat/releases/latest/download/install.sh | sh
```

This installs [uv](https://docs.astral.sh/uv/) if it is missing, downloads the latest release, checks its SHA256 and runs
`mentat setup`. It needs no git. Options for setup go at the end: `... | sh -s -- --yes`. If `mentat` isn't found
afterwards, open a new terminal.

To read the installer first, and run it only if the check says OK:

```bash
release=https://github.com/mentat-hq/mentat/releases/latest/download
curl -fsSLO "$release/install.sh" && curl -fsSLO "$release/SHA256SUMS"
less install.sh
sha256sum --check --ignore-missing SHA256SUMS && sh install.sh
```

**Windows (PowerShell)**

```powershell
irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1 | iex
```

This installs uv if it is missing, then runs `mentat setup` from the latest release. It asks to install git on
Windows only if that release has no wheel or can't be read, or if you picked a branch with `MENTAT_REF`. If winget can't
install git, download it from https://git-scm.com/download/win. The installer checks the release's SHA256 before it
starts setup on Windows, and stops if it differs. The Linux side then downloads the same release over HTTPS. Setup still installs git, tar and curl inside WSL if
they are missing.

On Windows this sets up WSL, then runs the Linux setup inside it and puts mentat in the Start menu. Setup always asks which WSL distro to use, defaulting to an Ubuntu or RHEL-family distro you already have
(Enter keeps it), while still letting you install RHEL (AlmaLinux 10, free and compatible) or Ubuntu alongside it
(`MENTAT_DISTRO=AlmaLinux-10` or an installed distro name picks without asking; `--yes` only skips the question when there is no terminal). If Windows asks for a restart after installing WSL, restart and paste the line that setup shows: it keeps your choice of Linux.

**Check the installer before you run it.** Each release lists the SHA256 of its files. Download the installer, read
it, and run it only if the two hashes are the same:

```powershell
$release = "https://github.com/mentat-hq/mentat/releases/latest/download"
irm "$release/install.ps1" -OutFile install.ps1
irm "$release/SHA256SUMS" -OutFile SHA256SUMS
notepad install.ps1
(Get-FileHash install.ps1).Hash
Select-String install.ps1 SHA256SUMS
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**Repair or start over.** Running the install command again is the repair: it only fills in what is
missing and leaves a working network setup, your models and your Linux user alone. To start over, run
`$env:MENTAT_FRESH=1; irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1 | iex` in
PowerShell, or `mentat setup --fresh` inside Ubuntu. It removes the model setup is
about to download (and downloads it again). You have to type
`fresh` first, and `--yes` does not skip that. It never deletes WSL, your Linux distro, your projects or
other models.

mentat brings its own Python 3.14, the version that it is tested on: uv downloads it once (33 MB) into `~/.local/share/mentat/python`.
Other Pythons on the computer stay as they are, and `mentat uninstall` takes it away again. `mentat update` also fetches the newest 3.14, for its security fixes, if your uv knows it.
If that download fails, mentat stays as it was. You can copy that folder from a computer with the same kind of processor instead. Pack it with `tar`: it holds links, which a USB stick's file system can lose.

Setup also installs the `mentat` command (with `uv tool install`), so afterwards `mentat doctor`,
`mentat demo` and the rest work in a new terminal. There Tab completes its commands, their options and your settings' names, in
bash (with the `bash-completion` package, which Ubuntu has), zsh and fish. For zsh, with its completion turned on (`compinit`), setup adds one line
at the end of your `.zshrc`. If mentat was set up before this, run `mentat setup --app-only` once. `mentat uninstall` takes it away again. `mentat update` installs the
newest release, after checking it against its published SHA256. `mentat update --back` goes back to the release you had
before, with your chats and settings as they are, and so does the arrow beside Version in Settings, App. If mentat doesn't know
the release before, or doesn't start at all, put it in place yourself, here 0.2.1184:
`uv tool install --force --no-cache --link-mode=copy --python 3.14 https://github.com/mentat-hq/mentat/releases/download/v0.2.1184/mentat-0.2.1184-py3-none-any.whl`.
A new mentat is told in the terminal chat's first lines and by a notice on the page. After the
update the page says once which mentat it is now, with sparkles that open what's new. The same sparkles are always beside Settings. For that mentat asks GitHub for the newest version, at most every
6 hours, and for what's new in it when you open that. It sends nothing of yours along, and installs nothing by itself. `mentat config updateCheck off` stops it. Newer code that isn't released yet:
`uv tool install --force --no-cache --link-mode=copy --python 3.14 git+https://github.com/mentat-hq/mentat`.

> **Always install from this repo's URL.** The name `mentat` on PyPI belongs to a different,
> unrelated AI coding assistant, so a bare `uvx mentat` or `pip install mentat` installs that one,
> not this tool.

## What setup does

1. Downloads [llama.cpp](https://github.com/ggml-org/llama.cpp)'s server into your home folder, checked against a pinned checksum. It listens on localhost only, with a `32k` context window on 12 GB+ GPUs (`16k` on smaller/CPU tiers). It asks for sudo only when a common system library is missing.
2. Picks the best model that fits your GPU (`qwen3.8:27b-q3` on GPUs with 16 GB or more, `gemma4:12b` on 12–15 GB, both with Vision) and downloads it.
3. Loads the model once and reports its speed.
4. Puts mentat in your apps: search for "mentat". It opens in a window of its own with Chromium, Chrome or Edge, and as a tab
   in other browsers.
5. Checks the page's port, 6767. If another program has it, setup suggests a free one.
6. On Linux with systemd, starts mentat with the computer, without loading a model. To turn that off: `mentat web --boot off`.
   Windows starts WSL only when it's used, so there the icon starts mentat. WSL then runs until you shut
   Windows down or run `wsl --shutdown`.

After an update mentat's page goes on as the new version by itself, in the same window, unless a chat is busy.

mentat starts in **Edit** mode: it asks before it edits files or runs commands other than tests. It needs no VS Code.

Setup also writes a small demo project with bugs to `~/mentat-demo`.

## Stopping the model server

The server starts with your first message, not with the computer. It unloads the model from the GPU after
10 minutes without requests.

```bash
mentat engine unload               # free the GPU now (or Settings > Models > Free the GPU)
mentat engine stop                 # stop the server; the next message starts it again
```

On WSL, `wsl --shutdown` from Windows stops everything.

## Network

Setup needs these over HTTPS: `github.com` with its download hosts (`*.githubusercontent.com`) for llama.cpp, and
Docker Hub (`registry-1.docker.io`, `auth.docker.io` and the storage hosts it redirects to) for the models.
