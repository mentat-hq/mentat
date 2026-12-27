# mentat's icon in the Start menu, with mentat in WSL: is it made from in there, and does it open the page without a console window?
# Runs after "mentat in a new Ubuntu" of .github/workflows/wsl-page.yml (user t, checkout in ~/mentat). Needs `mentat web --app` and
# `mentat setup --app-only`. Only for a computer that is thrown away.
$ErrorActionPreference = "Stop"
$env:WSL_UTF8 = "1"
$distro = "Ubuntu-24.04"
$bad = 0
function Check($yes, $what) { if ($yes) { "ok   $what" } else { "FAIL $what"; $script:bad++ } }
function Until($what) { foreach ($i in 1..120) { if (& $what) { return $true }; Start-Sleep -Milliseconds 500 }; $false }
function Mentat { (wsl -d $distro -u t --cd ~ -- bash -lc "mentat $args < /dev/null 2>&1") -join "`n" }
function Page { @(Get-NetTCPConnection -LocalPort 6767, 7676 -State Listen -ErrorAction SilentlyContinue).Count -gt 0 }
function Windows { @(Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" | Where-Object { $_.CommandLine -match "--app=http://m[0-9a-f]{32}\.localhost:\d+/#" }) }

wsl -d $distro -u t --cd ~ -- bash -lc "uv tool install --quiet ~/mentat"
Check ($LASTEXITCODE -eq 0) "mentat is installed in WSL"

# A Windows program on the page's port
$other = New-Object Net.Sockets.TcpListener ([Net.IPAddress]::Loopback), 6767
$other.Start()
$said = Mentat setup --app-only
$said
Check ($said -match "(powershell|pwsh) uses port 6767" -and $said -match "uses port 7676") "setup names the Windows program on 6767 and takes 7676"
$other.Stop()
wsl -d $distro -u t --cd ~ -- rm -f .config/mentat/settings.json

$link = Join-Path ([Environment]::GetFolderPath("Programs")) "mentat.lnk"
$said = Mentat setup --app-only
Check ($said -match "Start menu" -and (Test-Path $link)) "the Start menu has mentat, also after a second setup"
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
"     $($s.TargetPath) $($s.Arguments)"
Check ((Test-Path $s.TargetPath) -and (Test-Path ($s.IconLocation -replace ",\d+$", ""))) "its program and its icon exist"
Check ((Mentat doctor) -match "mentat in your apps: yes") "doctor sees it"

# mentat in a second Linux, played by the same one under another name: both entries get their Linux's name
$said = (wsl -d $distro -u t --cd ~ -- bash -lc "WSL_DISTRO_NAME=Other-1 mentat setup --app-only < /dev/null 2>&1") -join "`n"
$both = "mentat ($distro).lnk", "mentat (Other-1).lnk"
$menu = Split-Path $link
Check (-not (Test-Path $link) -and -not ($both | Where-Object { -not (Test-Path (Join-Path $menu $_)) })) "with a second Linux both entries carry a name"
$names = (Get-ChildItem $menu -Filter "mentat*.lnk").Name -join ", "
"     $names"
$link = Join-Path $menu $both[0]
Check ((Mentat doctor) -match "mentat in your apps: yes" -and (New-Object -ComObject WScript.Shell).CreateShortcut($link).Arguments -eq $s.Arguments) "the renamed one is still this Linux's"

# Another account in WSL looks at every command line while the icon starts mentat
$spy = Start-Process wsl -PassThru -NoNewWindow -RedirectStandardOutput "$env:TEMP\spy.txt" -ArgumentList "-d", $distro, "-u", "other", "--exec", "bash", "-c",
  "`"for i in `$(seq 600); do cat /proc/[0-9]*/cmdline 2>/dev/null | tr '\0' ' ' | grep -ao 'localhost:[0-9]*/#[^ ]*'; sleep 0.05; done`""
Start-Process $link
$up = Until { Page }
Check $up "the icon starts the page"
if (-not $up) {  # why: wslg.exe says nothing, wsl.exe with the same words does
  $i = New-Object Diagnostics.ProcessStartInfo "$env:SystemRoot\System32\wsl.exe", $s.Arguments
  $i.UseShellExecute = $false; $i.RedirectStandardOutput = $true; $i.RedirectStandardError = $true
  $p = [Diagnostics.Process]::Start($i); $said = $p.StandardOutput.ReadToEndAsync(); $err = $p.StandardError.ReadToEndAsync()
  if ($p.WaitForExit(40000)) { "exit $($p.ExitCode): $($said.Result) $($err.Result)" } else { "it runs"; $p.Kill() }
  (wsl --version) -join "; "
}
$own = Until { @(Windows).Count -gt 0 }  # @: PowerShell 5 gives a single process no Count
Check $own "Edge opens it in a window of its own"
if (-not $own) {  # what runs instead, without the code
  Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" | Where-Object { $_.CommandLine -notmatch "--type=" } | ForEach-Object { "$($_.ProcessId): $($_.CommandLine -replace '#\S+', '#...')" }
  Get-Process msedge -ErrorAction SilentlyContinue | Where-Object MainWindowTitle | ForEach-Object { "window: $($_.MainWindowTitle)" }
}
Check (-not (Get-Process wsl, wslg, conhost, powershell, WindowsTerminal -ErrorAction SilentlyContinue |
  Where-Object { $_.Id -ne $PID -and $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -match "wsl|mentat|Ubuntu" })) "no console window stays open"
$spy.WaitForExit()
Check (-not (Get-Content "$env:TEMP\spy.txt")) "another account in WSL never sees the code"

# WSL ends a Linux that nobody uses. No wsl command until then, it would keep it alive.
Start-Sleep -Seconds 90
Check (Page) "the page still runs 90 seconds later"

$said = Mentat uninstall --yes
Check ($said -match "out of the Windows Start menu" -and -not (Test-Path $link)) "uninstall takes it out"
wsl -d $distro -u root -- pkill -f "mentat web"
exit $bad
