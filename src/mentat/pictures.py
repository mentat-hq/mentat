"""Pictures for the terminal chat: reading one from the clipboard."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess

POWERSHELL_S, TOOL_S = 10, 5  # PowerShell needs seconds to start; the Linux tools answer at once
_PS = ("Add-Type -AssemblyName System.Windows.Forms; "
       "$img=[System.Windows.Forms.Clipboard]::GetImage(); "
       "if($img){$ms=New-Object IO.MemoryStream; "
       "$img.Save($ms,[System.Drawing.Imaging.ImageFormat]::Png); "
       "[Convert]::ToBase64String($ms.ToArray())}")


def from_clipboard() -> tuple[str | None, str]:
    """(the clipboard's picture as base64 PNG, "") or (None, why there is none, for the person).

    On Windows and WSL PowerShell is asked first, then the Linux tools: WSLg has a clipboard of its own."""
    slow = answered = False
    windows = bool(os.environ.get("WSL_DISTRO_NAME")) or os.name == "nt"
    if windows:
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        if ps:
            try:  # bytes, not text: PowerShell's errors come in the console's own code page
                res = subprocess.run([ps, "-NoProfile", "-Command", _PS], capture_output=True,
                                     timeout=POWERSHELL_S, stdin=subprocess.DEVNULL)
                answered = res.returncode == 0
                b64 = res.stdout.decode("ascii", "ignore").strip()
                if answered and b64.startswith("iVBOR"):  # a PNG
                    return b64, ""
            except subprocess.TimeoutExpired:
                slow = True
            except OSError:  # WSL with Windows programs switched off
                pass
    for tool in (["wl-paste", "--type", "image/png"], ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"]):
        if not shutil.which(tool[0]):
            continue
        try:
            res = subprocess.run(tool, capture_output=True, timeout=TOOL_S, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            slow = True
            continue
        except OSError:
            continue
        if res.returncode == 0 and res.stdout:
            return base64.b64encode(res.stdout).decode("ascii"), ""
    if slow:
        return None, "the clipboard didn't answer in time; try /paste again"
    if windows and not answered:
        return None, "can't read the Windows clipboard: PowerShell is missing or failed"
    return None, ("" if windows else _missing_tool()) or "no image found in clipboard"


def _missing_tool() -> str:
    """What to install when no tool for this desktop's clipboard is there, "" when one is."""
    x11 = os.environ.get("DISPLAY")
    if x11 and shutil.which("xclip"):  # reads a Wayland desktop's clipboard too, through XWayland
        return ""
    if os.environ.get("WAYLAND_DISPLAY"):
        tool, package = "wl-paste", "wl-clipboard"
    elif x11:
        tool, package = "xclip", "xclip"
    else:
        return "can't read a clipboard here: this terminal has no desktop (SSH?)"
    return "" if shutil.which(tool) else f"can't read the clipboard: {tool} is missing (install the {package} package)"
