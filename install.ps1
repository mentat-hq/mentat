# mentat installer for Windows. Run in PowerShell:
#   irm https://raw.githubusercontent.com/mentat-hq/mentat/main/install.ps1 | iex
# uv fetches mentat from GitHub with git, so this makes sure git (and uv) exist, then starts setup.
$ErrorActionPreference = "Stop"

function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Installing git (needed to fetch mentat)..."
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

uvx --refresh --from git+https://github.com/mentat-hq/mentat mentat setup @args
