"""Pictures for the terminal chat: from the clipboard or a file, shown as [Image #1] in the message being typed."""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlparse

KINDS = re.compile(rb"\x89PNG\r\n|\xff\xd8\xff|GIF8|BM.{4}\0{4}", re.S)  # what the engine reads: PNG, JPEG, GIF, BMP
MAX_BYTES = 30 * 1024 * 1024
TAG = re.compile(r"\[Image #(\d{1,6})\]")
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
        return None, "the clipboard didn't answer; try again"
    if windows and not answered:
        return None, "PowerShell is missing or failed"
    return None, ("" if windows else _missing_tool()) or "no image found in clipboard"


def clipboard_text() -> str:
    """The clipboard's text, "" when there is none. For Ctrl+V and Alt+V, which reach mentat instead of the terminal."""
    tools = [["wl-paste", "--no-newline", "--type", "text"], ["xclip", "-selection", "clipboard", "-o"]]
    if os.environ.get("WSL_DISTRO_NAME") or os.name == "nt":
        tools.insert(0, ["powershell.exe", "-NoProfile", "-Command", "[Console]::OutputEncoding="
                         "[Text.Encoding]::UTF8; [Console]::Write((Get-Clipboard -Raw))"])
    for tool in tools:
        if shutil.which(tool[0]):
            try:
                res = subprocess.run(tool, capture_output=True, stdin=subprocess.DEVNULL,
                                     timeout=POWERSHELL_S if "powershell" in tool[0] else TOOL_S)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if res.returncode == 0 and res.stdout:
                return res.stdout.decode("utf-8", "replace").lstrip("\ufeff")
    return ""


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
        return "no clipboard here (SSH?): paste a path"
    return "" if shutil.which(tool) else f"{tool} is missing: install {package}"


def path_of(text: str, root: Path | None = None) -> Path | None:
    """The file a paste names, when the paste is one path and nothing else: quoted, escaped, file:// or C:\\."""
    text = text.strip()
    if not text or "\n" in text or "\r" in text or len(text) > 4096:
        return None
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    if text.startswith("file://"):
        text = unquote(urlparse(text.replace("#", "%23").replace("?", "%3F")).path)
        if re.match(r"/[A-Za-z]:/", text):
            text = text[1:]
    if os.name != "nt" and re.match(r"[A-Za-z]:[\\/]|\\\\", text):  # a Windows path, pasted into WSL
        if not shutil.which("wslpath"):
            return None
        try:
            text = subprocess.run(["wslpath", "-u", text], capture_output=True, timeout=TOOL_S,
                                  stdin=subprocess.DEVNULL).stdout.decode("utf-8", "ignore").strip()
        except (OSError, subprocess.TimeoutExpired):
            return None
    names = [text] if os.name == "nt" else [text, re.sub(r"\\(.)", r"\1", text)]  # dropped files: my\ picture.png
    for name in filter(None, names):
        try:
            p = (root or Path.cwd()) / Path(name).expanduser()
            if p.is_file():
                return p
        except (OSError, RuntimeError, ValueError):  # too long, no such ~user, a NUL
            pass
    return None


def from_file(path: Path) -> str | None:
    """A picture file as base64, None when it isn't one the engine reads."""
    try:
        with path.open("rb") as f:
            if not KINDS.match(f.read(10)) or path.stat().st_size > MAX_BYTES:
                return None
        return base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None


class Tray:
    """The pictures of this chat. Numbers never repeat, so a message brought back with Up finds its own picture.
    They go on from the saved history's: a tag from an earlier chat has no picture, and must not get a new one."""

    def __init__(self, root: Path | None = None, history: Path | None = None):
        self.root = root
        try:
            past = history.read_text(encoding="utf-8", errors="replace") if history else ""
        except OSError:
            past = ""
        self._last = max(map(int, TAG.findall(past)), default=0)
        self._items: dict[int, tuple[str, str]] = {}  # number: (base64, the pasted path or "")

    def add(self, b64: str, pasted: str = "") -> str:
        self._last += 1
        self._items[self._last] = (b64, pasted)
        return f"[Image #{self._last}]"

    def paste(self, text: str) -> str:
        """What a paste puts in the message: the tag when it is one picture's path, else the text itself."""
        path = path_of(text, self.root)
        b64 = from_file(path) if path else None
        return self.add(b64, text.strip()) if b64 else text

    def before(self, text: str) -> tuple[int, str] | None:
        """(length, text to put back) of the picture tag that `text` ends with: one Backspace removes it all."""
        m = re.search(TAG.pattern + r"\Z", text)
        item = self._items.get(int(m[1])) if m else None
        return (len(m[0]), item[1]) if item else None

    def of(self, text: str) -> list[str] | None:
        """The pictures whose tags are in the message, in order, each once."""
        found = [self._items[n][0] for n in dict.fromkeys(int(x) for x in TAG.findall(text)) if n in self._items]
        return found or None


def paste_command(ui, box, prompt: str) -> str | None:
    """/paste: the picture to send with `prompt`. Without a prompt it goes into the next message as a tag."""
    from .working import during
    b64, why = during(ui, from_clipboard)
    if b64 and box and not prompt:
        box.typed = box.pictures.add(b64)
        return None
    ui.info("attached clipboard screenshot" if b64 else why)
    return b64
