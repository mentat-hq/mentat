# Runs install.ps1 with GitHub, git and uv faked, and checks what it would install. Nothing is downloaded.
$ErrorActionPreference = "Stop"
$wheel = "https://github.com/mentat-hq/mentat/releases/download/v0.2.9/mentat-0.2.9-py3-none-any.whl"
$sha = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"  # of "abc", what the fake download writes
$script:calls = @()
$script:release = $null
$script:git = $true
$script:download = "abc"
$script:uvx = $null
function Invoke-RestMethod { $script:calls += "api"; if ($script:release) { $script:release } else { throw "offline" } }
function Invoke-WebRequest($Uri, $OutFile, [switch]$UseBasicParsing) {
    $script:calls += "download $Uri"
    if ($null -eq $script:download) { throw "offline" }
    $script:dir = Split-Path $OutFile
    [IO.File]::WriteAllText($OutFile, $script:download)
}
function Get-Command($Name) { if ($Name -ne "git" -or $script:git) { $Name } }
function Read-Host { "n" }  # decline installing git
function uvx {
    if ($args -notcontains "--from") { return }
    $from = $args[[array]::IndexOf($args, "--from") + 1]
    if ($from -like "*.whl") {
        if (-not (Test-Path $from)) { throw "uvx got a wheel that is not there: $from" }
        $from = Split-Path $from -Leaf
    }
    $script:uvx = "$from | " + (@($args | Select-Object -Skip ([array]::IndexOf($args, "mentat") + 1)) -join " ")
}

$text = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "../install.ps1"))
function Check($what, $release, $git, $ref, $want, $download = "abc", $text = $text, $options = @()) {
    $script:release = $release; $script:git = $git; $script:download = $download
    $script:uvx = $null; $script:calls = @(); $script:dir = $null
    $env:MENTAT_REF = $ref; $env:MENTAT_YES = ""
    & ([scriptblock]::Create($text)) @options | Out-Null
    if ($script:uvx -ne $want) { throw "${what}: ran '$($script:uvx)', expected '$want'" }
    if ($script:dir -and (Test-Path $script:dir)) { throw "${what}: left $($script:dir) behind" }
    Write-Host "ok: $what"
}

$other = [pscustomobject]@{ name = "mentat-agent.vsix"; browser_download_url = "https://example.invalid/x.vsix"; digest = "sha256:0" }
$good = [pscustomobject]@{ name = "mentat-0.2.9-py3-none-any.whl"; browser_download_url = $wheel; digest = "sha256:$sha" }
$nohash = [pscustomobject]@{ name = $good.name; browser_download_url = $wheel }
$with = [pscustomobject]@{ assets = @($other, $good) }
$without = [pscustomobject]@{ assets = @($other) }
$main = "git+https://github.com/mentat-hq/mentat"
$installed = "mentat-0.2.9-py3-none-any.whl | setup --source $wheel"
Check "release wheel, no git needed" $with $false "" $installed
Check "options reach setup" $with $false "" "$installed --dry-run --yes" -options @("-Yes", "--dry-run")
Check "a changed wheel is not run" $with $true "" $null -download "abd"
Check "a wheel with no published hash is not run" ([pscustomobject]@{ assets = @($nohash) }) $true "" $null
Check "a failed download stops" $with $true "" $null -download $null
Check "release without a wheel" $without $true "" "$main | setup"
Check "release can't be read" $null $true "" "$main | setup"
Check "a branch beats the release" $with $true "my-branch" "$main@my-branch | setup"
Check "no wheel and no git: stops" $without $false "" $null

# The copy attached to a release: its own wheel and hash, whatever the latest release is.
$pinned = $text.Replace('$pinnedWheel = ""', "`$pinnedWheel = `"$wheel`"").Replace('$pinnedSha256 = ""', "`$pinnedSha256 = `"$sha`"")
Check "pinned: installs its own release" $null $false "" $installed -text $pinned
if ($script:calls -contains "api") { throw "pinned: asked for the latest release" }
Check "pinned: a changed wheel is not run" $with $true "" $null -download "abd" -text $pinned

# Pasted as `irm ... | iex`: no stray argument, and the caller's settings stay as they were.
$script:uvx = $null; $script:release = $with; $script:download = "abc"; $env:MENTAT_REF = ""
$ErrorActionPreference = "Continue"
$text | Invoke-Expression | Out-Null
if ($ErrorActionPreference -ne "Continue") { throw "iex: changed the caller's ErrorActionPreference" }
$ErrorActionPreference = "Stop"
if ($script:uvx -ne $installed) { throw "iex: ran '$($script:uvx)'" }
Write-Host "ok: irm | iex"

# A download cut off anywhere before the last line runs nothing.
$script:calls = @(); $script:uvx = $null
$last = $text.LastIndexOf("Install-Mentat @args")
$cuts = @(for ($i = $text.IndexOf("`n"); $i -ge 0 -and $i -lt $last; $i = $text.IndexOf("`n", $i + 1)) { $i; $i + 5 }) + @($last, ($last + 7))
foreach ($cut in $cuts) {
    if ($cut -gt $last + 7) { continue }
    try { $text.Substring(0, $cut) | Invoke-Expression *>&1 | Out-Null } catch { }
    if ($script:calls -or $script:uvx) { throw "cut off after $cut characters, it still ran: $($script:calls) $($script:uvx)" }
}
Write-Host "ok: $($cuts.Count) cut-off downloads run nothing"
exit 0  # every failure above throws; without this, 5.1 reports 1 for the errors the last loop expects
