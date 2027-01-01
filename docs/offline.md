# Offline install

## A computer without internet

Each [release](https://github.com/mentat-hq/mentat/releases/latest) has `mentat-offline.tar.gz` (about 5 MB): mentat with its page, the Python packages it needs, and an
installer for Linux and WSL (`install.sh`). On Windows run `install.ps1` in PowerShell: it runs the other one in your default WSL Linux. It needs two more files:

- `mentat-python-x86_64.tar.gz` (about 35 MB) from the same release, mentat's own Python. Put it beside `mentat-offline.tar.gz` and don't unpack it. Other Pythons on the computer stay as they are.
  For another kind of processor there is no such file: copy the folder `~/.local/share/mentat/python` from a computer of that kind where mentat already works, packed with `tar`.
- uv, one file from [its releases](https://github.com/astral-sh/uv/releases). Put it into `~/.local/bin` (inside WSL on Windows).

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
- **With an install or an update:** mentat's own Python 3.14, once. If that fails, the mentat you have stays.
- **When you first need it:** DuckDB for data files, and the drivers of SQL Server and Snowflake.
- **Every 6 hours at most:** the question to GitHub whether a new mentat is out. `mentat config updateCheck off` stops it.

A download that fails names the folder to copy from another computer. There is no switch that stops the downloads. Sietch doesn't
either: it covers the commands that mentat runs, not mentat itself. To block them, use your firewall or your company's network.
