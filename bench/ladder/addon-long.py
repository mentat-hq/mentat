"""bench/ladder/addon.py for its slowest card, hard-c: six runs that all may take 30 minutes. Same rule, more hours."""
import runpy

MODEL = "qwen3.8:27b-q3"
HOURS = 3.5
DOWNLOAD_GB = 0.4
globals().update({k: v for k, v in runpy.run_path("bench/ladder/addon.py").items() if k not in ("MODEL", "HOURS", "DOWNLOAD_GB", "__doc__")})
