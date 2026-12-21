# mentat installer for Windows. Run in PowerShell:
#   irm https://raw.githubusercontent.com/mentat-hq/mentat/main/install.ps1 | iex
# Set MENTAT_YES=1 (or pass -Yes) to skip the git question.
# Running it again repairs a setup (it only fills in what is missing). MENTAT_FRESH=1 (or -Fresh) starts over:
# it removes mentat's settings and downloaded models, then sets up again, and asks you to type "fresh" first.
# uv fetches mentat from GitHub with git, so this makes sure git (and uv) exist, then starts setup.
$ErrorActionPreference = "Stop"

# These variables stay set for as long as the PowerShell window is open, so a value from an earlier run still
# applies now. Say so up front: a stale one looks like "the installer ignored the fix" or "it never asked".
if ($env:MENTAT_REF) { Write-Host "Note: MENTAT_REF=$($env:MENTAT_REF) is set in this window, so this installs that branch, not main. To go back to main: Remove-Item Env:MENTAT_REF" }
if ($env:MENTAT_YES -eq "1") { Write-Host "Note: MENTAT_YES=1 is set in this window, so setup starts without asking. To be asked again: Remove-Item Env:MENTAT_YES" }
if ($env:MENTAT_DISTRO) { Write-Host "Note: MENTAT_DISTRO=$($env:MENTAT_DISTRO) is set in this window, so a new Linux install uses it without asking. To get the menu: Remove-Item Env:MENTAT_DISTRO" }

function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    $yes = ($args -contains "-Yes") -or ($env:MENTAT_YES -eq "1")  # `irm | iex` can't take parameters, so MENTAT_YES=1 works too
    Write-Host "mentat needs git to download itself, and git isn't installed."
    if (-not $yes) {
        $answer = Read-Host "Install git now with winget? [Y/n]"
        if ($answer -match '^(n|no)$') {
            Write-Host "OK, not installing. Get git from https://git-scm.com/download/win and run this again."
            return
        }
    }
    Write-Host "Installing git..."
    $ok = $false
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        # --source winget: the default search also hits msstore, which can fail with "failed to search msstore"
        winget install --id Git.Git -e --source winget --silent --accept-package-agreements --accept-source-agreements
        Update-SessionPath
        $ok = [bool](Get-Command git -ErrorAction SilentlyContinue)
    }
    if (-not $ok) {
        Write-Host "Could not install git automatically. Install it from https://git-scm.com/download/win, open a new terminal, and run this again."
        return
    }
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv..."
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    Update-SessionPath
    $env:Path += ";$HOME\.local\bin"
}

$rest = @($args | Where-Object { $_ -ne "-Yes" -and $_ -ne "-Fresh" })
if (($args -contains "-Fresh") -or ($env:MENTAT_FRESH -eq "1")) { $rest += "--fresh" }
Remove-Item Env:MENTAT_FRESH -ErrorAction SilentlyContinue  # one run only: a plain rerun afterwards is a repair
if (($args -contains "-Yes") -or ($env:MENTAT_YES -eq "1")) { $rest += "--yes" }
$ref = if ($env:MENTAT_REF) { "@$($env:MENTAT_REF)" } else { "" }
if (Get-Command uvx -ErrorAction SilentlyContinue) {
    $uvCmd = "uvx"
    $uvPrefix = @()
} else {
    $uvCmd = "uv"
    $uvPrefix = @("tool", "run")
}
$uvArgs = $uvPrefix + @("--refresh")
$uvHelpArgs = $uvPrefix + @("--help")
try { $uvHelp = (& $uvCmd @uvHelpArgs | Out-String) } catch { $uvHelp = "" }
# Ignore user uv.toml (e.g. a private index returning 401) unless the caller explicitly configured uv.
if (-not $env:UV_CONFIG_FILE -and -not $env:UV_NO_CONFIG -and ($uvHelp -match '(?m)(?:^|\s|,)--no-config(?:\s|,|=|$)')) {
    $uvArgs += "--no-config"
}
# Use the Windows certificate store for corporate TLS inspection without leaking env vars into this shell.
if (-not $env:UV_SYSTEM_CERTS -and -not $env:UV_NATIVE_TLS) {
    if ($uvHelp -match '(?m)(?:^|\s|,)--system-certs(?:\s|,|=|$)') { $uvArgs += "--system-certs" }
    elseif ($uvHelp -match '(?m)(?:^|\s|,)--native-tls(?:\s|,|=|$)') { $uvArgs += "--native-tls" }
}
$uvArgs += @("--from", "git+https://github.com/mentat-hq/mentat$ref", "mentat", "setup") + $rest
& $uvCmd @uvArgs
