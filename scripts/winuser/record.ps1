# Saves what each Windows command answers, byte for byte, as one JSON file: record.ps1 OUT.json "what this PC is". Made-up accounts only.
param([string]$Out, [string]$About)
$sys = "$env:SystemRoot\System32"; $tmp = Join-Path $env:TEMP "winuser"; New-Item -ItemType Directory -Force $tmp | Out-Null
$all = foreach ($c in @("whoami.exe", ""), @("whoami.exe", "/upn"), @("whoami.exe", "/fqdn"), @("cmd.exe", "/c echo %USERNAME%"), @("cmd.exe", "/c echo %USERDOMAIN%"), @("cmd.exe", "/c echo %USERDNSDOMAIN%"), @("dsregcmd.exe", "/status")) {
  $i = New-Object Diagnostics.ProcessStartInfo "$sys\$($c[0])", $c[1]
  $i.UseShellExecute = $false; $i.RedirectStandardOutput = $true; $i.RedirectStandardError = $true; $i.RedirectStandardInput = $true; $i.CreateNoWindow = $true
  $t = [Diagnostics.Stopwatch]::StartNew(); $p = [Diagnostics.Process]::Start($i); $p.StandardInput.Close()
  $a = New-Object IO.MemoryStream; $b = New-Object IO.MemoryStream
  $x = $p.StandardOutput.BaseStream.CopyToAsync($a); $y = $p.StandardError.BaseStream.CopyToAsync($b)
  $p.WaitForExit(); $x.Wait(); $y.Wait()
  [ordered]@{ command = "$($c[0]) $($c[1])".Trim(); exit = $p.ExitCode; seconds = [math]::Round($t.Elapsed.TotalSeconds, 2)
    stdout = [Convert]::ToBase64String($a.ToArray()); stderr = [Convert]::ToBase64String($b.ToArray())
    stdout_text = [Text.Encoding]::ASCII.GetString($a.ToArray()); stderr_text = [Text.Encoding]::ASCII.GetString($b.ToArray()) }
}
$os = Get-CimInstance Win32_OperatingSystem
$doc = [ordered]@{ about = $About; windows = "$($os.Caption) $($os.Version)"; language = (Get-UICulture).Name; commands = @($all) }
[IO.File]::WriteAllText($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out), ($doc | ConvertTo-Json -Depth 5))
