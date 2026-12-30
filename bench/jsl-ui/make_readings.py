"""Writes readings.csv: 120 made-up film readings, 12 lots, 3 tools, two of them without a thickness. Always the same file."""
import csv
import random
from pathlib import Path

r = random.Random("jsl-ui")
shift = {"CVD-1": 0.0, "CVD-2": 0.9, "CVD-3": -0.4}
with (Path(__file__).parent / "readings.csv").open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Run", "Lot", "Tool", "Thickness", "Temperature", "Pressure"])
    for i in range(120):
        tool = r.choice(list(shift))
        thick = "" if i in (37, 81) else f"{r.gauss(100 + shift[tool] + (i > 90) * 0.8, 1.1):.2f}"
        w.writerow([i + 1, f"L{101 + i // 10}", tool, thick, f"{r.gauss(400, 2.5):.1f}", f"{r.gauss(2.5, 0.08):.3f}"])
