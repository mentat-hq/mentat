# Try a PR window (#320)

- The "mentat dev" window opens on `~/mentat-demo`, never the prod workspace. Offline mode gates list and install.
- Open risk: if `~/mentat-demo` is already open in a prod window (`mentat demo`), VS Code only focuses that window.
  On first use the profile is then not made. A folder used by nothing else would avoid this.
- Not checked: a real `mentat try REF` install on a desktop with VS Code already running.
