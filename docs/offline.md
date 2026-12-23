# Offline install

## Offline / air-gapped install

Build a self-contained ~96 KB bundle (`dist/mentat-offline.tar.gz`) containing the zero-dependency wheel,
`mentat-agent.vsix`, `install.sh` (Linux/WSL), and `install.ps1` (Windows):

```bash
python3 scripts/build_offline_bundle.py
```

Copy `dist/mentat-offline.tar.gz` to the offline machine, unpack, and run `./install.sh` (or `.\install.ps1` on Windows).

## Offline mode

`mentat offline on|off|status` blocks the model server from the internet. It works on Linux and WSL, needs
sudo, and covers the default Ollama engine only.
