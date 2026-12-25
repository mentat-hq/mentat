"""Draws mentat's three diagrams, each for dark and light pages: privacy, architecture, states.

  python3 docs/diagrams/draw.py           write the SVG files next to this script
  python3 docs/diagrams/draw.py --check   exit 1 if a file differs from what the script draws

Edit the picture here, never in the SVG. Accent colours come from vscode-extension/media/palette.css.
"""
import re
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
PALETTE = HERE.parents[1] / "vscode-extension" / "media" / "palette.css"
# palette.css tints VS Code's own surfaces, which a page outside VS Code doesn't have: these stand in for them.
SURFACES = {
    "dark": {"page": "#1f1e1c", "box": "#2b2926", "line": "#57524a", "text": "#e6e1d8", "quiet": "#b3aca0", "arrow": "#a39c90"},
    "light": {"page": "#fbf7ee", "box": "#fffdf8", "line": "#cdbf9f", "text": "#3d2810", "quiet": "#6a5434", "arrow": "#7d6a4a"},
}


def colours(theme: str) -> dict:
    """The theme's accents. palette.css sets them on `body`, and `body.vscode-light` replaces some."""
    css = PALETTE.read_text(encoding="utf-8")
    found = {}
    for rule in ["body"] + (["body.vscode-light"] if theme == "light" else []):
        for block in re.findall(rf"^{re.escape(rule)} \{{([^}}]*)\}}", css, re.M):
            found.update(re.findall(r"--m-([\w-]+): (#[0-9a-f]{6})", block))
    return {**SURFACES[theme], "you": found["spice"], "out": found["warn"], "bad": found["danger"], "model": found["teal"]}


class Picture:
    def __init__(self, theme: str, width: int, height: int, title: str, desc: str):
        self.c, self.w, self.h, self.title, self.desc = colours(theme), width, height, title, desc
        self.frames, self.lines, self.boxes, self.labels = [], [], [], []

    def text(self, x, y, s, size=12.5, colour="quiet", weight=400, anchor="middle", halo=False) -> str:
        edge = f' stroke="{self.c["page"]}" stroke-width="5" paint-order="stroke" stroke-linejoin="round"' if halo else ""
        return (f'<text x="{x:g}" y="{y:g}" font-size="{size:g}" font-weight="{weight}" fill="{self.c[colour]}" '
                f'text-anchor="{anchor}"{edge}>{escape(s, quote=False)}</text>')

    def frame(self, x, y, w, h, name="", dashed=False, colour="line"):
        dash = ' stroke-dasharray="2 6"' if dashed else ""
        self.frames.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="none" stroke="{self.c[colour]}" '
                           f'stroke-width="1.3" stroke-linecap="round"{dash}/>')
        if name:
            self.labels.append(self.text(x + 14, y + 19, name, colour="quiet", weight=600, anchor="start"))

    def box(self, x, y, w, h, name, sub=(), colour="line"):
        self.boxes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{self.c["box"]}" '
                          f'stroke="{self.c[colour]}" stroke-width="{1.3 if colour == "line" else 2}"/>')
        top = y + h / 2 - (len(sub) * 15.5) / 2 + 5
        self.boxes.append(self.text(x + w / 2, top, name, 14.5, "text", 600))
        for i, line in enumerate(sub):
            self.boxes.append(self.text(x + w / 2, top + 16.5 + 15.5 * i, line))

    def arrow(self, *points, both=False, dashed=False, colour="arrow"):
        """A line through the points with rounded corners and a small, soft, filled head. No open heads: they read as chevrons."""
        at = [complex(*p) for p in points]
        d = f"M{at[0].real:g} {at[0].imag:g}"
        for a, b, c in zip(at, at[1:], at[2:]):
            r = min(10, abs(a - b) / 2, abs(c - b) / 2)
            p, q = b + (a - b) / abs(a - b) * r, b + (c - b) / abs(c - b) * r
            d += f"L{p.real:g} {p.imag:g}Q{b.real:g} {b.imag:g} {q.real:g} {q.imag:g}"
        d += f"L{at[-1].real:g} {at[-1].imag:g}"
        dash = ' stroke-dasharray="1 6"' if dashed else ""
        self.lines.append(f'<path d="{d}" fill="none" stroke="{self.c[colour]}" stroke-width="1.7" stroke-linecap="round"{dash}/>')
        for tip, before in [(at[-1], at[-2])] + ([(at[0], at[1])] if both else []):
            u = (tip - before) / abs(tip - before)
            head = "L".join(f"{z.real:g} {z.imag:g}" for z in (tip - 3 * u, tip - (8.5 + 3j) * u, tip - (8.5 - 3j) * u))
            self.lines.append(f'<path d="M{head}Z" fill="{self.c[colour]}" stroke="{self.c[colour]}" stroke-width="4" '
                              'stroke-linejoin="round"/>')

    def label(self, x, y, *lines, anchor="middle", colour="quiet"):
        self.labels += [self.text(x, y + 15 * i, s, anchor=anchor, colour=colour, halo=True) for i, s in enumerate(lines)]

    def svg(self) -> str:
        body = [*self.frames, *self.lines, *self.labels, *self.boxes]
        return "\n".join([
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" '
            'role="img" aria-labelledby="t d" font-family="system-ui, -apple-system, \'Segoe UI\', Roboto, \'Noto Sans\', sans-serif">',
            f'<title id="t">{escape(self.title)}</title>', f'<desc id="d">{escape(self.desc)}</desc>',
            f'<rect width="{self.w}" height="{self.h}" rx="16" fill="{self.c["page"]}"/>',
            self.text(20, 30, self.title, 17, "text", 600, "start"), *body, "</svg>", ""])


def privacy(theme: str) -> Picture:
    p = Picture(theme, 960, 440, "What stays on your computer",
                "You, mentat, the AI model and your code are on your computer. Downloads come in from the internet. "
                "Commands and tools that mentat runs can send data out.")
    p.frame(16, 48, 556, 346, "your computer")
    p.frame(732, 48, 212, 346, "internet and other machines", dashed=True)
    p.box(36, 186, 134, 80, "you", ["ask in plain words"], "you")
    p.box(300, 78, 244, 62, "AI model", ["runs on this computer"], "model")
    p.box(300, 186, 244, 80, "mentat", ["asks before it edits, by default"])
    p.box(300, 312, 244, 62, "your code and chats", ["kept on your disk"])
    p.box(746, 78, 184, 72, "downloads", ["mentat, the engine,", "the model"])
    p.box(746, 190, 184, 72, "commands it runs", ["git push, pip install, curl"])
    p.box(746, 302, 184, 72, "tools already set up", ["SSH hosts, MCP servers,", "other AI agents"])
    p.arrow((170, 226), (300, 226), both=True)
    p.label(235, 216, "request, answer")
    p.arrow((422, 186), (422, 140), both=True)
    p.label(434, 167, "requests go only here", anchor="start")
    p.arrow((422, 266), (422, 312), both=True)
    p.label(434, 293, "reads, edits, saves", anchor="start")
    p.arrow((746, 114), (586, 114), (586, 204), (544, 204))
    p.label(660, 90, "files come in, at", "setup and update")
    p.arrow((544, 226), (746, 226), dashed=True, colour="out")
    p.label(660, 202, "asks first, except tests", "and modes you chose")
    p.arrow((544, 248), (586, 248), (586, 338), (746, 338), dashed=True, colour="out")
    p.label(660, 314, "only the ones", "set up here")
    p.arrow((24, 416), (58, 416), dashed=True, colour="out")
    p.label(68, 420, "data can leave here", anchor="start")
    p.label(944, 420, "no account  ·  no telemetry  ·  \"mentat offline on\" stops mentat's own model and engine downloads", anchor="end")
    return p


def architecture(theme: str) -> Picture:
    p = Picture(theme, 970, 610, "How mentat is built",
                "The VS Code extension and the CLI start one Python process, the mentat agent. It holds the orchestrator, "
                "the worker, the tools and the approvals, and talks to a llama.cpp server on the same computer.")
    p.frame(12, 44, 946, 444, "your computer")
    p.frame(12, 504, 946, 94, "outside", dashed=True)
    p.box(26, 74, 176, 60, "chats and settings", ["~/.local/share/mentat,", "~/.config/mentat"])
    p.box(330, 74, 290, 60, "llama.cpp server", ["runs the model, only on 127.0.0.1"], "model")
    p.box(772, 74, 160, 60, "model files", ["on disk"])
    p.frame(26, 172, 164, 186, "VS Code")
    p.box(36, 200, 144, 56, "chat panel", ["no network access"], "you")
    p.box(36, 290, 144, 56, "extension host", ["starts the agent"])
    p.box(36, 408, 144, 62, "mentat CLI", ["terminal chat,", "setup, update"], "you")
    p.frame(276, 172, 394, 298)
    p.labels.append(p.text(471, 193, "mentat agent, one Python process", weight=600))
    p.box(290, 206, 128, 78, "orchestrator", ["answers, or", "hands work on"])
    p.box(520, 206, 136, 78, "worker", ["fresh context", "for each job"])
    p.box(290, 362, 128, 92, "approvals", ["modes, allow-list,", "secrets, sandbox"])
    p.box(520, 362, 136, 92, "tools", ["files, search,", "commands, SSH,", "MCP"])
    p.box(772, 196, 160, 60, "project files", ["your folder or", "a git worktree"])
    p.box(772, 292, 160, 60, "shell commands", ["unasked ones: write", "sandbox on Linux"])
    p.box(772, 394, 160, 60, "MCP servers", ["local programs from", "your config files"])
    p.box(26, 530, 164, 56, "GitHub, Docker Hub", ["downloads, PR lists"])
    p.box(500, 530, 176, 56, "SSH hosts", ["from ~/.ssh/config"])
    p.box(772, 530, 160, 56, "the internet", ["whatever they reach"])
    p.arrow((108, 256), (108, 290), both=True)
    p.label(118, 277, "messages", anchor="start")
    p.arrow((180, 318), (276, 318), both=True)
    p.label(233, 309, "JSON lines")
    p.arrow((108, 346), (108, 408))
    p.label(118, 380, "update, downloads", anchor="start")
    p.arrow((180, 439), (276, 439), both=True)
    p.label(228, 430, "chat")
    p.arrow((108, 470), (108, 530), dashed=True, colour="out")
    p.arrow((302, 172), (302, 104), (202, 104))
    p.label(252, 95, "saves")
    p.arrow((354, 206), (354, 134), both=True)
    p.arrow((588, 206), (588, 134), both=True)
    p.label(471, 157, "requests, answers")
    p.arrow((620, 104), (772, 104))
    p.label(696, 95, "loads")
    p.arrow((418, 245), (520, 245), both=True)
    p.label(469, 235, "job, steer")
    p.label(469, 263, "report")
    p.arrow((588, 284), (588, 362), both=True)
    p.label(578, 328, "call, result", anchor="end")
    p.arrow((520, 408), (418, 408), both=True)
    p.label(469, 398, "may I?")
    p.label(469, 426, "yes, no")
    p.arrow((656, 384), (694, 384), (694, 226), (772, 226))
    p.label(733, 202, "reads,", "edits")
    p.arrow((656, 404), (708, 404), (708, 322), (772, 322))
    p.label(740, 313, "runs")
    p.arrow((656, 424), (772, 424))
    p.label(722, 443, "starts, calls")
    p.arrow((588, 454), (588, 530), dashed=True, colour="out")
    p.arrow((852, 454), (852, 530), dashed=True, colour="out")
    p.arrow((932, 322), (945, 322), (945, 558), (932, 558), dashed=True, colour="out")
    return p


def states(theme: str) -> Picture:
    p = Picture(theme, 970, 560, "One request, from message to answer",
                "The orchestrator decides, a worker run loops between model calls and tools, then the orchestrator "
                "reviews the result. A request ends as done, not finished, stopped, error or interrupted.")
    p.frame(92, 66, 720, 434)
    p.frame(108, 196, 654, 262, "worker run")
    p.boxes.append(f'<circle cx="40" cy="116" r="7" fill="{p.c["text"]}"/>')
    p.box(112, 86, 160, 60, "deciding", ["orchestrator reads it"])
    p.box(400, 86, 140, 60, "new worker", ["fresh context,", "edits kept"])
    p.box(656, 86, 136, 60, "reviewing", ["builds the report", "from facts"])
    p.box(122, 246, 140, 60, "compacting", ["chat summarised", "to fit"])
    p.box(364, 246, 170, 60, "model call", ["reads, thinks, writes"], "model")
    p.box(606, 246, 142, 60, "tool running", ["read, edit, command"])
    p.box(122, 380, 140, 60, "engine lost", ["waits up to", "3 minutes"])
    p.box(364, 380, 170, 60, "checking", ["tests and lint, if", "files changed"])
    p.box(606, 380, 142, 60, "waiting for you", ["approval or question"], "you")
    p.box(846, 86, 112, 60, "done", ["clean run"])
    p.box(846, 172, 112, 60, "not finished", ["checks fail, loop,", "or skipped step"])
    p.box(846, 266, 112, 60, "stopped", ["you, or too", "many restarts"])
    p.box(846, 346, 112, 60, "error", ["model or", "engine fails"], "bad")
    p.box(846, 426, 112, 60, "interrupted", ["mentat or the", "window closes"])
    p.arrow((52, 116), (112, 116))
    p.label(40, 98, "message")
    p.arrow((192, 86), (192, 52), (902, 52), (902, 86))
    p.label(547, 45, "answers directly")
    p.arrow((192, 146), (192, 178), (400, 178), (400, 246))
    p.label(290, 170, "hands work to a worker")
    p.arrow((436, 146), (436, 246))
    p.arrow((518, 196), (518, 146))
    p.label(528, 183, "stalled", anchor="start")
    p.arrow((656, 116), (540, 116))
    p.label(598, 107, "retry, next step")
    p.arrow((704, 196), (704, 146))
    p.label(694, 183, "loop, step limit", anchor="end")
    p.arrow((474, 246), (474, 222), (512, 222), (512, 246))
    p.label(522, 226, "steer, retry", anchor="start")
    p.arrow((364, 264), (262, 264), both=True)
    p.label(313, 255, "nearly full")
    p.arrow((262, 410), (320, 410), (320, 290), (364, 290), both=True)
    p.label(310, 344, "connection drops,", "comes back", anchor="end")
    p.arrow((534, 264), (606, 264))
    p.label(570, 255, "tool call")
    p.arrow((606, 288), (534, 288))
    p.label(570, 304, "result")
    p.arrow((652, 306), (652, 380))
    p.label(644, 338, "asks", anchor="end")
    p.arrow((702, 380), (702, 306))
    p.label(710, 338, "yes, no", anchor="start")
    p.arrow((606, 410), (566, 410), (566, 336), (510, 336), (510, 306))
    p.label(572, 364, "15 s skip", anchor="start")
    p.arrow((388, 306), (388, 380))
    p.label(396, 354, "answer", anchor="start")
    p.arrow((456, 380), (456, 306))
    p.label(464, 368, "fix, up to 3", anchor="start")
    p.arrow((449, 440), (449, 478), (778, 478), (778, 146))
    p.label(614, 471, "passed, nothing to check, or still failing")
    p.arrow((792, 104), (846, 104))
    p.arrow((792, 128), (828, 128), (828, 202), (846, 202))
    for y in (296, 376, 456):
        p.arrow((812, y), (846, y))
    p.arrow((902, 486), (902, 526), (40, 526), (40, 128), dashed=True)
    p.label(471, 519, "you say \"continue\"")
    return p


def main() -> int:
    stale = []
    for draw in (privacy, architecture, states):
        for theme in SURFACES:
            file, svg = HERE / f"{draw.__name__}-{theme}.svg", draw(theme).svg()
            if "--check" not in sys.argv:
                file.write_text(svg, encoding="utf-8", newline="\n")
            elif not file.exists() or file.read_text(encoding="utf-8") != svg:
                stale.append(file.name)
    if stale:
        print("run python3 docs/diagrams/draw.py: out of date:", ", ".join(stale))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
