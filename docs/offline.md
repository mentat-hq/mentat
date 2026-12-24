# Offline install

## A computer without internet

**This doesn't work on a clean computer yet** ([issue 950](https://github.com/mentat-hq/mentat/issues/950)): the installer
stops when Python's `prompt-toolkit` package isn't already in uv's cache. The easy way is to run the normal setup while the
computer is online, then take it offline.

Each [release](https://github.com/mentat-hq/mentat/releases/latest) has `mentat-offline.tar.gz` (about 1 MB): mentat itself, the VS Code extension, and an
installer for Linux and WSL (`install.sh`) and for Windows (`install.ps1`). On Windows run both: `install.ps1` in PowerShell for the
extension, `install.sh` inside WSL for mentat itself. The computer needs uv or Python already.
To build it from the code: `python3 scripts/build_offline_bundle.py`.

It doesn't hold the model server or a model. Copy both from a computer where mentat already works: the folders `engine` and
`models` in `~/.local/share/mentat` (inside WSL on Windows).

## Offline mode

`mentat offline on|off|status` stops mentat's own downloads of models and the engine. llama.cpp's server runs as your
user, listens on localhost and has no update check, so there is nothing else to block. Turning it off
also removes the firewall rule that an older mentat made for Ollama (needs sudo).
