# mentat installer for Windows. Run in PowerShell:
#   irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1 | iex
# Set MENTAT_YES=1 (or pass -Yes) to skip the git question.
# Running it again repairs a setup (it only fills in what is missing). MENTAT_FRESH=1 (or -Fresh) starts over:
# it removes mentat's settings and downloaded models, then sets up again, and asks you to type "fresh" first.
# It installs a release's wheel, which needs no git, and stops if the wheel's SHA256 is not the published one.
# The install.ps1 attached to a release installs exactly that release; any other copy looks up the latest one.
# With MENTAT_REF set (any copy, for testing a branch), or when the latest release can't be read or has no wheel, uv
# fetches mentat from GitHub with git instead, unchecked, so this makes sure git exists.

# Everything is in one function, called on the last line: a download that was cut off runs nothing.
function Install-Mentat {
    $ErrorActionPreference = "Stop"
    # Filled in for the copy attached to a release (scripts/build_offline_bundle.py).
    $pinnedWheel = ""
    $pinnedSha256 = ""

    # These variables stay set for as long as the PowerShell window is open, so a value from an earlier run still
    # applies now. Say so up front: a stale one looks like "the installer ignored the fix" or "it never asked".
    if ($env:MENTAT_REF) { Write-Host "Note: MENTAT_REF=$($env:MENTAT_REF) is set in this window, so this installs that branch, not the release. To go back: Remove-Item Env:MENTAT_REF" }
    if ($env:MENTAT_YES -eq "1") { Write-Host "Note: MENTAT_YES=1 is set in this window, so setup starts without asking. To be asked again: Remove-Item Env:MENTAT_YES" }
    if ($env:MENTAT_DISTRO) { Write-Host "Note: MENTAT_DISTRO=$($env:MENTAT_DISTRO) is set in this window, so a new Linux install uses it without asking. To get the menu: Remove-Item Env:MENTAT_DISTRO" }

    function Update-SessionPath {
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    }

    function Get-ReleaseWheel {
        try {
            $release = Invoke-RestMethod -Uri "https://api.github.com/repos/mentat-hq/mentat/releases/latest" -TimeoutSec 20
            $release.assets | Where-Object { $_.name -match '^mentat-[0-9.]+-py3-none-any\.whl$' } | Select-Object -First 1 |
                ForEach-Object { @{ url = $_.browser_download_url; sha256 = "$($_.digest)" -replace '^sha256:', '' } }
        } catch { Write-Host "Could not read the latest release ($($_.Exception.Message)); using git instead." }
    }
    $wheel = if ($env:MENTAT_REF) { $null }
        elseif ($pinnedWheel) { @{ url = $pinnedWheel; sha256 = $pinnedSha256 } }
        else { Get-ReleaseWheel }

    if (-not $wheel -and -not (Get-Command git -ErrorAction SilentlyContinue)) {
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
        # Its lines show only if it fails. "Continue": Windows PowerShell 5.1 stops at a program's first line on stderr otherwise
        $ErrorActionPreference = "Continue"
        $said = powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex" 2>&1 | Out-String
        $ErrorActionPreference = "Stop"
        Update-SessionPath
        $env:Path += ";$HOME\.local\bin"
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Write-Host $said
            Write-Host "mentat installs with uv, and uv can't be found. The lines above are from its installer."
            Write-Host "If they say that uv was installed, open a new terminal and run this again."
            Write-Host "If they show an error, fix that first. For a failed download, check your internet connection, and your proxy if you need one."
            return
        }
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
    $uvArgs = $uvPrefix + @("--quiet", "--refresh")  # quiet: errors still show
    $uvArgs += @("--python", ">=3.14.5,<3.15")  # as release.PYTHON says: the version that mentat is tested on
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
    if (-not $wheel) {
        $source = "git+https://github.com/mentat-hq/mentat$ref"
        Write-Host "Installing mentat from $source"
        $uvArgs += @("--from", $source, "mentat", "setup") + $rest
        & $uvCmd @uvArgs
        return
    }

    if (-not $wheel.sha256) {
        Write-Host "Stopped: GitHub lists no SHA256 for $($wheel.url), so it can't be checked. Report it: https://github.com/mentat-hq/mentat/issues"
        return
    }

    # uv does not check a hash given with a URL, so download the wheel here, check it, and give uv that file.
    Write-Host "Installing mentat from $($wheel.url)"
    $dir = Join-Path ([IO.Path]::GetTempPath()) "mentat-$([guid]::NewGuid())"
    New-Item -ItemType Directory -Path $dir | Out-Null
    try {
        $file = Join-Path $dir (($wheel.url -split '/')[-1])
        $ProgressPreference = "SilentlyContinue"  # the progress bar makes downloads very slow in Windows PowerShell 5.1
        try { Invoke-WebRequest -Uri $wheel.url -OutFile $file -UseBasicParsing }
        catch {
            Write-Host "Could not download mentat from $($wheel.url). Nothing was installed."
            Write-Host "The reason: $($_.Exception.Message)"
            Write-Host "Check your internet connection, and your proxy if you need one, then run this again."
            return
        }
        $got = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
        if ($got -ne $wheel.sha256) {
            Write-Host "Stopped: the downloaded mentat is not the published one, so it was not installed."
            Write-Host "  published SHA256: $($wheel.sha256)"
            Write-Host "  downloaded:       $got"
            Write-Host "Run this again. If it stops again, report it: https://github.com/mentat-hq/mentat/issues"
            return
        }
        Write-Host "SHA256 matches the release."
        # --source: the Linux side downloads the same release itself, by its URL (over HTTPS, without this check)
        $uvArgs += @("--from", $file, "mentat", "setup", "--source", $wheel.url) + $rest
        & $uvCmd @uvArgs
        if ($LASTEXITCODE -eq 2) { Write-Host "If uv says that it finds no Python 3.14, it is an old one: run uv self update, then this again." }
    } finally { Remove-Item -Recurse -Force -LiteralPath $dir -ErrorAction SilentlyContinue }
}
Install-Mentat @args
