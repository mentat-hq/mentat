# Offline install

## Offline / air-gapped install

Build a self-contained ~96 KB bundle (`dist/mentat-offline.tar.gz`) containing the zero-dependency wheel,
`mentat-agent.vsix`, `install.sh` (Linux/WSL), and `install.ps1` (Windows):

```bash
python3 scripts/build_offline_bundle.py
```

Copy `dist/mentat-offline.tar.gz` to the offline machine, unpack, and run `./install.sh` (or `.\install.ps1` on Windows).

## Offline mode

`mentat offline on|off|status` stops mentat's own downloads of models and the engine. llama.cpp's server runs as your
user, listens on localhost and has no update check, so there is nothing else to block. With Ollama as the engine, it also
blocks Ollama's service from the internet (Linux and WSL, needs sudo).
