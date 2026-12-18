#!/usr/bin/env python3
"""Show the GPU queue (see src/mentat/gpuqueue.py): `python3 scripts/gpu_queue.py [--json]`."""
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parent.parent / "src" / "mentat" / "gpuqueue.py"), run_name="__main__")
