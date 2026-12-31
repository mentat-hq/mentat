# Reads one query as the Windows user who is signed in. winsql.py starts it: this text is the -Command argument, so no double quotes in here,
# and what is asked comes in on stdin, where no list of processes shows it.
# In: a line of JSON (server, database, sql, who, describe, unproven), then a line that says go. The end of stdin ends this process at any time.
# Out: a line of JSON (account, database, writes, columns), then the rows as CSV, with U+FFFF for a missing value. Errors and counts: stderr.
if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') { Write-Output 'LIMITED'; exit 3 }
& {
  $ErrorActionPreference = 'Stop'
  $utf = New-Object Text.UTF8Encoding $false
  $err = New-Object IO.StreamWriter ([Console]::OpenStandardError()), $utf
  $err.AutoFlush = $true
  $step = 'open'
  try {
    $q = [Console]::In.ReadLine() | ConvertFrom-Json
    $b = New-Object Data.SqlClient.SqlConnectionStringBuilder
    $b['Data Source'] = $q.server; $b['Initial Catalog'] = $q.database; $b['Integrated Security'] = $true; $b['Application Name'] = 'mentat'
    $b['Encrypt'] = $true; $b['TrustServerCertificate'] = [bool]$q.unproven; $b['Connect Timeout'] = 15; $b['Pooling'] = $false; $b['ConnectRetryCount'] = 0
    $con = New-Object Data.SqlClient.SqlConnection $b.ConnectionString
    $con.Open()
    $step = 'read'
    $cmd = $con.CreateCommand()
    $cmd.Transaction = $con.BeginTransaction()  # never committed, so the server rolls back
    $cmd.CommandText = $q.who
    $r = $cmd.ExecuteReader(); [void]$r.Read()
    $head = @{ database = [string]$r.GetValue(0); writes = [bool]$r.GetValue(1); account = [string]$r.GetValue(2) }
    $r.Close()
    $cmd.CommandText = $q.describe
    [void]$cmd.Parameters.AddWithValue('@query', [string]$q.sql)
    $r = $cmd.ExecuteReader(); $kinds = @()
    $head.columns = @(while ($r.Read()) {
      $kinds += [string]$r.GetValue(1)
      @{ name = [string]$r.GetValue(0); kind = [string]$r.GetValue(1); error = [string]$r.GetValue(2); said = [string]$r.GetValue(3) }
    })
    $r.Close(); $cmd.Parameters.Clear()
    $w = New-Object IO.StreamWriter ([Console]::OpenStandardOutput()), $utf, 1048576
    $w.Write((ConvertTo-Json $head -Compress -Depth 4)); $w.Write([char]10); $w.Flush()
    if ([Console]::In.ReadLine() -ne 'go') { [Environment]::Exit(4) }
    # A query that only counts sends nothing for minutes, so beside it somebody waits for the end of stdin. A plain exit would wait for that one
    $watch = [PowerShell]::Create()
    [void]$watch.AddScript({ [void][Console]::In.ReadLine(); [Environment]::Exit(4) }).BeginInvoke()

    $cmd.CommandText = $q.sql; $cmd.CommandTimeout = 0
    $r = $cmd.ExecuteReader()
    # A step in PowerShell takes about as long as writing ten values, so .NET writes whole rows and only some kinds get a step of their own
    $inv = [Globalization.CultureInfo]::InvariantCulture
    $n = $r.FieldCount; $none = [string][char]0xFFFF; $quote = [string][char]34; $null1 = [DBNull]::Value
    $texts = @(); $bits = @(); $bytes = @(); $parts = @()
    for ($i = 0; $i -lt $n; $i++) {
      $as = '{' + $i + '}'
      switch ($r.GetFieldType($i).Name) {
        'String' { $texts += $i; $as = $quote + $as + $quote }
        'Boolean' { $bits += $i }
        'Byte[]' { $bytes += $i }
        'Double' { $as = '{' + $i + ':G17}' }
        'Single' { $as = '{' + $i + ':R}' }
        'DateTime' { $as = '{' + $i + ':yyyy-MM-dd' + $(if ($kinds[$i] -ne 'date') { ' HH:mm:ss.FFFFFFF' }) + '}' }
        'DateTimeOffset' { $as = '{' + $i + ':yyyy-MM-dd HH:mm:ss.FFFFFFFzzz}' }
      }
      $parts += $as
    }
    $format = [string]::Join(',', $parts)
    $marks = [char[]]@([char]0xFFFF, [char]34); $pieces = 1 + 2 * $texts.Count
    $v = New-Object object[] $n; $rows = 0; $single = $false
    while ($r.Read()) {
      if (-not $single) { try { [void]$r.GetValues($v) } catch { $single = $true } }  # a number of over 28 digits, which .NET's own kind can't hold
      if ($single) {
        for ($i = 0; $i -lt $n; $i++) {
          if ($kinds[$i] -match '^(decimal|numeric)' -and -not $r.IsDBNull($i)) { $v[$i] = $r.GetSqlDecimal($i).ToString() } else { $v[$i] = $r.GetValue($i) }
        }
      }
      $gone = 0; $i = [Array]::IndexOf($v, $null1)
      while ($i -ge 0) { $v[$i] = $none; $gone++; $i = [Array]::IndexOf($v, $null1, $i + 1) }
      foreach ($i in $bits) { if ($v[$i] -is [bool]) { $v[$i] = [int]$v[$i] } }
      foreach ($i in $bytes) { if ($v[$i] -is [byte[]]) { $v[$i] = '0x' + [BitConverter]::ToString($v[$i]).Replace('-', '').ToLowerInvariant() } }
      $line = [string]::Format($inv, $format, $v)
      if ($texts.Count -and $line.Split($marks).Length -ne $pieces + $gone) {  # a quote in a text, seldom enough to look for it only now
        foreach ($i in $texts) {
          if ($r.IsDBNull($i)) { continue }
          if ($v[$i].Contains($none)) { $err.WriteLine('ODD ' + $r.GetName($i)); [Environment]::Exit(2) }
          $v[$i] = $v[$i].Replace($quote, $quote + $quote)
        }
        $line = [string]::Format($inv, $format, $v)
      }
      $w.Write($line); $w.Write([char]10); $rows++
      if ($rows % 5000 -eq 0) { $err.WriteLine('ROWS ' + $rows) }
    }
    if ($r.NextResult()) { $err.WriteLine('MANY'); [Environment]::Exit(2) }
    $w.Flush(); $err.WriteLine('ROWS ' + $rows); $err.WriteLine('DONE')
    [Environment]::Exit(0)
  } catch {
    $e = $_.Exception
    while ($e.InnerException -and $e -isnot [Data.SqlClient.SqlException]) { $e = $e.InnerException }
    $number = 0; $class = 0; $said = $e.Message
    if ($e -is [Data.SqlClient.SqlException]) { $number = $e.Errors[0].Number; $class = $e.Errors[0].Class; $said = $e.Errors[0].Message }
    $err.WriteLine('ERROR ' + (ConvertTo-Json @{ step = $step; number = $number; class = $class; said = $said } -Compress))
    [Environment]::Exit(2)
  }
}
