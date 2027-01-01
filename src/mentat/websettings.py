"""Settings, the allowed commands and the starters in mentat's page (ui/src/settings draws the rows that `state` sends).

The values are settings.py's: your own file, for the terminal and the page. Nothing here reads a project's settings, so a
cloned project can't loosen what runs without asking. A project can only bring starters, which are text for the message box.
"""

from __future__ import annotations

import re
import shutil
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from . import __version__, access, devchannel, engine, other_agents, release, settings, webengine
from .settings import ALLOW, TABLE
from .webtry import Tries

if TYPE_CHECKING:
    from .webhost import Host

AGENT = "otherAgents."  # and the program: one row for each AI agent in that setting

# Each section is a tab and each row names its card. A row with a `part` shows when the switch on top of the section is on
# it. `key`: a setting. `action`: a button. `info`: what the agent or mentat says about itself.
SECTIONS = (
    ("agent", "Agent", (
        {"card": "Who works", "key": "model", "label": "Model", "control": "text", "placeholder": "mentat's default", "suggest": "models", "fixed": [""],
         "description": "Blank picks for your graphics card"},
        {"card": "Who works", "key": "orchestrator", "label": "Orchestrator", "control": "toggle", "description": "A conductor plans, workers do steps"},
        {"card": "Who works", "key": "workerWorktrees", "label": "Worker worktrees", "control": "toggle", "description": "Each worker on its own branch"},
        {"card": "How it edits", "key": "autoEdit", "label": "Apply edits without asking", "control": "toggle", "description": "Skip the diff card"},
        {"card": "How it edits", "key": "autoChecks", "label": "Check after edits", "control": "toggle", "description": "Run tests after edits, fix failures"},
        {"card": "How it edits", "key": "attribution", "label": "Sign commits", "control": "toggle", "description": "Add mentat as co-author"},
        {"card": "When you're away", "key": "notify", "label": "Desktop notification", "control": "toggle", "description": "When mentat needs you or finishes"},
    )),
    ("security", "Security", (
        {"card": "Commands", "key": ALLOW, "label": "Allowed commands", "control": "chips", "placeholder": "e.g. docker compose ps", "description": "Run without asking"},
        {"card": "Commands", "action": "rules", "label": "Approved commands", "description": "What you allowed from a card", "button": "Manage", "icon": "list"},
        {"card": "Reach", "action": "add_folder", "label": "Readable folders", "description": "Folders outside the project to read", "button": "Add", "icon": "folder"},
        {"card": "Reach", "action": "trust_env", "label": ".env values", "description": "Values mentat may see unmasked", "button": "Choose", "icon": "key"},
        {"card": "Reach", "action": "auto_presets", "label": "Auto presets", "description": "Your own Auto modes", "button": "Edit", "icon": "edit"},
        *({"part": "AI agents", "card": "Hands-off", "key": AGENT + name, "label": label, "control": "slide", "description": f"Hands-off may start {name}"}
          for name, label in other_agents.AGENTS.items()),
        {"part": "Sietch", "card": "Sietch", "info": "sandbox", "label": "Sandbox", "control": "state", "description": "The closed box commands run in"},
        {"part": "Sietch", "card": "Sietch", "info": "trust", "label": "Allow trusting new sites", "control": "trust", "description": "Turns itself off after 10 minutes"},
        {"part": "Sietch", "card": "Sietch", "info": "sites", "label": "Trusted sites", "control": "sites", "placeholder": "e.g. harbor.corp:8443",
         "description": "Hands-off may send there unasked"},
    )),
    ("project", "Project", (
        {"card": "Rules", "action": "profile", "label": "Profile", "description": "A specialist role for this project", "button": "Choose", "icon": "person"},
        {"card": "Rules", "action": "agent_rules", "label": "Agent rules", "description": "Rules mentat always follows", "button": "Edit", "icon": "edit"},
        {"card": "Rules", "action": "init", "label": "Project rules", "description": "Write .mentat/rules.md from the code", "button": "Generate", "icon": "bolt"},
        {"card": "Chat", "action": "starters", "label": "Starters", "description": "Quick prompts in the + menu", "button": "Edit", "icon": "edit"},
        {"card": "Chat", "key": "historyKeep", "label": "Keep chats", "control": "segmented", "description": ""},
        {"card": "Look", "key": "railStyle", "label": "Turn rail", "control": "segmented", "preview": "rail", "description": ""},
    )),
    ("models", "Models", (
        {"card": "llama.cpp", "action": "start", "label": "llama.cpp", "control": "service", "description": ""},
        {"card": "llama.cpp", "action": "unload", "label": "Free the GPU", "control": "unload", "description": "Reloads with your next message", "button": "Free", "icon": "eject"},
        {"card": "llama.cpp", "action": "remove_model", "label": "Remove model", "description": "Delete a model to free disk", "button": "Remove", "icon": "trash", "danger": True},
    )),
    ("build", "App", (
        {"card": "mentat", "key": "theme", "label": "Theme", "control": "slide", "description": ""},
        {"card": "mentat", "key": "editor", "label": "My editor", "control": "segmented", "description": "Opens your files"},
        {"card": "mentat", "key": "boot", "label": "Start with the computer", "control": "toggle", "description": "Loads no model until you write"},
        {"card": "mentat", "key": "suggest", "label": "Terminal suggestions", "control": "toggle", "description": "What comes next while you type a command"},
        {"card": "mentat", "key": "chartBuilder", "label": "Chart Builder", "control": "toggle", "description": "Change a chart yourself, still being built"},
        {"card": "mentat", "key": "webPort", "label": "Port", "control": "text", "placeholder": "6767", "description": "From the next start"},
        {"card": "mentat", "key": "updateCheck", "label": "Check for updates", "control": "toggle", "description": "Asks GitHub every 6 hours"},
        {"card": "mentat", "info": "version", "label": "Version"},
        {"part": "Try a PR", "card": "Try a PR", "action": "try_pr", "label": "Try a PR", "control": "prs", "description": "Own window, uses GitHub"},
    )),
)
LABELS = {r["key"]: r["label"] for _, _, rows in SECTIONS for r in rows if "key" in r}
ABOUT = {  # what each choice means
    "historyKeep": {"forever": "Never delete", "90 days": "Older deleted", "30 days": "Older deleted", "7 days": "Older deleted"},
    "theme": {"dark": "Dark", "light": "Light", "computer": "Same as the computer"},
    "railStyle": {"line": "Thin line, older parts fade", "dots": "Dots, older ones stretch tall", "stars": "Threaded stars that grow toward now",
                  "resonance": "Echoing bars, older ones fade", "stitch": "Slanted stitches, older ones fade"},
}
MAY_START = {"reject": "Reject, list it at the end", "ask": "Ask, wait 15 seconds", "allow": "Allow without asking"}
ITS_OWN = "Still asks: it acts by itself"  # other_agents.choice
ANY_EDITOR = "auto"  # how the page names an empty `editor`
AT_START = {"model", "autoEdit", "autoChecks", "orchestrator", "workerWorktrees", "attribution", "otherAgents"}  # the agent reads them when it starts
STARTER = "---\nlabel: {label}\nicon: spark\nhint: \npin: false\n---\nWrite the prompt mentat should run here.\n"
MOST = 100_000  # bytes of a starter that are read


class Settings:
    KINDS = frozenset({"settings", "get_allow", "set_allow", "get_starters", "hide_starter", "starter_set", "starter_add"})

    def __init__(self, host: Host):
        self.host, self.tries = host, Tries(host, self.tell)
        self.asked = False  # the page has asked for its values
        self.agent = ""  # the version of the running one
        self.sites: dict | None = None  # the agent's answer: the lists of trusted sites, and why there is no sandbox
        self.until = 0.0  # and until when sites can be added
        self.engine: dict = {"known": False, "running": False, "loaded": []}
        self.models: list[str] = []
        self.editors: list[tuple[str, str]] = []  # looked for after the first drawing: in WSL that goes through Windows' folders
        self.saving = threading.Lock()
        self.telling = threading.Lock()  # read and told in one go: what was read before a save must not arrive after it

    def hear(self, event: dict) -> bool:
        kind = event.get("type")
        if kind == "sites":
            self.sites, self.until = event, time.monotonic() + _number(event.get("open"))
        elif kind == "ready":
            self.agent = str(event.get("version") or "")
        else:
            return False
        self.host._jobs.submit(self.state)
        return kind == "sites"

    @staticmethod
    def saves(m: dict) -> bool:
        """These go one after the other: the last one counts."""
        return m["type"] == "set_allow" or isinstance(m.get("msg"), dict) and m["msg"].get("type") in ("set", "reset")

    def handle(self, m: dict) -> None:
        kind = m["type"]
        if kind == "settings":
            if isinstance(m.get("msg"), dict):
                self.page(m["msg"])
        elif kind == "get_allow":
            self.allowed()
        elif kind == "set_allow":
            if isinstance(m.get("items"), list):  # nothing would mean: back to none
                self.save(ALLOW, m["items"])
            else:
                self.allowed()
        elif kind == "starter_add":
            self.add_starter(m)
        else:
            changes = {"hidden": True} if kind == "hide_starter" else {k: m[k] for k in ("pinned", "hidden") if isinstance(m.get(k), bool)}
            name = m.get("id" if kind == "hide_starter" else "starter")
            if isinstance(name, str) and re.fullmatch(r"[a-z0-9-]{1,255}", name):
                for what, on in changes.items():
                    self.host.state.mark(f"{what}Starters", name, on)
                if kind == "hide_starter":
                    self.host.notice("starters", "info", "Starter hidden. Starters in mentat's menu shows it again.")
            self.starters()

    # ---------- the page of Settings ----------

    def page(self, m: dict) -> None:
        kind, key, act = m.get("type"), m.get("key"), m.get("act")
        if kind == "ready":
            self.asked = True
            self.state()
            self.host.send({"type": "sites"})
            self.editors = _editors()
            self.state()
            self.look()
        elif kind == "sites" and act in ("add", "remove"):
            names = m.get("names") if isinstance(m.get("names"), list) else []
            self.host.send({"type": "sites", "act": act, "names": [str(n) for n in names[:200]], "every": m.get("every") is True, "id": str(m.get("id"))})
        elif kind == "sites" and act == "allow":
            self.host.send({"type": "sites", "act": "allow", "on": m.get("on") is True, "id": str(m.get("id"))})
        elif kind in ("set", "reset") and isinstance(key, str) and key in LABELS and (kind == "reset" or m.get("value") is not None):
            saved = self.save(key, m.get("value") if kind == "set" else None)
            self.state()  # also after a no: the page then shows the old value again
            if saved:
                self.tell({"type": "saved", "key": key})
        elif kind == "action":
            self.act(m.get("action"))
        elif kind in ("pr_list", "pr_try", "pr_stop") and not devchannel.is_me():
            self.tries.handle(m)

    def act(self, action) -> None:
        """What the page's own menus don't do."""
        if action in ("start", "stop", "unload"):
            webengine.power(self.host, action)
            self.look()
        elif action == "auto_presets":
            self.host.send({"type": "edit_presets"})
        elif action == "init":
            self.host.publish({"type": "run_init"})
        elif action == "starters":
            self.host.publish({"type": "starters_menu_request"})  # the panel answers with its whole list, for the page's menu

    def tell(self, message: dict) -> None:
        self.host.publish({"type": "settings", "msg": message})

    def look(self) -> None:
        """Is the engine up, and which models are there and in memory?"""
        have = engine.models()
        self.models = [m["name"] for m in have]
        self.engine = {"known": True, "running": engine.up(), "loaded": [m["name"] for m in have if m["loaded"]]}
        self.state()

    def state(self) -> None:
        if not self.asked:
            return
        with self.telling:
            now = settings.load()
            sections = [{"id": i, "title": title, "rows": [row for spec in rows if (row := self.row(spec, now))]} for i, title, rows in SECTIONS]
            self.tell({"type": "state", "sections": sections, "models": self.models})

    def row(self, spec: dict, now: dict) -> dict | None:
        if spec.get("action") == "try_pr" and devchannel.is_me():  # a tried one tries no other
            return None
        if "action" in spec:
            return {"control": "action", **spec, "key": f"action:{spec['action']}", "ollama": self.engine, "model": now["model"]}
        if spec.get("info") == "version":
            return {**spec, "control": "version", "key": "info:version", "value": __version__, "agentVersion": self.agent, "back": (release.before(__version__) or ("",))[0],
                    "description": "Agent differs" if self.agent and self.agent != __version__ else "Agent and page"}
        if "info" in spec:
            left = {**self.sites, "open": max(0.0, self.until - time.monotonic())} if self.sites else None
            return {**spec, "key": f"info:{spec['info']}", "value": left}
        key, more = spec["key"], {}
        if key.startswith(AGENT):  # one that isn't on this computer shows only if it was chosen before
            name, default = key.removeprefix(AGENT), other_agents.CHOICES[0]
            value = now["otherAgents"].get(name, default)
            if not _shown(name, value):
                return None
            return {**spec, "options": [{"value": v, "about": ITS_OWN if v == "allow" and other_agents.asks_first(name) else MAY_START[v]} for v in other_agents.CHOICES], "value": value, "defaultValue": default,
                    "userSet": value != default, "workspaceSet": False}
        if key == "boot":
            if (value := _boot()) is None:
                return None
            default = value  # so there is nothing to reset
        else:
            value, default = now[key], TABLE[key].default
        if key == "webPort":
            value, default = str(value or ""), ""
        elif key == "editor":
            value, default = value or ANY_EDITOR, ANY_EDITOR
            more["options"] = [{"value": ANY_EDITOR, "about": "Picks one for you"}, *({"value": i, "about": label} for i, label in self.editors or [(value, "")] if i != ANY_EDITOR)]
        elif key in ABOUT:
            more["options"] = [{"value": v, "about": ABOUT[key][v]} for v in TABLE[key].choices]
        return {**spec, **more, "value": value, "defaultValue": default, "userSet": value != default, "workspaceSet": False}

    # ---------- saving ----------

    def save(self, key: str, value) -> bool:
        """Save what the page sent, None: back to the default. Says why when it can't."""
        with self.saving:
            try:
                if key == "boot":
                    from . import starter
                    settings.may_change()
                    starter.boot(value is True)
                    return True
                name = key.partition(".")[0]
                was = settings.load()[name]
                if name != key:  # one AI agent: the others stay
                    value = {k: v for k, v in was.items() if AGENT + k != key} | ({key.removeprefix(AGENT): value} if value not in (None, other_agents.CHOICES[0]) else {})
                settings.save({name: _checked(name, value)})
                now = settings.load()[name]
            except (OSError, ValueError) as e:
                self.host.notice("settings", "error", f"{LABELS[key]}: not saved. {e}")
                now = was = None
        if now != was:
            self.counts(name, now)
        if key == ALLOW:
            self.allowed()
        return now is not None

    def counts(self, key: str, now) -> None:
        if key in AT_START:
            self.host.settings_changed()
        elif key == "historyKeep":
            days = re.match(r"\d+", now)
            self.host.send({"type": "set_history_days", "days": int(days[0]) if days else 0})
        elif key == "railStyle":
            self.host.publish({"type": "rail_style", "value": now})
        elif key == "updateCheck":
            self.host._jobs.submit(self.host.engine.look)
        elif key == "theme":
            self.host.publish({"type": "theme", "value": now})

    def allowed(self) -> None:
        with self.telling:
            self.host.publish({"type": "allow_list", "items": settings.load()[ALLOW], "pending": self.host.stale})

    # ---------- starters: prompts of your own, a markdown file each ----------

    def starters(self) -> None:
        found: dict[str, dict] = {}
        for root in self.host.folders:
            for name in (".mentat/starters", ".claude/commands", ".github/prompts"):
                for it in _starters(root / name, "repo", root):
                    found.setdefault(it["id"], it)
        for it in _starters(Path.home() / ".mentat" / "starters", "user"):
            found.setdefault(it["id"], it)
        names = self.host.state.names
        self.host.publish({"type": "starters", "items": list(found.values()), "hidden": names("hiddenStarters"), "pinned": names("pinnedStarters")})

    def add_starter(self, m: dict) -> None:
        words, everywhere = str(m.get("name") or "").split(), m.get("where") == "all"
        root = Path.home() if everywhere else self.host.folders[0]
        folder = root / ".mentat" / "starters"
        why = ""
        if not 1 <= len(words) <= 2 or len(label := " ".join(words)) > 60:
            why = "Give the starter a name of one or two words."
        elif not everywhere and self.host.empty:
            why = "Open a project first."
        elif not everywhere and not folder.resolve().is_relative_to(root.resolve()):
            why = "This project's .mentat folder is a link to another place, so nothing was written there."
        if why:
            self.host.notice("starters", "error", why)
            return
        file = folder / ((re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "starter") + ".md")
        folder.mkdir(parents=True, exist_ok=True)
        try:
            with open(file, "x", encoding="utf-8") as f:  # x: never over a file, nor through a link
                f.write(STARTER.format(label=label))
        except FileExistsError:
            pass  # it opens as it is
        self.starters()
        self.host.publish({"type": "open_path", "path": str(file)})


def _number(value) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _checked(key: str, value):
    """The value to save. None: the default, which isn't written down. ValueError says what is wrong with it."""
    s = TABLE[key]
    if value is None:
        return None
    if key == ALLOW:
        if not settings._valid(s, value) or len(value) > 1000 or any(len(c) > 1000 for c in value):
            raise ValueError("That isn't a list of commands")
        value = list(dict.fromkeys(c for x in value if (c := " ".join(x.split()))))
    elif key == "webPort":
        value = settings._parse(s, str(value).strip() or "0")
    elif key == "editor":
        value = "" if value == ANY_EDITOR else value
        if value and value not in [i for i, _ in _editors()]:  # it names a program to run: only one that was offered
            raise ValueError("That editor isn't on this computer")
    if not settings._valid(s, value) or isinstance(value, str) and (len(value) > 200 or not value.isprintable()):
        raise ValueError("mentat doesn't know that value")
    return None if value == s.default else value


def _shown(name: str, value: str) -> bool:
    return value != other_agents.CHOICES[0] or other_agents.installed(name)


def has_agents() -> bool:
    """Whether Settings has a row for any AI agent (Settings.row)."""
    chosen = settings.load()["otherAgents"]
    return any(_shown(name, chosen.get(name, other_agents.CHOICES[0])) for name in other_agents.AGENTS)


def _editors() -> list[tuple[str, str]]:
    from . import webfiles
    return webfiles.editors()


def _boot() -> bool | None:
    """Whether the page starts with the computer. None where it can't."""
    from . import starter
    from .system import detect_os
    can = detect_os() == "linux" and starter.BOOTED.is_dir() and shutil.which("systemctl") and starter.program()
    return starter.boot() if can else None


def _starters(folder: Path, source: str, root: Path | None = None) -> list[dict]:
    """The starters in a folder. `root`: a project's, which may not link to a file outside of it."""
    try:
        files = sorted(f for f in folder.iterdir() if f.name.lower().endswith(".md"))[:30]
    except OSError:
        return []
    found = []
    for file in files:
        name = re.sub(r"[^a-z0-9-]+", "-", re.sub(r"(\.prompt)?\.md$", "", file.name, flags=re.I).lower()).strip("-")
        try:
            real = file.resolve(strict=True)
            if not name or not real.is_file() or root and (not real.is_relative_to(root.resolve()) or access.is_env_file(real) or access.Access(root).is_secret(real)):
                continue
            with open(real, "rb") as f:
                body = f.read(MOST).decode("utf-8", "replace").removeprefix("\ufeff")
        except (OSError, RuntimeError):  # RuntimeError: links in a circle
            continue
        meta = {}
        if head := re.match(r"---\r?\n(.*?)\r?\n---\r?\n?", body, re.S):
            for line in head[1].splitlines():
                key, _, value = line.partition(":")
                meta[key.strip().lower()] = re.sub(r"^[\"']|[\"']$", "", value.strip())
            body = body[head.end():]
        if not (prompt := re.sub(r"\$ARGUMENTS|\$\{input:[^}]{0,200}\}", "", body).strip()):
            continue
        label = " ".join((meta.get("label") or name.replace("-", " ")).split()[:2])
        found.append({"id": name, "label": label[:1].upper() + label[1:], "hint": meta.get("hint") or meta.get("description") or "",
                      "icon": meta.get("icon") or "spark", "prompt": prompt, "pin": meta.get("pin", "").lower() in ("true", "yes", "1"),
                      "source": source, "file": str(file)})
    return found
