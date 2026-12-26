#!/usr/bin/env bash
# Run by .github/workflows/sietch-setup.yml on a computer that is thrown away: it changes security settings with sudo.
set -euo pipefail
[ "${GITHUB_ACTIONS:-}" = true ] || { echo "only on GitHub's computers"; exit 1; }
cd "$(dirname "$0")/../.."
rule=/etc/apparmor.d/bwrap-userns-restrict
uv sync -q --group dev
sudo apt-get update -qq
sudo apt-get install -y -qq flatpak > /dev/null  # brings bubblewrap
sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
sudo flatpak install -y --noninteractive flathub org.freedesktop.Platform//24.08 > /dev/null
app() { flatpak run --command=sh org.freedesktop.Platform//24.08 -c "echo starts" || true; }  # a Flatpak program still starts
# As on a computer at home; GitHub may have turned the limit off or added a rule
[ ! -e "$rule" ] || { sudo apparmor_parser -R "$rule" || true; sudo rm "$rule"; }
sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=1

echo "== before"; before=$(app); echo "Flatpak: $before"
[ "$before" = starts ]
uv run mentat sietch | head -1 | tee /dev/stderr | grep -q "Ubuntu blocks"
echo "== nobody to answer"
if uv run mentat sietch on < /dev/null; then exit 1; fi
[ ! -e "$rule" ]
echo "== yes"
script -qec "uv run mentat sietch on" /dev/null <<< "" | tee /dev/stderr | grep -q "Sandbox on"
with=$(app); echo "Flatpak: $with"
uv run --group dev pytest -q tests/test_sietch.py tests/test_signin.py
echo "== undone"
sudo apparmor_parser -R "$rule" && sudo rm -f "$rule"
uv run mentat sietch | head -1 | tee /dev/stderr | grep -q "Ubuntu blocks"
[ "$before" = "$(app)" ]
[ "$before" = "$with" ] || { echo "Flatpak programs change with the rule"; exit 1; }
