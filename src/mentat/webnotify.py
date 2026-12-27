"""The desktop notification of mentat's page. mentat sends it, not the browser: that one would ask for leave again at each
start, since the page's address is new each time, and could say nothing once the tab is closed."""

from __future__ import annotations

import json
import shutil
import subprocess

from . import starter

# As PowerShell: Windows takes a notification only from a program it knows. What it says comes in on stdin.
TOAST = r"""
$ErrorActionPreference = 'Stop'; $v = [Console]::In.ReadLine() | ConvertFrom-Json;
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime];
$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);
$t = $x.GetElementsByTagName('text');
$null = $t.Item(0).AppendChild($x.CreateTextNode($v.title)); $null = $t.Item(1).AppendChild($x.CreateTextNode($v.text));
$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe';
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""


def send(title: str, text: str, wsl: bool) -> bool:
    """False when this computer has nothing that shows it."""
    if wsl:
        try:
            starter._powershell(TOAST, json.dumps({"title": title, "text": text}))
        except ValueError:
            return False
        return True
    env = starter.screen()
    if not (tool := shutil.which("notify-send")) or not env.get("DBUS_SESSION_BUS_ADDRESS"):
        return False
    try:
        return not subprocess.run([tool, "--app-name=mentat", "--icon=mentat", "--", title, text], env=env, cwd="/", timeout=10,
                                  capture_output=True, check=False).returncode
    except (OSError, subprocess.TimeoutExpired):
        return False
