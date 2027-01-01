"""The four mode accents must look clearly different from each other and readable on the chat background, in dark
and light, and Auto must not look like the spice of "your move" (CIE76 ΔE)."""
import re
from itertools import combinations
from pathlib import Path

MEDIA = Path(__file__).resolve().parents[1] / "src/mentat/page/media"
CSS = (MEDIA / "panel.css").read_text()
PALETTE = (MEDIA / "palette.css").read_text()  # the --m-* tokens
MIN_DELTA_E = 35  # CIE76 between any two mode accents
MIN_CONTRAST = 4.5  # against the chat background
BACKGROUNDS = {"dark": ["#181818", "#191a1b", "#1e1e1e"], "light": ["#ebe5da", "#e2dcd0", "#f2ede3", "#ece9df", "#dfd7c8"]}  # Dark Modern, Dark 2026, classic; pearl: chat, left side, card, input box, well


def tokens(selector: str) -> dict:
    block = re.search(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}", PALETTE).group(1)
    return dict(re.findall(r"(--m-[a-z]+):\s*(#[0-9a-fA-F]{6})", block))


def accents(theme: str) -> dict:
    t = tokens("body")
    if theme == "light":
        t.update(tokens("body.vscode-light"))
    modes = dict(re.findall(r"body\.m-([\w-]+) :is\([^)]*\)\s*\{\s*--mode-accent:\s*var\((--m-[a-z]+)\)", PALETTE))
    assert set(modes) == {"ask", "edit", "auto", "hands-off"}
    return {m: t[v] for m, v in modes.items()}


def lab(h: str):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    x, y, z = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = lambda v: v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116  # noqa: E731
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def contrast(a: str, b: str) -> float:
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, bl = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_mode_accents_are_distinct_and_readable():
    for theme in ("dark", "light"):
        acc = accents(theme)
        for (m1, c1), (m2, c2) in combinations(acc.items(), 2):
            d = sum((p - q) ** 2 for p, q in zip(lab(c1), lab(c2))) ** 0.5
            assert d >= MIN_DELTA_E, f"{theme}: {m1} {c1} and {m2} {c2} look alike (ΔE {d:.0f} < {MIN_DELTA_E})"
        for m, c in acc.items():
            for bg in BACKGROUNDS[theme]:
                assert contrast(c, bg) >= MIN_CONTRAST, f"{theme}: {m} {c} on {bg} is {contrast(c, bg):.1f}:1"


def test_auto_is_not_the_colour_of_your_move():
    """What waits on the person is spice in every mode, so Auto's input box may not be near that orange.
    Sand #d9b36c beside spice (ΔE 28-30) looked the same in the person's VS Code."""
    for theme, light in (("dark", {}), ("light", tokens("body.vscode-light"))):
        t = {**tokens("body"), **light}
        d = sum((p - q) ** 2 for p, q in zip(lab(accents(theme)["auto"]), lab(t["--m-spice"]))) ** 0.5
        assert d >= MIN_DELTA_E, f"{theme}: Auto and spice look alike (ΔE {d:.0f})"


def test_mode_colour_stays_on_the_switch_and_the_input():
    """The person's choice, Dec 24 and 25 2026: nothing else has a mode's colour, the mode popovers and notices neither.
    The box under a chart in the Chart Builder is mentat's input too: it has the colour in the sample they approved on Dec 31."""
    where = set(re.findall(r"body\.m-[\w-]+(?::not\([^)]*\))? ?([^{]*)\{\s*--mode-", PALETTE))
    assert {w.strip() for w in where} == {":is(.mode-seg, .composer-card, .cb-ask)"}
    for rule in re.findall(r"(?m)^ *([^{}\n]*)\{[^{}]*var\(--m-(?:ibad|oasis|bene|sand)\)", CSS):
        assert ".mode-seg" in rule or ".composer-card" in rule, f"a mode's colour outside the switch and the input: {rule}"
