# mentat installer for Windows. Run in PowerShell:
#   irm https://raw.githubusercontent.com/mentat-hq/mentat/main/install.ps1 | iex
# Set MENTAT_YES=1 (or pass -Yes) to skip the git question.
# Running it again repairs a setup (it only fills in what is missing). MENTAT_FRESH=1 (or -Fresh) starts over:
# it removes mentat's settings and downloaded models, then sets up again, and asks you to type "fresh" first.
# uv fetches mentat from GitHub with git, so this makes sure git (and uv) exist, then starts setup.
$ErrorActionPreference = "Stop"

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
uvx --refresh --from "git+https://github.com/mentat-hq/mentat$ref" mentat setup @rest
