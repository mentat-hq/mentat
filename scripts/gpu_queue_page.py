#!/usr/bin/env python3
"""Write the GPU queue page with a snapshot baked in: `python3 scripts/gpu_queue_page.py OUT.html`.
Viewers outside the installed desktop app see this snapshot; the app on the computer with the queue reads it live."""
import json
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
snap = json.loads(subprocess.run([sys.executable, str(here / "gpu_queue.py"), "--json"],
                                 capture_output=True, text=True, check=True).stdout)
for job in snap["running"] + snap["waiting"]:
    job.pop("cmd", None)  # command lines can hold local paths: keep them out of the published page
page = (here / "gpu_queue_page.html").read_text()
tag = '<script id="snapshot" type="application/json">'
page = page.replace(tag + "null</script>", tag + json.dumps(snap).replace("<", "\\u003c") + "</script>")
Path(sys.argv[1]).write_text(page)
