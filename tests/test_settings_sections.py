"""Settings page copy (issues 321, 322): every mentat.* setting is laid out in SECTIONS with a plain label,
so the page never shows a raw camelCase key, an "Other" section or markdown asterisks."""
import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parents[1] / "vscode-extension"


def _sections() -> str:
    src = (EXT / "settings" / "panel.js").read_text()
    return src[src.index("const SECTIONS = ["):src.index("function schema()")]


def test_every_setting_is_laid_out():
    props = json.loads((EXT / "package.json").read_text())["contributes"]["configuration"]["properties"]
    keys = {k.split(".", 1)[1] for k in props if k.startswith("mentat.")}
    sec = _sections()
    listed = set(re.findall(r'\b(?:key|setting): "(\w+)"', sec))
    assert keys <= listed, f"add these to SECTIONS in settings/panel.js: {sorted(keys - listed)}"


def test_labels_and_descriptions_are_plain():
    sec = _sections()
    labels = re.findall(r'label: "([^"]+)"', sec)
    assert labels
    for label in labels:
        assert not re.search(r"[a-z][A-Z]", label), f"camelCase label: {label}"
        assert label[0].isupper() or label[0] == "." or label.startswith("mentat "), f"label case: {label}"
    for desc in re.findall(r'description: "([^"]*)"', sec):
        assert "**" not in desc and "`" not in desc, f"markdown in description: {desc}"
    rows = re.findall(r'label: "([^"]+)"[^}]*?description: "([^"]*)"', sec)
    for label, desc in rows:
        assert desc.rstrip(".").lower() != label.lower(), f"description repeats its label: {label}"
