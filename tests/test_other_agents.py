"""Which commands start another AI agent (other_agents.py)."""
import pytest

from mentat import other_agents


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
