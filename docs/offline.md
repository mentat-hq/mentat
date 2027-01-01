# Offline install

## A computer without internet

Each [release](https://github.com/mentat-hq/mentat/releases/latest) has `mentat-offline.tar.gz` (about 2 MB): mentat with its page, the Python packages it needs, and an
installer for Linux and WSL (`install.sh`). On Windows run `install.ps1` in PowerShell: it runs the other one in your default WSL Linux. The computer needs Python 3.11 or newer and uv, which is one file you can copy to it from
[uv's releases](https://github.com/astral-sh/uv/releases). Without uv the installer tries pip, which newer Ubuntu and Debian refuse.
Releases up to v0.2.797 lack the Python packages and stop on a clean computer.
To build it from the code: `python3 scripts/build_offline_bundle.py`.

It doesn't hold the model server or a model. Copy both from a computer where mentat already works: the folders `engine` and
`models` in `~/.local/share/mentat` (inside WSL on Windows). `engine` also holds the drivers of SQL Server and Snowflake, once that computer has read
one of them with the same mentat, kind of processor and version of Python.

The closed box around commands needs the system's `bubblewrap` package: install it the way you install other packages there.
`mentat sietch` says whether the box is on.

## What mentat downloads by itself

- **When its page starts:** mentat's own model engine and default model, if one is missing or a new mentat needs a newer one.
  If that fails while the ones you have work, mentat says so once, tries again after a day at the earliest and keeps using them.
- **With an install or an update:** mentat's own Python 3.14, once. If that fails, the mentat you have stays. The offline bundle above uses the computer's Python instead.
- **When you first need it:** DuckDB for data files, and the drivers of SQL Server and Snowflake.
- **Every 6 hours at most:** the question to GitHub whether a new mentat is out. `mentat config updateCheck off` stops it.

A download that fails names the folder to copy from another computer. There is no switch that stops the downloads. Sietch doesn't
either: it covers the commands that mentat runs, not mentat itself. To block them, use your firewall or your company's network.
