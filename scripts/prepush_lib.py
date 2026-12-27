"""Pure helpers for scripts/prepush.sh (kept apart so tests can import them). Standard library only."""
import re
import sys

# What changes a screen. As in the `changes` job of .github/workflows/ci.yml, but of src/mentat only the page: a push draws nothing for the rest.
UI_RE = re.compile(r"^(src/mentat/page/|ui/|scripts/uicheck/|scripts/mockups/)")
DOCS_RE = re.compile(r"(\.md$|^docs/|^LICENSE)")
WARN_PCT, FAIL_PCT, TIMEOUT_MARGIN_S = 20, 50, 120


def ui_changed(files: list[str]) -> bool:
    return any(UI_RE.match(f) for f in files)


def docs_only(files: list[str]) -> bool:
    return bool(files) and all(DOCS_RE.search(f) for f in files)


def verdict(secs: float, main_secs: float | None, timeout_s: float) -> tuple[str, str]:
    """('ok'|'warn', one line; advisory, never fails a push) for a suite that took `secs`, given main's last green time and CI's timeout."""
    if main_secs and main_secs > 0:
        pct = round((secs - main_secs) / main_secs * 100)
        line = f"tests {secs:.0f} s (base {main_secs:.0f} s, {pct:+d}%)"
    else:
        pct, line = 0, f"tests {secs:.0f} s (no baseline yet)"
    if secs >= timeout_s - TIMEOUT_MARGIN_S:
        return "warn", f"{line}: within 2 min of CI's {timeout_s / 60:.0f}-minute timeout"
    if main_secs and pct >= FAIL_PCT:
        return "warn", f"{line}: over +{FAIL_PCT}% slower than the baseline"
    if main_secs and pct >= WARN_PCT:
        return "warn", f"{line}: over +{WARN_PCT}% slower than the baseline"
    return "ok", line


if __name__ == "__main__":  # CLI helpers used by scripts/prepush.sh
    cmd = sys.argv[1]
    if cmd == "verdict":
        s, m, t = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
        st, line = verdict(s, m or None, t)
        print(f"{st} {line}")
