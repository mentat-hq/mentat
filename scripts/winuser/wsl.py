import statistics, subprocess, time
S = "/mnt/c/Windows/System32/"
for name, cmd in {
    "whoami": [S + "whoami.exe"], "whoami /upn": [S + "whoami.exe", "/upn"],
    "USERDNSDOMAIN": [S + "cmd.exe", "/c", "echo [%USERDOMAIN%] [%USERDNSDOMAIN%]"],
    "dsregcmd": [S + "dsregcmd.exe", "/status"],
    "powershell whoami /upn": [S + "WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-Command", "whoami /upn; exit $LASTEXITCODE"],
}.items():
    took = []
    for _ in range(5):
        t = time.time(); r = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, cwd="/mnt/c", timeout=60); took.append(time.time() - t)
    print(f"{name}: exit={r.returncode} median={statistics.median(took):.2f}s first={took[0]:.2f}s max={max(took):.2f}s out={r.stdout[:120]!r} err={r.stderr[:160]!r}", flush=True)
