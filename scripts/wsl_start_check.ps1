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

# Another account in WSL looks at every command line while the icon starts mentat
$spy = Start-Process wsl -PassThru -NoNewWindow -RedirectStandardOutput "$env:TEMP\spy.txt" -ArgumentList "-d", $distro, "-u", "other", "--exec", "bash", "-c",
  "`"for i in `$(seq 600); do cat /proc/[0-9]*/cmdline 2>/dev/null | tr '\0' ' ' | grep -ao 'localhost:[0-9]*/#[^ ]*'; sleep 0.05; done`""
Start-Process $link
$up = Until { Page }
Check $up "the icon starts the page"
if (-not $up) {  # why: does the quiet starter run anything here, and what does mentat say when it is started like that?
  "--- what runs in WSL"; (wsl -d $distro -u root -- ps -eo user,pid,etimes,args) | Select-String "mentat|bash|wslg|weston"
  (wsl --version) -join "; "; Get-Content "$env:USERPROFILE\.wslconfig" -ErrorAction SilentlyContinue
  foreach ($try in @("quiet", $s.TargetPath, "-lc"), @("short", $s.TargetPath, "-c"), @("wsl", "$env:SystemRoot\System32\wsl.exe", "-lc")) {
    $p = Start-Process $try[1] -PassThru -WindowStyle Hidden -ArgumentList "-d `"$distro`" -u `"t`" --cd ~ -- bash $($try[2]) `"id > /tmp/$($try[0]); timeout 40 /home/t/.local/bin/mentat web --app >> /tmp/$($try[0]) 2>&1; echo end `$? >> /tmp/$($try[0])`""
    $null = $p.Handle; $null = $p.WaitForExit(50000)
    "--- $($try -join ' '): exit $($p.ExitCode), ended $($p.HasExited)"
    wsl -d $distro -u root -- cat "/tmp/$($try[0])"
    if (-not $p.HasExited) { $p.Kill() }
  }
  "--- ports"; Get-NetTCPConnection -LocalPort 6767, 7676 -ErrorAction SilentlyContinue | Format-Table | Out-String
  (wsl -d $distro -u root -- ss -ltnp) -join "`n"
}
Check (Until { (Windows).Count -gt 0 }) "Edge opens it in a window of its own"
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
