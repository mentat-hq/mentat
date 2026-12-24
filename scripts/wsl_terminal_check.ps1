# Pastes a picture into mentat the way a person does: real key presses in a real Windows Terminal, with mentat in WSL.
# Needs a desktop, Windows Terminal, and a WSL distro with mentat installed (see .github/workflows/wsl-terminal.yml).
# It takes over the keyboard and the clipboard while it runs. No model: the chat talks to scripts/uicheck/fake_ollama.py.
param([string]$Distro = "Ubuntu-24.04", [string]$Python = "/root/.local/share/uv/tools/mentat/bin/python")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class Win {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int how);
}
"@
$env:WSL_UTF8 = "1"
$script:failed = 0
$here = (wsl -d $Distro -- wslpath -a ($PSScriptRoot -replace '\\', '/')).Trim()
$side = "$here/wsl_terminal_check.py"

function Side { # the WSL half; a failure there is one line of text, not a PowerShell error
  $ErrorActionPreference = "Continue"
  $out = (& wsl -d $Distro -- $Python $side @args 2>&1 | Out-String).Trim()
  if ($LASTEXITCODE -ne 0) { return "FAILED: $out" }
  $out
}
function Check($name, $got, $want) {
  if ($got -match $want) { Write-Host "ok   $name  $got" }
  else { $script:failed++; Write-Host "::error title=$name::wanted $want, got $($got -replace '\r?\n', ' ')" }
}
function Open($what) { # found by title: GitHub's own runner lives in another window of the same Windows Terminal
  Start-Process wt.exe "-w new --title mentat-$what --suppressApplicationTitle wsl.exe -d $Distro -- $Python $side $what"
  $end = (Get-Date).AddSeconds(30)
  do {
    Start-Sleep -Milliseconds 300
    $script:term = [Win]::FindWindow([NullString]::Value, "mentat-$what")
  } until ($script:term -ne [IntPtr]::Zero -or (Get-Date) -gt $end)
  if ($script:term -eq [IntPtr]::Zero) { throw "Windows Terminal never opened a window" }
}
function Press($keys) {
  $h = $script:term
  if ([Win]::GetForegroundWindow() -ne $h) { # Windows lets a restored window take the focus
    [void][Win]::ShowWindow($h, 6); [void][Win]::ShowWindow($h, 9); [void][Win]::SetForegroundWindow($h)
    Start-Sleep -Milliseconds 500
    if ([Win]::GetForegroundWindow() -ne $h) { throw "Windows Terminal can't get the focus" }
  }
  [Windows.Forms.SendKeys]::SendWait($keys)
  Start-Sleep -Milliseconds 400
}
function Picture { [Windows.Forms.Clipboard]::SetImage($script:bitmap) }

$bitmap = New-Object Drawing.Bitmap 37, 53
$file = Join-Path $env:TEMP "mentat pic.png"
(New-Object Drawing.Bitmap 41, 59).Save($file, [Drawing.Imaging.ImageFormat]::Png)

# 1. No window and no keys: does mentat read Windows' clipboard and a C:\ path at all?
Picture
Check "clipboard and path, no keys" (Side clipboard "'$file'") "clipboard=37x53 path=41x59"

# 2. What Windows Terminal sends for each key. "A" arriving proves that our key presses arrive.
Open "keys"
Check "the key listener starts" (Side listening) "^$"
Press "A"; Press "%v"; Press "B"; Press "^v"; Press "C"
[Windows.Forms.Clipboard]::SetText("hello")
Press "^v"; Press "Z"
$bytes = (wsl -d $Distro -- cat /tmp/wsl-check/keys.txt | Out-String).Trim()
Write-Host "::notice title=Windows Terminal $((Get-AppxPackage Microsoft.WindowsTerminal).Version) sends::Alt+V after A, Ctrl+V with a picture after B, Ctrl+V with text after C: $bytes"
Check "keys arrive" $bytes "A.*B.*C.*Z"
Start-Sleep 2

# 3. The chat itself. Each message carries a word of its own, so a missing picture can't be taken for a missing key press.
Open "chat"
Check "chat starts" (Side ready) "^$"
Start-Sleep 1
Picture
Press "alt-v "; Press "%v"; Press "~"
Check "Alt+V with a picture" (Side sent alt-v) "\[Image #1\].*37x53"
Check "the tag on screen" (Side screen "[Image #1]") "^$"
Start-Sleep 2
Press "/paste~"
Check "/paste shows the tag" (Side screen "[Image #2]") "^$"
Press " slash-paste~"
Check "/paste" (Side sent slash-paste) "\[Image #2\].*37x53"
Start-Sleep 2
Press "ctrl-v "; Press "^v"; Press "~"
Check "Ctrl+V with a picture: the message still arrives" (Side sent ctrl-v) "ctrl-v"  # Windows Terminal 1.23 sends nothing here, so no picture; Alt+V is the key
Start-Sleep 2
[Windows.Forms.Clipboard]::SetText($file)
Press "path-text "; Press "^v"; Press "~"
Check "Ctrl+V with a picture's path" (Side sent path-text) "\[Image #\d\].*41x59"
Start-Sleep 2
[Windows.Forms.Clipboard]::SetText("hello725")
Press "plain-text "; Press "^v"; Press "%v"; Press "~"
Check "Ctrl+V and Alt+V with text" (Side sent plain-text) "hello725hello725' pictures=\[\]"
Start-Sleep 2
[Windows.Forms.Clipboard]::Clear()
Press "empty "; Press "%v"
Check "an empty clipboard says so" (Side screen "no image found") "^$"
Press "~"
Check "an empty clipboard adds nothing" (Side sent empty) "text='empty ?' pictures=\[\]"

Start-Sleep 2
Press "/quit~"
if ($failed) { Write-Host "$failed checks failed"; exit 1 }
Write-Host "All checks passed"
exit 0
