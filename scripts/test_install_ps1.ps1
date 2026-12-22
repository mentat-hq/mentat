# Runs install.ps1 with GitHub, git and uv faked, and checks what it would install. Nothing is downloaded.
$ErrorActionPreference = "Stop"
$wheel = "https://github.com/mentat-hq/mentat/releases/download/v0.2.9/mentat-0.2.9-py3-none-any.whl"
$script:release = $null
$script:git = $true
$script:from = $null
function Invoke-RestMethod { if ($script:release) { $script:release } else { throw "offline" } }
function Get-Command($Name) { if ($Name -ne "git" -or $script:git) { $Name } }
function Read-Host { "n" }  # decline installing git
function uvx { if ($args -contains "--from") { $script:from = $args[[array]::IndexOf($args, "--from") + 1] } }

function Check($what, $release, $git, $ref, $want) {
    $script:release = $release; $script:git = $git; $script:from = $null
    $env:MENTAT_REF = $ref; $env:MENTAT_YES = ""
    . "$PSScriptRoot/../install.ps1" | Out-Null
    if ($script:from -ne $want) { throw "${what}: installed from '$($script:from)', expected '$want'" }
    Write-Host "ok: $what"
}

$other = [pscustomobject]@{ name = "mentat-agent.vsix"; browser_download_url = "https://example.invalid/x.vsix" }
$good = [pscustomobject]@{ name = "mentat-0.2.9-py3-none-any.whl"; browser_download_url = $wheel }
$with = [pscustomobject]@{ assets = @($other, $good) }
$without = [pscustomobject]@{ assets = @($other) }
$main = "git+https://github.com/mentat-hq/mentat"
Check "release wheel, no git needed" $with $false "" $wheel
Check "release without a wheel" $without $true "" $main
Check "release can't be read" $null $true "" $main
Check "a branch beats the release" $with $true "my-branch" "$main@my-branch"
Check "no wheel and no git: stops" $without $false "" $null
$env:MENTAT_REF = ""
