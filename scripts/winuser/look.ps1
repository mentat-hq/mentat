Add-Type -Namespace M -Name N -MemberDefinition @'
[DllImport("mpr.dll", EntryPoint="WNetGetUserA", CharSet=CharSet.Ansi)] public static extern uint Who(IntPtr name, System.Text.StringBuilder user, ref ulong len);
[DllImport("secur32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern byte GetUserNameExW(int f, System.Text.StringBuilder b, ref uint n);
'@
$b = New-Object Text.StringBuilder 256; [uint64]$n = 256
$r = [M.N]::Who([IntPtr]::Zero, $b, [ref]$n)
$short = (whoami).Split('\')[-1]
"WNetGetUserA: code=$r text=[$b]"
"whoami: [$(whoami)]  same as WNetGetUserA (case kept): $($short -ceq "$b"), (case ignored): $($short -eq "$b")"
"Environment: UserName=[$([Environment]::UserName)] USERDOMAIN=[$env:USERDOMAIN] USERDNSDOMAIN=[$env:USERDNSDOMAIN]"
$o = cmd /c "whoami /upn 2>&1"; "whoami /upn: exit=$LASTEXITCODE text=[$o]"
$o = cmd /c "whoami /upn 2>nul"; "whoami /upn, stdout only: exit=$LASTEXITCODE text=[$o]"
$o = cmd /c "whoami /fqdn 2>&1"; "whoami /fqdn: exit=$LASTEXITCODE text=[$o]"
foreach ($f in 2, 3, 8, 12) { $b = New-Object Text.StringBuilder 512; [uint32]$m = 512; $k = [M.N]::GetUserNameExW($f, $b, [ref]$m); $e = [Runtime.InteropServices.Marshal]::GetLastWin32Error(); "GetUserNameEx($f): ok=$k error=$(if ($k) {0} else {$e}) text=[$b]" }
$cs = Get-CimInstance Win32_ComputerSystem; "Computer: PartOfDomain=$($cs.PartOfDomain) Domain=[$($cs.Domain)] DNS suffix=[$((Get-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters).Domain)]"
$d = dsregcmd /status; "dsregcmd: exit=$LASTEXITCODE"; $d | Select-String 'AzureAdJoined|DomainJoined|DomainName|WorkplaceJoined|Executing Account|AzureAdPrt ' | ForEach-Object { $_.Line.Trim() }
