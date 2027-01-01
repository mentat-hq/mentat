#!/bin/sh
# mentat installer for Linux (and inside WSL). Run in a terminal:
#   curl -fsSL https://github.com/mentat-hq/mentat/releases/latest/download/install.sh | sh
# Options for `mentat setup` go after `sh -s --`, for example: ... | sh -s -- --yes
# Running it again repairs a setup (it only fills in what is missing).
# The copy attached to a release installs exactly that release (scripts/build_offline_bundle.py fills in the two
# values below) and stops if the wheel's SHA256 is not the published one. This copy, without them, installs nothing.

# Everything is in one function, called on the last line: a download that was cut off runs nothing.
install_mentat() {
    set -eu
    wheel=""
    sha256=""

    stop() { echo "$*" >&2; exit 1; }
    [ "$(uname -s)" = Linux ] || stop "This installer is for Linux. For Windows see https://github.com/mentat-hq/mentat#try-it"
    [ -n "$wheel" ] || stop "This copy belongs to no release. Use https://github.com/mentat-hq/mentat/releases/latest/download/install.sh"

    bin="$HOME/.local/bin"
    case ":$PATH:" in *":$bin:"*) on_path=1 ;; *) on_path= ;; esac
    PATH="$bin:$PATH"; export PATH
    if ! command -v uv >/dev/null; then
        echo "Installing uv..."
        said=$({ curl -LsSf https://astral.sh/uv/install.sh | sh; } 2>&1) || :
        command -v uv >/dev/null || stop "$said
mentat installs with uv, and uv can't be found. The lines above are from its installer.
If they say that uv was installed, open a new terminal and run this again.
If they show an error, fix that first. For a failed download, check your internet connection, and HTTPS_PROXY if you need a proxy."
    fi

    # A mentat installed from main can be newer than the release: that one is kept and runs setup.
    file=${wheel##*/}
    new=${file#mentat-}; new=${new%%-*}
    have=$("$bin/mentat" --version 2>/dev/null) || have=
    newer=
    if [ -n "$have" ] && [ "$have" != "$new" ] &&
        [ "$(printf '%s\n' "$new" "$have" | sort -V | tail -n 1)" = "$have" ]; then
        # PyPI has another program named mentat, at 1.x: only ours has this option
        case "$("$bin/mentat" setup --help </dev/null 2>/dev/null || :)" in
            *--skip-vscode*) newer=1 ;;
            *) echo "Replacing $bin/mentat ($have): it is a different program with the same name." ;;
        esac
    fi
    if [ -n "$newer" ]; then
        echo "Keeping mentat $have: it is newer than the release ($new)."
        set -- "$bin/mentat" setup "$@"
    else
        # uv does not check a hash given with a URL, so download the wheel here, check it, and give uv that file.
        echo "Installing mentat from $wheel"
        dir=$(mktemp -d)
        trap 'rm -rf "$dir" || :' EXIT
        trap 'exit 130' HUP INT TERM
        curl -fsSL -o "$dir/$file" "$wheel" || stop "Could not download mentat from $wheel. Nothing was installed.
The line above says why. Check your internet connection, and HTTPS_PROXY if you need a proxy, then run this again."
        got=$(sha256sum "$dir/$file"); got=${got%% *}
        [ "$got" = "$sha256" ] || stop "Stopped: the downloaded mentat is not the published one, so it was not installed.
  published SHA256: $sha256
  downloaded:       $got
Run this again. If it stops again, report it: https://github.com/mentat-hq/mentat/issues"
        echo "The download matches the published SHA256."
        # mentat's own Python, as release.PYTHON says: the version that it is tested on, whatever this computer has
        want=">=3.14.5,<3.15"
        own="$HOME/.local/share/mentat/python"
        find_python() { UV_PYTHON_INSTALL_DIR="$own" UV_PYTHON_PREFERENCE=only-managed uv python find --system "$want" 2>/dev/null; }  # not a venv's
        python=$(find_python) || {
            echo "Downloading Python 3.14 for mentat (33 MB, once)..."
            # From /: a project's uv.toml could name another source
            said=$(cd / && UV_PYTHON_INSTALL_DIR="$own" UV_PYTHON_PREFERENCE=only-managed uv python install --no-bin "$want" 2>&1) &&
                python=$(find_python) || stop "$said
mentat runs on a Python 3.14 that uv downloads, and that failed. Nothing was installed. The lines above say why.
Check your internet connection, and HTTPS_PROXY if you need a proxy. An old uv doesn't know this Python: run \`uv self update\`, then this again.
If this computer can't download it, copy the folder $own from a computer that has it and the same kind of processor."
        }
        # --source: the lasting `mentat` command is installed from the release's URL (over HTTPS, without this check),
        # because mentat recognises a release build by that URL
        set -- uv tool run --no-cache --python "$python" --from "$dir/$file" mentat setup --source "$wheel" "$@"
    fi

    # Under `curl | sh` stdin is this script, so setup's questions read from the terminal itself.
    rc=0
    if [ ! -t 0 ] && (: </dev/tty) 2>/dev/null; then "$@" </dev/tty || rc=$?; else "$@" || rc=$?; fi
    if [ "$rc" = 0 ] && [ -z "$on_path" ]; then
        echo "To use mentat in this terminal too, run:  export PATH=\"\$HOME/.local/bin:\$PATH\""
    fi
    exit "$rc"
}
{ install_mentat "$@"; }
