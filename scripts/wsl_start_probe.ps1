# Which way of writing it starts something in WSL without a console window? For wsl_start_check.ps1, when the icon doesn't.
$distro = "Ubuntu-24.04"; $n = 0
$wsl = "$env:SystemRoot\System32\wsl.exe"
$g = @("$env:ProgramFiles\WSL\wslg.exe", "$env:SystemRoot\System32\wslg.exe") | Where-Object { Test-Path $_ }
"found: $($g -join ', ')"
(wsl --version) -join "; "
foreach ($exe in @($wsl) + $g + @("$env:ProgramFiles\WSL\wsl.exe")) {
  foreach ($a in @("-d `"$distro`" -u `"t`" --cd ~ -- bash -lc `"id > OUT`"", "-d $distro -u t --cd ~ -- bash -lc `"id > OUT`"", "-d $distro -u t -- bash -lc `"id > OUT`"",
      "-d $distro -u `"t`" --cd ~ -- bash -lc `"id > OUT`"", "-d `"$distro`" -u t --cd ~ -- bash -lc `"id > OUT`"", "-d $distro -u t --cd ~ --exec bash -lc `"id > OUT`"", "~ -d $distro -u t -- bash -lc `"id > OUT`"")) {
    foreach ($piped in $true, $false) {
      $n++; $out = "/tmp/probe$n"
      $i = New-Object Diagnostics.ProcessStartInfo $exe, $a.Replace("OUT", $out)
      $i.UseShellExecute = -not $piped
      if ($piped) { $i.RedirectStandardOutput = $true; $i.RedirectStandardError = $true; $i.RedirectStandardInput = $true; $i.CreateNoWindow = $true } else { $i.WindowStyle = "Hidden" }
      $p = [Diagnostics.Process]::Start($i); $said = ""
      if ($piped) { $p.StandardInput.Close(); $said = $p.StandardOutput.ReadToEndAsync(); $err = $p.StandardError.ReadToEndAsync() }
      $ended = $p.WaitForExit(20000)
      $text = if ($piped -and $ended) { "$($said.Result) $($err.Result)".Replace("`0", "") } else { "" }
      if (-not $ended) { $p.Kill() }
      wsl -d $distro -u root -- test -s $out; $ran = $LASTEXITCODE -eq 0
      "ran=$ran exit=$(if ($ended) { $p.ExitCode } else { 'none' }) piped=$piped $exe $a | $text"
    }
  }
}
Get-Process wsl, wslg, wslhost, msrdc, wslservice -ErrorAction SilentlyContinue | Format-Table Id, SessionId, Name | Out-String
"this session: $([Diagnostics.Process]::GetCurrentProcess().SessionId), interactive: $([Environment]::UserInteractive)"
