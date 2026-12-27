# The switch from mentat's VS Code extension to its page, with a real VS Code on Windows and mentat in WSL: does the update move what
# VS Code has, and take the extension out on both sides? The same without a real VS Code: scripts/switch_check.py.
# Runs after "mentat in a new Ubuntu" of .github/workflows/wsl-page.yml (user t, checkout in ~/mentat). Only for a computer that is thrown away.
param([string]$old = "090458bb741d87a27135418a72a9731d66da307f")
$ErrorActionPreference = "Stop"
$env:WSL_UTF8 = "1"
$distro = "Ubuntu-24.04"
$bad = 0
function Check($yes, $what) { if ($yes) { "ok   $what" } else { "FAIL $what"; $script:bad++ } }
# In a file: on a command line PowerShell, wsl and bash would each read the quotes and the $ their own way
function Linux($command) {
  [IO.File]::WriteAllText("C:\Users\Public\do.sh", "exec < /dev/null 2>&1`n$command`n")
  (wsl -d $distro -u t --cd ~ -- bash -l /mnt/c/Users/Public/do.sh) -join "`n"
}

$setup = "$env:TEMP\vscode.exe"
$ProgressPreference = "SilentlyContinue"
Invoke-WebRequest "https://update.code.visualstudio.com/latest/win32-x64-user/stable" -OutFile $setup -UseBasicParsing
Start-Process $setup -Wait -ArgumentList "/VERYSILENT", "/NORESTART", "/MERGETASKS=!runcode"
$bin = "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin"
Check (Test-Path "$bin\code.cmd") "VS Code is on Windows"
$env:Path += ";$bin"
# A native program's stderr is an error to PowerShell 5.1 when it is redirected, so cmd joins the two
function Code($words) { (cmd /c "`"$bin\code.cmd`" $words 2>&1") -join "`n" }
Code "--install-extension ms-vscode-remote.remote-wsl --force"

# What the person set there, before the old mentat looks
$user = "$env:APPDATA\Code\User"
New-Item -ItemType Directory -Force $user | Out-Null
$settings = "{`n  // mine`n  `"mentat.model`": `"qwen3.5:9b`",`n  `"mentat.autoEdit`": true,`n  `"mentat.allowCommands`": [`"make test`"],`n  `"editor.fontSize`": 14`n}`n"
[IO.File]::WriteAllText("$user\settings.json", $settings)

# mentat as it was, in WSL and once more on Windows itself
Linux "uv tool install --quiet --force git+file:///home/t/mentat@$old"
Linux "mentat --version; mentat update --ext-only"
Check ((Linux "code --list-extensions") -match "mentat\.mentat-agent") "the old mentat put its extension into VS Code in WSL"
$vsix = (Linux "cp `$(find ~/.local/share/uv/tools/mentat -name '*.vsix' | head -1) /mnt/c/Users/Public/mentat.vsix && echo done")
Code "--install-extension C:\Users\Public\mentat.vsix --force"
Check ((Code "--list-extensions") -match "mentat\.mentat-agent") "and into the one on Windows"

# What the extension keeps there
$fill = @'
import json, sys
from pathlib import Path
sys.path.insert(0, "/home/t/mentat/scripts")
import takeout_home as t
user, work = Path(sys.argv[1]), Path.home() / "etl"
work.mkdir(exist_ok=True)
(user / "globalStorage/state.vscdb").unlink(missing_ok=True)
t._db(user / "globalStorage/state.vscdb", {t.ID: {"mentat.pinnedStarters": ["tests"]}})
t._db(user / "workspaceStorage/a1/state.vscdb", {t.ID: {"mentat.mode": "ask"}})
(user / "workspaceStorage/a1/workspace.json").write_text(json.dumps({"folder": f"vscode-remote://wsl%2B{sys.argv[2].lower()}{work}"}))
'@
[IO.File]::WriteAllText("C:\Users\Public\fill.py", $fill)
Linux "python3 /mnt/c/Users/Public/fill.py `"`$(wslpath '$user')`" $distro"
$chat = '{"messages": [{"role": "user", "content": "a chat from before"}]}'
[IO.File]::WriteAllText("C:\Users\Public\before.json", $chat)
Linux "mkdir -p ~/.local/share/mentat/sessions && cp /mnt/c/Users/Public/before.json ~/.local/share/mentat/sessions/"

# The update
Linux "uv tool install --quiet --force ~/mentat"
Linux "mentat update --ext-only"
Check (-not ((Linux "code --list-extensions") -match "mentat\.mentat-agent")) "the extension is gone from VS Code in WSL"
Check (-not ((Code "--list-extensions") -match "mentat\.mentat-agent")) "and from the one on Windows"
$saved = Linux "cat ~/.config/mentat/settings.json"
Check ($saved -match '"model": "qwen3.5:9b"' -and $saved -match '"autoEdit": true') "the settings are mentat's own now"
Check ((Linux "cat ~/.config/mentat/access.json") -match "make test") "so are the allowed commands"
$page = Linux "cat ~/.local/share/mentat/page.json" | ConvertFrom-Json
Check ($page.projects."/home/t/etl".mode -eq "ask" -and "$($page.pinnedStarters)" -eq "tests") "the project's mode and the starters came along"
Check ((Linux "cat ~/.local/share/mentat/sessions/before.json") -eq $chat) "a chat from before is still there"
Check ([IO.File]::ReadAllText("$user\settings.json") -eq $settings) "VS Code's own settings are as they were"
$link = Join-Path ([Environment]::GetFolderPath("Programs")) "mentat.lnk"
Check (Test-Path $link) "the Start menu has mentat"
Start-Process $link
$window = ""
foreach ($i in 1..120) {
  $window = "$(Get-Process msedge -ErrorAction SilentlyContinue | Where-Object MainWindowTitle | ForEach-Object MainWindowTitle)"
  if ($window -match "mentat") { break }; Start-Sleep -Milliseconds 500
}
Check ($window -match "mentat") "its icon opens the page in a window ($window)"
Check (-not ((Linux "mentat doctor") -match "old VS Code extension")) "doctor sees no old extension"
$again = Linux "mentat update --ext-only; echo code `$?"
Check ($again -match "code 0") "a second update has nothing to do"
if ($bad) { $again; $saved; Linux "cat ~/.local/share/mentat/page.json; mentat doctor" }
exit $bad
