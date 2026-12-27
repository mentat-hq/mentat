# mentat's page in a real Windows browser, with mentat in WSL (.github/workflows/wsl-page.yml).
param([string]$network = "nat")
$ErrorActionPreference = "Stop"
$distro = "Ubuntu-24.04"
$bad = 0
function Check($yes, $what) { if ($yes) { "ok   $what" } else { "FAIL $what"; $script:bad++ } }
function Status($address, $headers) {
  # what a program here gets: a status, or "none" when nobody answers
  $extra = @(); foreach ($h in $headers) { $extra += "-H"; $extra += $h }
  $code = & curl.exe -s -m 5 -o NUL -w "%{http_code}" @extra $address
  if ($code -eq "000") { "none" } else { $code }
}

$mode = wsl -d $distro -- wslinfo --networking-mode
Check ($mode -eq $network) "WSL's network mode is $network ($mode)"
$out = "$env:TEMP\serve.txt"
$run = Start-Process wsl -PassThru -NoNewWindow -RedirectStandardOutput $out -RedirectStandardError "$env:TEMP\serve-err.txt" `
  -ArgumentList "-d", $distro, "-u", "t", "--", "node", "/home/t/mentat/scripts/uicheck/page.mjs", "--serve"
foreach ($i in 1..120) { if ((Get-Content $out -Raw) -match "http:\S+#\S+") { $address = $Matches[0]; break }; Start-Sleep -Milliseconds 500 }
if (-not $address) { Get-Content $out, "$env:TEMP\serve-err.txt"; exit 1 }
$name = ([uri]$address).Authority
$port = ([uri]$address).Port

Check ((Status "http://127.0.0.1:$port/" @("Host: $name")) -eq "200") "Windows reaches the page by its name"
Check ((Status "http://127.0.0.1:$port/" @()) -eq "403") "a Windows program that doesn't know the name gets 403"
$said = & curl.exe -s -m 5 -o NUL -w "%{http_code}" -X POST -d "{}" -H "Host: $name" -H "Origin: http://$name" "http://127.0.0.1:$port/send"
Check ($said -eq "403") "a Windows program without the key gets 403"

# Another computer would come in over one of these addresses. A server that is open to all does answer there.
$open = Start-Process node -PassThru -NoNewWindow -ArgumentList "-e", "require('http').createServer((q,r)=>r.end()).listen(8098,'0.0.0.0')"
wsl -d $distro -u other -- bash -c "nohup python3 -m http.server 8099 > /dev/null 2>&1 & sleep 1"
foreach ($i in 1..60) { if ((Status "http://127.0.0.1:8098/" @()) -eq "200") { break }; Start-Sleep -Milliseconds 500 }  # Node can be slow to start
$own = @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" } | ForEach-Object IPAddress)
$own += (wsl -d $distro -- hostname -I).Trim().Split(" ") | Where-Object { $_ -match "^\d+\.\d+\.\d+\.\d+$" }
Check ($own.Count -ge 2) "there are addresses to try"
foreach ($ip in $own | Select-Object -Unique) {
  $others = @((Status "http://${ip}:8098/" @()), (Status "http://${ip}:8099/" @()))
  $said = Status "http://${ip}:$port/" @("Host: $name")
  Check ($said -eq "none") "at $ip mentat doesn't answer ($said)"
  Check ($others -contains "200") "at $ip an open server does ($others)"
}
Stop-Process $open.Id
Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { "     Windows listens at $($_.LocalAddress)" }

$there = wsl -d $distro -u other -- curl -s -m 5 -o /dev/null -w "%{http_code}" -H "Host: $name" "http://127.0.0.1:$port/"
Check ($there -eq "403") "another account in WSL is refused"

$env:MENTAT_UICHECK_CHROME = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
# As on a company computer: a proxy for everything, here one that doesn't exist. The page must not go through it.
$proxy = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
Set-ItemProperty $proxy ProxyServer "127.0.0.1:9"
Set-ItemProperty $proxy ProxyEnable 1
node scripts/uicheck/page.mjs --open $address
if ($LASTEXITCODE -ne 0) { $bad++ }
Set-ItemProperty $proxy ProxyEnable 0

wsl -d $distro -u root -- pkill -f "mentat web"
exit $bad
