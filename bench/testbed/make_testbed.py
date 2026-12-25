"""Writes the test projects: etl and frontend, each a repo of its own, and app, the same two halves in one repo.

    python3 make_testbed.py FOLDER     # FOLDER must not exist yet
Every file and date is fixed, so the starting commit (tag `start`) always has the same id."""
import os
import subprocess
import sys
from pathlib import Path

ETL = {
    "README.md": """# Orders data

Reads the shop's orders from `orders.csv`, adds them up per day and serves the result as JSON. Python with FastAPI.
""",
    "AGENTS.md": """- Amounts are whole cents everywhere in this code. Only the page turns them into dollars.
- Every change to `transform.py` gets a test in `tests/`.
""",
    "pyproject.toml": """[project]
name = "orders-data"
version = "0.1.0"
requires-python = ">=3.10"
dependencies = ["fastapi>=0.115,<1", "uvicorn>=0.30,<1"]

[dependency-groups]
dev = ["pytest>=8"]

[tool.uv]
package = false

[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
""",
    ".gitignore": "__pycache__/\n.pytest_cache/\n.venv/\n",
    "orders.csv": """id,day,item,amount,discount
1,2026-12-21,Mug,1250,
2,2026-12-21,Poster,1800,300
3,2026-12-22,Lamp,4500,
4,2026-12-22,Mug,1250,250
5,2026-12-22,Notebook,900,
6,2026-12-23,Poster,1800,
""",
    "transform.py": '''"""From orders.csv to one line per day."""
import csv
from pathlib import Path

ORDERS = Path(__file__).with_name("orders.csv")


def load(path=ORDERS):
    with open(path, newline="") as f:
        return [clean(row) for row in csv.DictReader(f)]


def clean(row):
    return {"day": row["day"], "item": row["item"], "amount": int(row["amount"]), "discount": int(row["discount"] or 0)}


def per_day(orders):
    """[{"day", "total"}], oldest first, in cents after discounts."""
    days = {}
    for order in orders:
        days[order["day"]] = days.get(order["day"], 0) + order["amount"] - order["discount"]
    return [{"day": day, "total": total} for day, total in sorted(days.items())]
''',
    "main.py": '''"""The API that the page reads."""
from fastapi import FastAPI

from transform import load, per_day

app = FastAPI(title="Orders")


@app.get("/api/days")
def days():
    return per_day(load())
''',
    "tests/test_transform.py": '''from transform import clean, load, per_day


def test_an_empty_discount_is_zero():
    assert clean({"day": "2026-12-21", "item": "Mug", "amount": "1250", "discount": ""})["discount"] == 0


def test_the_file_loads():
    assert len(load()) == 6


def test_totals_are_after_discounts():
    orders = [{"day": "a", "amount": 500, "discount": 100}, {"day": "a", "amount": 50, "discount": 0}]
    assert per_day(orders) == [{"day": "a", "total": 450}]


def test_days_come_oldest_first():
    assert [d["day"] for d in per_day(load())] == ["2026-12-21", "2026-12-22", "2026-12-23"]
''',
}

FRONTEND = {
    "README.md": """# Orders page

One page that shows the shop's sales per day. React with Vite. It gets its numbers from the orders API.
""",
    "AGENTS.md": """- Plain JavaScript, no TypeScript and no new packages.
- Everything that turns a value into text is in `src/format.js` and has a test in `test/`.
""",
    "package.json": """{
  "name": "orders-page",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "test": "node --test"
  },
  "dependencies": {
    "react": "19.3.1",
    "react-dom": "19.3.1"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "4.7.0",
    "vite": "5.4.21"
  }
}
""",
    ".gitignore": "node_modules/\ndist/\n",
    "vite.config.js": """import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
""",
    "index.html": """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Orders</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
""",
    "src/main.jsx": """import { createRoot } from "react-dom/client";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(<App />);
""",
    "src/App.jsx": """import { useEffect, useState } from "react";
import { day, money } from "./format.js";

export default function App() {
  const [days, setDays] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetch("/api/days")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(setDays)
      .catch(() => setFailed(true));
  }, []);

  if (failed) return <p>The orders could not be loaded.</p>;
  if (!days) return <p>Loading</p>;
  return (
    <table>
      <tbody>
        {days.map((d) => (
          <tr key={d.day}>
            <td>{day(d.day)}</td>
            <td>{money(d.total)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
""",
    "src/format.js": """export function money(cents) {
  return `$${(cents / 100).toFixed(2)}`;
}

export function day(iso) {
  const [y, m, d] = iso.split("-");
  return `${m}/${d}/${y}`;
}
""",
    "test/format.test.js": """import assert from "node:assert/strict";
import test from "node:test";
import { day, money } from "../src/format.js";

test("cents become dollars", () => assert.equal(money(1250), "$12.50"));
test("a day is month first", () => assert.equal(day("2026-12-24"), "12/24/2026"));
""",
}

APP = {
    "README.md": """# Orders

Shows a shop's sales per day. `frontend` is the page (React), `backend` reads the orders and serves them (FastAPI).
""",
    **{f"backend/{k}": v for k, v in ETL.items()},
    **{f"frontend/{k}": v for k, v in FRONTEND.items()},
}
LOCKS = Path(__file__).with_name("locks")  # uv.lock and package-lock.json, made once with the network on


def git(folder, *args):
    who = {f"GIT_{x}_{k}": v for x in ("AUTHOR", "COMMITTER")
           for k, v in (("NAME", "mentat testbed"), ("EMAIL", "testbed@localhost"), ("DATE", "2026-12-25T00:00:00Z"))}
    subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, env={**os.environ, **who})


def write(folder, files, parts):
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    for part, lock in parts:
        if (LOCKS / lock).exists():
            (folder / part / lock).write_text((LOCKS / lock).read_text())
    git(folder, "init", "-q", "-b", "main")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "Orders: the start of every test")
    git(folder, "tag", "start")


def make(top):
    top.mkdir(parents=True)
    write(top / "testbed-etl", ETL, [("", "uv.lock")])
    write(top / "testbed-frontend", FRONTEND, [("", "package-lock.json")])
    write(top / "testbed-app", APP, [("backend", "uv.lock"), ("frontend", "package-lock.json")])


if __name__ == "__main__":
    make(Path(sys.argv[1]).resolve())
