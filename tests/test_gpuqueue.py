from mentat import agent, gpuqueue


def test_labels_are_readable():
    assert gpuqueue._label("python3 bench/selfhost/run.py --only a,b,c --out x") == "bench a +2"
    assert gpuqueue._label("uv run python /tmp/s/react_trial.py gemma4:12b --repeat 2") == "react trial gemma4:12b"
    assert gpuqueue._label("/bin/bash ./run.sh i10 Please fix") == "run i10"
    assert gpuqueue._after_lock("cd x && gpu-wait.sh; flock ~/.cache/mentat/gpu.lock python3 a.py > log") == "python3 a.py"
    assert gpuqueue._where("/home/u/development/mentat/.worktrees/git-safety") == "git-safety"


def test_text_reports_empty_queue():
    snap = {"running": [], "waiting": [], "ollama": {"up": False, "models": []}, "gpu": None}
    out = gpuqueue.text(snap)
    assert "nothing holds the lock" in out and "queue  empty" in out and "ollama  down" in out


def _agent(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "local_identity", lambda refresh=False: agent.Identity("h", "me", set(), set()))
    return agent.Agent(tmp_path, "m", agent.TerminalUI(color=False), enable_mcp=False, incognito=True)


def test_gpu_status_tool_only_where_the_lock_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(gpuqueue, "available", lambda: False)
    a = _agent(tmp_path, monkeypatch)
    assert "gpu_status" not in {t["function"]["name"] for t in a.tools()}
    monkeypatch.setattr(gpuqueue, "available", lambda: True)
    monkeypatch.setattr(gpuqueue, "snapshot", lambda: {"running": [], "waiting": [],
                                                       "ollama": {"up": True, "models": []}, "gpu": None})
    assert "gpu_status" in {t["function"]["name"] for t in a.tools()}
    assert "nothing holds the lock" in a.call("gpu_status", {})
