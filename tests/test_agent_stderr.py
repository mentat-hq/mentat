"""What mentat prints on stderr. What the page makes of it: tests/test_webhost.py."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reading_a_command_prints_no_warning():
    code = ("import warnings\nfrom mentat import cli\n"
            "try: cli.main(['--version'])\nexcept SystemExit: pass\n"
            "warnings.warn_explicit('invalid escape sequence', SyntaxWarning, '<unknown>', 5)\n")  # as ast.parse gives it
    got = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=ROOT / "src")
    assert got.returncode == 0 and "SyntaxWarning" not in got.stderr, got.stderr
