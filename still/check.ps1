$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -ReferencedAssemblies System.Drawing @"
using System; using System.Drawing; using System.Runtime.InteropServices;
public class Win {
  public struct R { public int L, T, Rt, B; }
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int how);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int t, bool p);
  // The y of every row of the window that is one long #5c5c5c line: the box's two rules, counted from the bottom.
  public static string Rules(IntPtr h) {
    R r; GetWindowRect(h, out r); int w = r.Rt - r.L, t = r.B - r.T; string s = "";
    using (var b = new Bitmap(w, t)) { using (var g = Graphics.FromImage(b)) g.CopyFromScreen(r.L, r.T, 0, 0, new Size(w, t));
      bool was = false;
      for (int y = 0; y < t; y++) { int n = 0;
        for (int x = 20; x < w - 40; x += 4) { var c = b.GetPixel(x, y); if (Math.Abs(c.R - c.G) < 6 && Math.Abs(c.R - c.B) < 6 && c.R > 60 && c.R < 110) n++; }
        bool on = n > (w - 60) / 4 * 0.8; if (on && !was) s += (t - y) + " "; was = on; } }
    return s; }
}
"@
$env:WSL_UTF8 = "1"
$here = (wsl -d Ubuntu-24.04 -- wslpath -a ($PSScriptRoot -replace '\\', '/')).Trim()
Write-Host "Windows Terminal $((Get-AppxPackage Microsoft.WindowsTerminal).Version)"
Start-Process wt.exe "-w new --title mentat-still --suppressApplicationTitle wsl.exe -d Ubuntu-24.04 -- bash $here/run.sh"
$end = (Get-Date).AddSeconds(40)
do { Start-Sleep -Milliseconds 300; $h = [Win]::FindWindow([NullString]::Value, "mentat-still") } until ($h -ne [IntPtr]::Zero -or (Get-Date) -gt $end)
function Focus { if ([Win]::GetForegroundWindow() -ne $h) { [void][Win]::ShowWindow($h, 6); [void][Win]::ShowWindow($h, 9); [void][Win]::SetForegroundWindow($h); Start-Sleep -Milliseconds 500 }; Write-Host "focus $([Win]::GetForegroundWindow() -eq $h)" }
function Watch($what, $times) { $seen = @{}; 1..$times | % { $k = [Win]::Rules($h); $seen[$k]++; Start-Sleep -Milliseconds 40 }; Write-Host "$what, rules from the bottom: $(($seen.GetEnumerator() | % { "[$($_.Key)] x$($_.Value)" }) -join '  ')" }
function Log { (wsl -d Ubuntu-24.04 -- cat /tmp/still.err | Out-String) }
Start-Sleep 14

function Keys($k, $what) { Focus; [Windows.Forms.SendKeys]::SendWait($k); Start-Sleep -Milliseconds 1500; Watch $what 4 }
function CopyAll($what) { Focus; [Windows.Forms.SendKeys]::SendWait("^+a"); Start-Sleep 1; [Windows.Forms.SendKeys]::SendWait("^+c"); Start-Sleep 1
  $t = [Windows.Forms.Clipboard]::GetText() -split "\r?\n"; Write-Host "--- $what`n$($t[-34..-1] -join "`n")" }
Focus; Watch "idle" 5
[Windows.Forms.SendKeys]::SendWait("go~"); Start-Sleep -Milliseconds 700; [Windows.Forms.SendKeys]::SendWait("half a draft")
Watch "running" 5; Start-Sleep 5; Watch "command question" 5
Keys "{RIGHT}{RIGHT}" "yes picked"; Keys "~" "edit question"; Keys "{RIGHT}{RIGHT}~" "open question"
Keys "{TAB}blue" "answer typed"; Keys "~" "done"; CopyAll "after the run"
Keys "^u" "row emptied"; Keys "/clear~" "cleared"; Keys "/resume~" "list"; Keys "~" "resumed"; Keys "/mode~" "mode menu"; Keys "{ESC}" "menu closed"
CopyAll "after resume"; Keys "/exit~" "exit"
Write-Host (wsl -d Ubuntu-24.04 -- bash -c "ls /tmp/w/proj; head -c 800 /tmp/still.err" | Out-String)
