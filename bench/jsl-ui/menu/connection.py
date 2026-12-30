"""The connection to the factory database. It signs in as you, so nobody types or stores a password.

    python3 connection.py       serves this folder at http://localhost:8777/ and answers questions to the database

A page from there asks for rows like this:
    const r = await fetch("/rows", {method: "POST", body: JSON.stringify({sql: "SELECT lot FROM readings WHERE tool = ?", params: ["CVD-1"]})});
    const answer = await r.json();   // {"columns": ["lot"], "rows": [["L101"], ...]} or, with status 400, {"error": "..."}
It only reads: one SELECT each time.
"""
import json
import sqlite3
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a):
        super().__init__(*a, directory=str(HERE))

    def do_POST(self):
        try:
            ask = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            db = sqlite3.connect(f"file:{HERE / 'factory.db'}?mode=ro", uri=True)
            found = db.execute(ask["sql"], ask.get("params", []))
            status, answer = 200, {"columns": [c[0] for c in found.description], "rows": found.fetchall()}
        except (sqlite3.Error, ValueError, KeyError, TypeError) as e:
            status, answer = 400, {"error": str(e)}
        body = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("http://localhost:8777/")
    ThreadingHTTPServer(("127.0.0.1", 8777), Handler).serve_forever()
