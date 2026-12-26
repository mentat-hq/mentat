# Offline install

## A computer without internet

Each [release](https://github.com/mentat-hq/mentat/releases/latest) has `mentat-offline.tar.gz` (about 2 MB): mentat itself, the Python packages it needs, the VS Code extension, and an
installer for Linux and WSL (`install.sh`) and for Windows (`install.ps1`). On Windows run both: `install.ps1` in PowerShell for the
extension, `install.sh` inside WSL for mentat itself. The computer needs Python 3.11 or newer and uv, which is one file you can copy to it from
[uv's releases](https://github.com/astral-sh/uv/releases). Without uv the installer tries pip, which newer Ubuntu and Debian refuse.
Releases up to v0.2.797 lack the Python packages and stop on a clean computer.
To build it from the code: `python3 scripts/build_offline_bundle.py`.

It doesn't hold the model server or a model. Copy both from a computer where mentat already works: the folders `engine` and
`models` in `~/.local/share/mentat` (inside WSL on Windows).

The closed box around commands needs the system's `bubblewrap` package: install it the way you install other packages there.
`mentat sietch` says whether the box is on.

## Offline mode

`mentat offline on|off|status` stops mentat's own downloads of models and the engine. llama.cpp's server runs as your
user, listens on localhost and has no update check, so there is nothing else to block. Turning it off
also removes the firewall rule that an older mentat made for Ollama (needs sudo).
