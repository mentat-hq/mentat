# Runs one query as the logged-in Windows user. One line of ASCII JSON on stdin: server or dsn, database, sql, params.
# Rows go to stdout as UTF-8, one per line, tab between values, \N for NULL. Only single quotes in here: this whole
# text is the -Command argument of powershell.exe, the query never is. mentat-sso-helper
if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') { Write-Output 'LIMITED'; exit 3 }
$ErrorActionPreference = 'Stop'
try {
  $q = [Console]::In.ReadLine() | ConvertFrom-Json
  if ($q.dsn) {  # only the address comes from the source: .NET's ODBC reader may not know SQL Server's own types
    $a = (Get-OdbcDsn -Name $q.dsn | Select-Object -First 1).Attribute
    $q | Add-Member server $a['Server'] -Force; $q | Add-Member database $a['Database'] -Force
  }
  if ($q.odbc) { $con = New-Object Data.Odbc.OdbcConnection ('DSN=' + $q.odbc) }
  else {
    $b = New-Object Data.SqlClient.SqlConnectionStringBuilder
    $b['Data Source'] = $q.server; $b['Initial Catalog'] = $q.database; $b['Integrated Security'] = $true
    $b['Encrypt'] = $true; $b['TrustServerCertificate'] = $true
    $con = New-Object Data.SqlClient.SqlConnection $b.ConnectionString
  }
  $con.Open()
  $cmd = $con.CreateCommand(); $cmd.CommandText = $q.sql; $cmd.CommandTimeout = 0
  $k = 0
  foreach ($p in $q.params) { [void]$cmd.Parameters.AddWithValue(('@p' + $k), $p); $k++ }
  $r = $cmd.ExecuteReader()
  $w = New-Object IO.StreamWriter ([Console]::OpenStandardOutput()), (New-Object Text.UTF8Encoding $false), 1048576
  $inv = [Globalization.CultureInfo]::InvariantCulture
  $n = $r.FieldCount; $tab = [string][char]9; $nl = [string][char]10; $cr = [string][char]13
  $v = New-Object object[] $n; $c = New-Object string[] $n; $t = New-Object string[] $n
  for ($i = 0; $i -lt $n; $i++) { $t[$i] = $r.GetFieldType($i).Name }
  while ($r.Read()) {
    [void]$r.GetValues($v)
    for ($i = 0; $i -lt $n; $i++) {
      $x = $v[$i]
      if ($x -is [DBNull]) { $c[$i] = '\N' }
      else {
        switch ($t[$i]) {
          'String' { $c[$i] = $x.Replace('\', '\\').Replace($tab, '\t').Replace($nl, '\n').Replace($cr, '\r'); break }
          'Double' { $c[$i] = $x.ToString('G17', $inv); break }
          'DateTime' { $c[$i] = $x.ToString('yyyy-MM-dd HH:mm:ss.fffffff', $inv); break }
          'TimeSpan' { $c[$i] = $x.ToString('hh\:mm\:ss\.fffffff', $inv); break }
          default { $c[$i] = [Convert]::ToString($x, $inv) }
        }
      }
    }
    $w.Write([string]::Join($tab, $c)); $w.Write($nl)
  }
  $w.Flush(); $con.Close()
} catch {
  $e = $_.Exception; while ($e.InnerException) { $e = $e.InnerException }
  [Console]::Error.WriteLine('SSO-ERROR ' + $e.Message); exit 2
}
