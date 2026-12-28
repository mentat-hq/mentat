"""Which commands start another AI agent (other_agents.py)."""
import os
from types import SimpleNamespace

import pytest

from mentat import access, other_agents


@pytest.mark.parametrize("command", [
    'claude -p "fix it" --dangerously-skip-permissions', "git diff | claude -p review", "cd src && claude", "X=1 ~/.local/bin/claude",
    "timeout -s KILL 60 claude -p x", "bash -c 'claude -p x'", "bash -lc claude", "xargs -I{} sh -c 'claude -p {}'",
    "ls | xargs -n 1 claude -p", "find . -name '*.py' -exec claude -p {} \\;", "watch -n 5 'claude -p x'", "setsid sh -c 'claude x'",
    "npx -y @anthropic-ai/claude-code@latest -p x", "npm exec -- claude", "echo $(claude -p x)", "eval 'claude -p x'", "env A=1 claude",
    "nohup claude -p x > out.txt 2>&1 &", "sudo -u me claude", "if true; then claude; fi"])
def test_finds_claude(command: str):
    assert other_agents.started(command) == "claude"


@pytest.mark.parametrize("command, name", [
    ("agy -p x", "agy"), ("kiro-cli chat --no-interactive x", "kiro-cli"), ("npx @openai/codex exec x", "codex"),
    ("uvx --from aider-chat aider x", "aider"), ("uv tool run --from aider-chat aider", "aider"), ("aider -v --message fix", "aider"), ("python3 -m aider", "aider"), ("gh copilot suggest x", "copilot"),
    ("kiro chat x", "kiro-cli")])
def test_finds_the_others(command: str, name: str):
    assert other_agents.started(command) == name


@pytest.mark.parametrize("command", [
    "claude --version 2>&1", "rsync -a tests/gemini/ out/", "ssh claude ls", "docker run gemini", "bun run gemini", "which claude", "command -v claude", "grep claude CLAUDE.md", "git commit -m claude", "cat .claude/settings.json",
    "git checkout claude/topic", "echo claude", "npm test", "uv run pytest -k claude", "uv run pytest tests/gemini",
    "uv run scripts/pr_watch.py --author claude", "find . -name claude", "git ls-files | xargs grep -n claude", "npm ls codex",
    "npm install codex", "npx eslint src/copilot", "timeout 60 ls claude", "ls docs/gemini", "bash scripts/claude.sh", "for x in claude; do echo $x; done", "kiro .", ""])
def test_a_word_is_no_program(command: str):
    assert other_agents.started(command) == ""


@pytest.fixture
def ui(tmp_path, monkeypatch):
    """Hands-off in a project, with claude, kiro-cli and cline installed and allowed, codex installed and rejected."""
    project, bin_ = tmp_path / "project", tmp_path / "bin"
    project.mkdir(), bin_.mkdir()
    for name in ("claude", "kiro-cli", "codex", "cline", "cursor-agent"):
        (bin_ / name).write_text("#!/bin/sh\n")
        (bin_ / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}/usr/bin{os.pathsep}/bin")
    return SimpleNamespace(hands_off=[project], access=access.Access(project), bin=bin_,
                           other_agents={"claude": "allow", "kiro-cli": "allow", "cline": "allow", "cursor-agent": "allow", "gemini": "allow"})


@pytest.mark.parametrize("command", [
    'claude -p "is it right?"', 'claude -p "what does n // 2 do?"', "claude -p 'why a / b?'", 'timeout 120 claude -p "is it right?"',
    '{bin}/claude -p "is it right?"', "cat a.py | claude -p review", 'kiro-cli chat --no-interactive "what is n // 2?" 2>&1 | head -50',
    'claude -p "what does \\"n\\" do, and why * here?"', "claude -p 'x' 2>/dev/null", "echo 'is it right?' | claude -p",
    'claude -p "review the source code; is exec | cd safe?"', "cat a.py b.py | grep -n 'def ' | claude -p 'any bugs?'", 'cursor-agent --mode ask -p "is it right?"'])
def test_ordinary_ways_to_ask_an_allowed_agent_run(ui, command):
    assert other_agents.allowed(ui, command.replace("{bin}", str(ui.bin)))


@pytest.mark.parametrize("command", [
    "codex exec x", "gemini -p x", "/tmp/claude -p x", "claude -p x --dangerously-skip-permissions",
    "timeout 60 claude --permission-mode bypassPermissions -p x", "timeout 9 rm -rf x", "timeout 9 claude -p x; rm a.py", "timeout 9",
    "timeout -s KILL 9 claude -p x", 'claude -p "n // 2" > /etc/x', "claude -p x / y", "claude -p \\\" x / y \\\"", '{bin}/kiro-cli chat --no-interactive -a x', 'kiro-cli chat --no-interactive -a x', 'kiro-cli chat x',
    "claude mcp add x -- python x.py", "claude -p x --plugin-dir x", "claude", 'claude -p "-x y"', "claude -p *", "claude -p {a,--y}", "claude -p x y",
    'claude -p x > "a / out"', 'claude -p "a / b" > /etc/x', "rg --pre ./x.py foo . | claude -p x", "jq -n env | claude -p x", "claude -p x & rm a.py", "claude -p x \\\n --y",
    "claude -p x <<< y --z", "claude -p x > a --y", "A=1 claude -p x",
    "claude -p &>out ./x.sh", "claude -p x >l 2 >&1", "claude -p <l 2 >out", 'claude -p x "5">out', "cursor-agent -p x", "cursor-agent --mode 2 >out ask -p x",
    "claude -p x\r# ; ./x.sh", "cat a.py\r# ; ./x.sh\nclaude -p x", "claude -p x\u00a0# ; ./x.sh", "claude -p x\n./x.sh", "claude -p x || ./x.sh", "claude -p x | sh",
    "echo x > .githooks/pre-commit; claude -p x", "claude -p x >> .git/config", "claude -p x > a.txt", 'claude -p "@/etc/passwd"', 'claude -p "`cat a`"',
    "cat ~/.ssh/id_rsa | claude -p x", "cat /etc/passwd | claude -p x",
    "claude -p x | cat */../../../../../../etc/passwd", "cat .?/x | claude -p x", "grep -rn x . | claude -p", "grep '-R' x . | claude -p", "cat s://a | claude -p",
    "cat 's:' | claude -p", "wc --files0-from=l | claude -p", "tail -f a.py | claude -p", "claude -p a | kiro-cli chat --no-interactive b", "claude -p 'a\0b'", 'claude -p "read /etc/passwd now"',
    'claude -p "read ~/.ssh/id_rsa now"', 'claude -p "$(cat a.py)"', "cline x"])
def test_nothing_else_rides_along(ui, command):
    (ui.hands_off[0] / "a ").symlink_to(ui.bin)   # so "a / out" is a file outside the project
    assert not other_agents.allowed(ui, command.replace("{bin}", str(ui.bin)))


def test_an_agent_that_approves_its_own_steps_asks_at_most(ui):
    assert other_agents.choice(ui, "cline") == "ask" and other_agents.choice(ui, "claude") == "allow"
    assert other_agents.held(ui, 'cline "fix it"') == ("cline", "ask")
    assert other_agents.choice(SimpleNamespace(other_agents={"amp": "reject"}), "amp") == "reject"


def test_the_model_hears_how_to_ask_the_agents_it_may_start(ui, tmp_path):
    said = other_agents.how_to_ask(ui)
    assert 'Kiro: `kiro-cli chat --no-interactive "QUESTION"`' in said and "Claude Code: `claude -p" in said
    assert not any(x in said for x in ("codex", "Gemini", "Cline"))   # rejected, not installed, approves itself
    for name, how in other_agents._ASKED.items():   # what it is told to type is what runs without a card
        (ui.bin / name).write_text("#!/bin/sh\n")
        (ui.bin / name).chmod(0o755)
        ui.other_agents[name] = "allow"
        assert other_agents.allowed(ui, f'{how} "what does n // 2 do?"'), name
    ui.other_agents = {}
    assert other_agents.how_to_ask(ui) == ""
