# The ODBC sources that Windows knows, for odbc.py. winsql.py starts it: this text is the -Command argument, so no double quotes in here.
# Out: a line of JSON (account, sources). Of each source only the settings below leave, never all of them: one can hold a password.
if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') { 'LIMITED'; exit 3 }
& {
  $ErrorActionPreference = 'Stop'
  $env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')  # a WSL that PowerShell 7 started hands down that one's
  $utf = New-Object Text.UTF8Encoding $false
  try {
    $all = @(foreach ($source in Get-OdbcDsn -Platform All) {
      $one = @{ name = [string]$source.Name; type = [string]$source.DsnType; platform = [string]$source.Platform; driver = [string]$source.DriverName }
      foreach ($key in $source.Attribute.Keys) {
        if ('Server', 'Database', 'Trusted_Connection', 'Authentication' -contains $key) { $one[$key.ToLowerInvariant()] = [string]$source.Attribute[$key] }
      }
      $one
    })
    $said = ConvertTo-Json @{ account = [Security.Principal.WindowsIdentity]::GetCurrent().Name; sources = $all } -Compress -Depth 4
    $out = $utf.GetBytes($said)
    [Console]::OpenStandardOutput().Write($out, 0, $out.Length)
  } catch {
    $out = $utf.GetBytes($_.Exception.Message)
    [Console]::OpenStandardError().Write($out, 0, $out.Length)
    exit 2
  }
}
