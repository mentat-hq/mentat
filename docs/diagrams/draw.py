"""Draws mentat's diagrams, each for dark and light pages: privacy, architecture, command, states, safer, goal.

  python3 docs/diagrams/draw.py           write the SVG files next to this script
  python3 docs/diagrams/draw.py --check   exit 1 if a file differs from what the script draws

Edit the picture here, never in the SVG. Accent colours come from src/mentat/page/media/palette.css.
"""
import re
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
PALETTE = HERE.parents[1] / "src" / "mentat" / "page" / "media" / "palette.css"
# palette.css tints the surfaces of theme.css: these stand in for them.
SURFACES = {
    "dark": {"page": "#1f1e1c", "box": "#2b2926", "line": "#57524a", "text": "#e6e1d8", "quiet": "#b3aca0", "arrow": "#a39c90"},
    "light": {"page": "#fbf7ee", "box": "#fffdf8", "line": "#cdbf9f", "text": "#3d2810", "quiet": "#6a5434", "arrow": "#7d6a4a"},
}

# Sietch's own sign, a rock shelter, as in mentat's settings.
SIGN = "M1.8 13.3H5.8C5.8 10.8 6.6 9.2 8 9.2S10.2 10.8 10.2 13.3H14.2L12.4 4.2Q12.1 2.7 10.8 2.7H9Q7.9 2.7 7.4 3.7L6.9 4.9Q6.5 5.8 5.7 6.1L4.4 6.6Q3.4 7 3.1 8.1z"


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

    def write(self, *a, **k):
        self.labels.append(self.text(*a, **k))

    def card(self, x, y, w, h, name, sub, colour="line", dashed=False, size=16, top=None):
        fill = "none" if dashed else self.c["box"]
        dash = ' stroke-dasharray="6 6"' if dashed else ""
        self.boxes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{self.c[colour]}" stroke-width="{1.3 if colour == "line" else 2}"{dash}/>')
        top = top or y + h / 2 - len(sub) * 9 + 5
        self.boxes.append(self.text(x + w / 2, top, name, size, "text", 600))
        for i, s in enumerate(sub):
            self.boxes.append(self.text(x + w / 2, top + 20 + 18 * i, s, 13.5))

    def sign(self, x, y, s=1.0):
        """Sietch's own sign, as in mentat's settings."""
        self.labels.append(f'<path transform="translate({x - 15 * s:g} {y - 15 * s:g}) scale({1.9 * s:g})" d="{SIGN}" fill="none" '
                           f'stroke="{self.c["you"]}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>')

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
    p.box(746, 302, 184, 72, "tools already set up", ["SSH hosts,", "other AI agents"])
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
    p.label(944, 420, "no account  ·  no telemetry", anchor="end")
    return p


def architecture(theme: str) -> Picture:
    p = Picture(theme, 1000, 654, "How mentat is built",
                "The page in your browser talks to mentat's page server, which starts the agent, a second Python process. The "
                "agent holds the orchestrator, the worker, the approvals and the tools, and talks to a llama.cpp server on the same "
                "computer. Commands run in Sietch's sandbox, a plain git push or gh beside it, and approved ones outside it.")
    p.frame(12, 44, 976, 486, "your computer")
    p.frame(12, 546, 976, 94, "outside", dashed=True)
    p.box(26, 74, 176, 60, "chats and settings", ["~/.local/share/mentat,", "~/.config/mentat"])
    p.box(330, 74, 290, 60, "llama.cpp server", ["runs the model, only on 127.0.0.1"], "model")
    p.box(772, 74, 160, 60, "model files", ["on disk"])
    p.box(26, 180, 160, 60, "the page", ["in your browser"], "you")
    p.box(26, 300, 160, 76, "page server", ["lets in one tab,", "starts the agent"])
    p.box(26, 436, 160, 62, "terminal", ["chat, setup, update"], "you")
    p.frame(276, 172, 394, 326)
    p.labels.append(p.text(471, 193, "mentat agent", weight=600))
    p.box(290, 206, 128, 78, "orchestrator", ["answers, or", "hands work on"])
    p.box(520, 206, 136, 78, "worker", ["fresh context", "for each job"])
    p.box(290, 384, 128, 96, "approvals", ["modes, allowed", "commands, secrets"])
    p.box(520, 384, 136, 96, "tools", ["files, search,", "commands, SSH"])
    p.box(772, 180, 160, 60, "project files", ["your folder or", "a git worktree"])
    p.frame(758, 262, 188, 104, "Sietch's sandbox")
    p.box(772, 292, 160, 62, "commands", ["see the project,", "not your other projects"])
    p.box(772, 384, 160, 50, "git push, gh", ["beside the sandbox"])
    p.box(772, 450, 160, 54, "what you approved", ["runs with your rights"], "you")
    p.box(26, 572, 160, 56, "GitHub, Docker Hub", ["downloads, PR lists"])
    p.box(500, 572, 176, 56, "SSH hosts", ["from ~/.ssh/config"])
    p.box(772, 572, 160, 56, "the internet", ["whatever they reach"])
    p.arrow((106, 240), (106, 300), both=True)
    p.label(116, 274, "messages", anchor="start")
    p.arrow((186, 344), (276, 344), both=True)
    p.label(238, 335, "JSON lines")
    p.arrow((186, 467), (276, 467), both=True)
    p.label(231, 457, "chat")
    p.arrow((106, 498), (106, 572), dashed=True, colour="out")
    p.arrow((302, 172), (302, 104), (202, 104))
    p.label(252, 95, "saves")
    p.arrow((186, 312), (212, 312), (212, 152), (150, 152), (150, 134))
    p.label(222, 200, "settings", anchor="start")
    p.arrow((186, 366), (252, 366), (252, 508), (738, 508), (738, 228), (772, 228))
    p.label(471, 512, "your edits in the page's editor")
    p.arrow((26, 338), (20, 338), (20, 600), (26, 600), dashed=True, colour="out")
    p.arrow((354, 206), (354, 134), both=True)
    p.arrow((588, 206), (588, 134), both=True)
    p.label(471, 157, "requests, answers")
    p.arrow((620, 104), (772, 104))
    p.label(696, 95, "loads")
    p.arrow((418, 245), (520, 245), both=True)
    p.label(469, 235, "job, steer")
    p.label(469, 263, "report")
    p.arrow((588, 284), (588, 384), both=True)
    p.label(578, 338, "call, result", anchor="end")
    p.arrow((520, 432), (418, 432), both=True)
    p.label(469, 422, "may I?")
    p.label(469, 450, "yes, no")
    p.arrow((656, 400), (692, 400), (692, 210), (772, 210))
    p.label(724, 187, "reads,", "edits")
    p.arrow((656, 440), (712, 440), (712, 323), (758, 323))
    p.arrow((712, 440), (712, 409), (772, 409))
    p.arrow((656, 440), (712, 440), (712, 477), (772, 477))
    p.label(712, 496, "runs")
    p.arrow((588, 480), (588, 572), dashed=True, colour="out")
    p.arrow((946, 330), (968, 330), (968, 614), (932, 614), dashed=True, colour="out")
    p.arrow((932, 409), (956, 409), (956, 594), (932, 594), dashed=True, colour="out")
    p.arrow((852, 504), (852, 572), dashed=True, colour="out")
    return p


def command(theme: str) -> Picture:
    p = Picture(theme, 970, 440, "A command's way",
                "A command that the model wants to run is checked for secrets and private data. Then the approvals decide whether "
                "you are asked. Without a card it runs in Sietch's sandbox. A plain git push or gh command to a trusted "
                "repository runs beside it. A command that you approved runs outside it, with your rights.")
    p.box(24, 176, 136, 64, "the model", ["wants to run", "a command"], "model")
    p.box(222, 176, 160, 64, "secrets", ["a key, or private", "data, going out?"])
    p.box(466, 176, 160, 64, "approvals", ["mode, allowed", "commands, rules"])
    p.box(466, 326, 160, 64, "card", ["you say yes or no"], "you")
    p.box(222, 326, 160, 64, "doesn't run", ["the model is told why"], "bad")
    p.box(724, 62, 226, 88, "in Sietch's sandbox", ["sees the project and tools,", "not your other projects,", "writes only where allowed"])
    p.box(724, 176, 226, 64, "beside it", ["plain git push or gh, to", "repositories you trust"])
    p.box(724, 326, 226, 64, "outside it", ["with your rights"], "you")
    p.arrow((160, 208), (222, 208))
    p.arrow((382, 208), (466, 208))
    p.label(424, 199, "no")
    p.arrow((302, 240), (302, 326))
    p.label(312, 288, "yes", anchor="start")
    p.arrow((546, 176), (546, 106), (724, 106))
    p.label(635, 97, "no card needed")
    p.arrow((626, 196), (724, 196))
    p.label(675, 172, "the push or", "gh call itself")
    p.arrow((626, 224), (674, 224), (674, 344), (724, 344))
    p.label(684, 280, "once you allowed them: docker,", "kubectl, ssh, AI agents", anchor="start")
    p.arrow((546, 240), (546, 326))
    p.label(536, 288, "asks", anchor="end")
    p.arrow((626, 370), (724, 370))
    p.label(675, 388, "yes")
    p.arrow((466, 358), (382, 358))
    p.label(424, 349, "no")
    p.label(24, 422, "The sandbox doesn't limit the network yet: a command in any of the three places on the right can reach the internet.", anchor="start")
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


def safer(theme: str) -> Picture:
    p = Picture(theme, 1080, 590, "Safer AI on your company's own data",
          "The AI model, mentat and the data are on the employee's computer. Sietch, the protection layer, runs unapproved commands in a closed box, "
          "waits for a person's yes before risky steps, stops likely keys and passwords, and in Hands-off keeps exact private values out of searches. "
          "A network limit is built but off, so commands can still use the network.")
    p.frame(16, 50, 812, 440)
    p.write(40, 78, "the employee's computer", 15, "text", 600, "start")
    p.card(40, 96, 200, 92, "your data", ["files, query results, code"])
    p.card(40, 226, 200, 92, "mentat", ["analyses and writes code"])
    p.card(40, 356, 200, 104, "AI model", ["its requests never", "leave this computer"], "model")
    p.arrow((140, 226), (140, 188), both=True)
    p.arrow((140, 318), (140, 356), both=True)
    p.arrow((240, 272), (304, 272))
    p.label(272, 260, "acts")
    p.frames.append(f'<rect x="304" y="76" width="500" height="394" rx="16" fill="{p.c["you"]}" fill-opacity=".10" stroke="{p.c["you"]}" stroke-width="3"/>')
    p.sign(334, 110, 1.15)
    p.write(358, 117, "Sietch, the protection layer", 20, "text", 700, "start")
    p.card(324, 146, 222, 146, "closed box", ["unapproved commands", "can't see other projects", "or saved sign-ins"], top=197)
    p.card(562, 146, 222, 146, "a person decides", ["risky steps wait", "for a yes"], top=197)
    p.card(324, 306, 222, 146, "keys and passwords", ["likely ones stopped", "at commit and push"], top=357)
    p.card(562, 306, 222, 146, "private values", ["exact figures, emails and", "cards kept out of web", "searches, in hands-off mode"], top=357)
    p.arrow((804, 272), (908, 272), dashed=True, colour="out")
    p.card(908, 206, 156, 132, "outside", ["web, GitHub,", "company servers"])
    p.card(842, 76, 222, 100, "network limit", ["built but off,", "yes or no by January 9"], "out", dashed=True)
    p.lines.append(f'<path d="M856 176V262" stroke="{p.c["out"]}" stroke-width="2" stroke-dasharray="6 6" fill="none"/>')
    p.arrow((40, 522), (74, 522), dashed=True, colour="out")
    p.write(84, 527, "Commands can still use the network. An approved command runs outside the closed box.", 13.5, anchor="start")
    p.write(40, 557, "Needs Linux, or Windows with WSL. A safety net, not a guarantee.", 13.5, anchor="start")
    return p


def goal(theme: str) -> Picture:
    p = Picture(theme, 1080, 420, "Sietch: where we are, and the goal",
          "On today: AI model on the computer, closed box, a person's yes, keys stopped. Deciding in January: network limit, no network after outside text. "
          "Next: private values by column, own word list, commits, a log without values. Then a public test against Bedrock.")
    cols = [("On today", ["AI on the computer", "closed box", "a person's yes", "likely keys stopped", "private values, hands-off"], "model", 2),
            ("Deciding now", ["network limit,", "by January 9", "network off after reading", "outside text, by January 10"], "out", 1),
            ("Next", ["private values by column", "your own word list", "private values in commits", "log of what was stopped"], "line", 0),
            ("Then", ["a public test", "against Bedrock"], "line", 0)]
    for i, (name, items, colour, m) in enumerate(cols):
        x = 24 + 264 * i
        if i < 3:
            p.arrow((x + 240, 166), (x + 264, 166))
        dash = ' stroke-dasharray="6 6"' if m == 1 else ""
        p.boxes.append(f'<rect x="{x}" y="60" width="240" height="212" rx="12" fill="{p.c["box"]}" stroke="{p.c[colour]}" stroke-width="2"{dash}/>')
        p.boxes.append(p.text(x + 20, 96, name, 18, "text", 700, "start"))
        for j, s in enumerate(items):
            p.boxes.append(p.text(x + 20, 132 + 29 * j if m != 1 else 134 + 22 * j + 20 * (j // 2), s, 15, "text", anchor="start"))
    p.frames.append(f'<rect x="24" y="296" width="1032" height="76" rx="14" fill="{p.c["you"]}" fill-opacity=".10" stroke="{p.c["you"]}" stroke-width="3"/>')
    p.sign(60, 333, 1.3)
    p.write(90, 328, "The goal: protect company data better than Bedrock, and prove it", 19, "text", 700, "start")
    p.write(90, 352, "A test that anyone can run again. Until it is won, this is a goal and not a claim.", 14, anchor="start")
    p.write(24, 400, "Company-wide rules come when a company asks for them.", 13, anchor="start")
    return p


def main() -> int:
    stale = []
    for draw in (privacy, architecture, command, states, safer, goal):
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
