"""Sietch: what a command in the sandbox can see. approvals.sandbox_argv decides what it may write.

A script, a test or an installed package gets the project, the system's programs, and the known tools and settings in
the home folder (_OPEN). It doesn't get the person's other folders, browsers, chats, other running programs, or Docker (the person, Dec 25
2026). A folder the person opened to mentat is there, and one that the command names in its own words, which are checked
before it runs. What git, gh and ssh sign in with is hidden too: a plain push or `gh` command runs beside the sandbox instead
(signin.py). So are the sign-ins of cloud tools, package registries and databases, and variables that hold a key. On WSL, Windows programs don't start in here (/run/WSL and
/mnt/c are hidden), so neither does a Windows credential manager.
"""
from __future__ import annotations

import atexit
import base64
import contextlib
import fnmatch
import functools
import glob
import hashlib
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from . import blocked as blocked_sites, links, scope, sites, switches
from .access import _SECRET_FILES, _SECRET_NAMES, is_env_file

# What a command gets of ~/.cache, each with the program that keeps its downloads there: folders of this project's own, which last
# (_box). The person's programs, and those of other projects, run files from theirs. The rest of ~/.cache is gone when this mentat ends.
_CACHES = {"pip": "python3", "uv": "uv", "huggingface": "python3", "torch": "python3", "matplotlib": "python3", "go-build": "go", "pre-commit": "pre-commit",
           **{x: x for x in ("pypoetry", "pdm", "pipenv", "hatch", "rattler", "conda", "virtualenv", "black", "pylint", "whisper", "kagglehub", "fontconfig", "mesa_shader_cache", "pooch", "yarn", "pnpm",
                             "deno", "node-gyp", "typescript", "turbo", "prisma", "gopls", "golangci-lint", "ccache", "sccache", "zig", "bazel", "bazelisk", "coursier", "composer", "helm", "R")}}
_CACHED_PROGRAMS = ("ms-playwright", "puppeteer", "Cypress", "selenium", "electron", "node")  # to read only
# Models, and Poetry's environments: a command reads those that the person has, and what it adds goes into the project's own folder.
_CACHED_DATA = ("huggingface/hub", "torch/hub/checkpoints", "whisper", "kagglehub/models", "kagglehub/datasets", "pooch", "pypoetry/virtualenvs")
_DATA_AT = "/run/mentat-cache"  # where it sees them. Links lead there (links_to_data)
_DATA_VARS = ("HF_HOME", "HF_HUB_CACHE", "TORCH_HOME")  # these name such a folder: to read only
_CACHE_VARS = ("UV_CACHE_DIR", "PIP_CACHE_DIR", "GOCACHE", "DENO_DIR", "CCACHE_DIR", "SCCACHE_DIR", "npm_config_cache", "NPM_CONFIG_CACHE", "YARN_CACHE_FOLDER")  # not there for a command

# What a command sees of the hidden files and folders in the home folder: tools, and settings that change how a tool works. No other
# one, since any can hold a sign-in, and nobody knows them all. What these hold of one is in the lists below.
_OPEN = frozenset("""
.bash_aliases .bash_login .bash_logout .bash_profile .bashrc .profile .zlogin .zlogout .zprofile .zshenv .zshrc .config/fish/config.fish
.inputrc .dircolors .terminfo .editorconfig .tool-versions .python-version .node-version .nvmrc .ruby-version .ignore .rgignore .fdignore .ripgreprc .config/ripgrep .config/fd .config/bat .config/user-dirs.dirs
.ssh .gnupg .gitconfig .gitignore .gitignore_global .gitattributes .gitmessage .config/git/config .config/git/ignore .config/git/attributes .config/git/hooks .config/git/template .config/gh/config.yml .config/gh/hosts.yml .config/jj .jjconfig.toml
.clang-format .clang-tidy .rustfmt.toml .config/rustfmt .flake8 .pylintrc .isort.cfg .style.yapf .mypy.ini .pydocstyle .yamllint .config/yamllint .shellcheckrc .config/shellcheckrc .rubocop.yml .config/rubocop .rspec .sqlfluff .codespellrc
.golangci.yml .config/ruff .config/flake8 .config/pycodestyle .config/pylintrc .config/black .config/yapf .config/mypy .config/clangd .ctags.d
.local/bin .local/lib .local/include .local/share/man .local/share/fonts .fonts .fonts.conf .config/fontconfig .nv
.pyenv .pip .config/pip .config/uv .local/share/uv .local/pipx .local/share/pipx .virtualenvs .local/share/virtualenv .local/share/virtualenvs .config/pypoetry .local/share/pypoetry .config/pdm .local/share/pdm .config/hatch/config.toml .local/share/hatch
.conda .condarc .config/conda .mamba .micromamba .local/share/mamba .pixi .config/pixi .rye .matplotlib .config/matplotlib .keras .local/share/jupyter/kernels .local/share/jupyter/nbconvert
.npm .npmrc .nvm .volta .nodenv .local/share/fnm .config/pnpm/rc .local/share/pnpm .yarn .yarnrc .yarnrc.yml .config/yarn .bun .bunfig.toml .deno .node-gyp
.cargo .rustup .config/go .goenv .gvm .sdkman .jenv .m2 .gradle .ivy2/cache .ivy2/local .sbt/boot .lein/self-installs .clojure .konan .rbenv .rvm .gem .gemrc .bundle .local/share/gem .phpenv .composer .config/composer .dotnet .nuget
.ghcup .cabal .stack .opam .mix .hex .elan .elm .julia .juliaup .nimble .luarocks .perl5 .perlbrew .cpan .cpanm .swiftpm .pub-cache .cmake .platformio .arduino15 .espressif .android .wasmtime .wasmer .foundry/bin
.asdf .proto .local/share/mise .local/state/mise .config/mise .linuxbrew .nix-profile .nix-defexpr .local/state/nix .config/nix .tfenv .krew .terraform.d .pulumi/bin .pulumi/plugins .config/helm .local/share/helm .ansible/collections .ansible/roles
.ollama/models .lmstudio/models .local/share/mentat/models .local/share/mentat/python .duckdb .sqliterc .psqlrc .pg_service.conf .my.cnf
""".split())
_OPEN_LIKE = (".prettierrc*", ".eslintrc*", ".stylelintrc*", ".markdownlint*", ".texlive*", ".venv*")
_REPOSITORYS = (".git", ".github", ".gitmodules", ".pre-commit-config.yaml", ".dockerignore")  # these belong to a project, also when that is the home folder
_XDG = {".config": "XDG_CONFIG_HOME", ".local/share": "XDG_DATA_HOME", ".local/state": "XDG_STATE_HOME"}
_MANY = (".cache", *sorted({str(up) for x in _OPEN for up in Path(x).parents} - {"."}))  # what holds listed ones, such as .config: never opened as a whole

# In the home folder: browsers and mail, passwords, editors, other AI agents, mentat's own files, shell histories,
# and the folders where Docker and others listen.
_PRIVATE = (".mozilla", ".cache/mozilla", ".thunderbird", ".cache/thumbnails", ".local/share/Trash", ".config/google-chrome", ".config/chromium", "snap/chromium", ".config/BraveSoftware", ".config/microsoft-edge", ".var/app",
            ".local/share/keyrings", ".config/op", ".local/share/chezmoi", ".vault-token", ".Xauthority", ".config/Code", ".config/Code - Insiders", ".config/VSCodium", ".config/Cursor", ".cursor",
            ".config/Slack", ".config/discord", ".config/Signal", ".local/share/TelegramDesktop", ".config/teams-for-linux", ".config/syncthing", ".local/state/syncthing",
            ".vscode-server/data/User", ".claude", ".claude.json", ".codex", ".gemini", ".kiro", ".config/github-copilot", ".local/share/opencode",
            ".config/mentat", ".local/share/mentat", ".local/share/mentat-web", ".cache/mentat", ".cache/mentat-bench", ".bash_history", ".zsh_history", ".python_history",
            ".psql_history", ".node_repl_history", ".local/share/fish", ".local/share/atuin", ".claude.json.backup", ".cline", ".copilot", ".config/Antigravity", ".cache/microsoft-edge", ".ipython", ".config/zed", ".cache/tracker3", ".cache/ibus",
            ".cache/google-chrome", ".cache/chromium", ".cache/BraveSoftware", ".config/vivaldi", ".cache/vivaldi", ".config/opera", ".cache/thunderbird", ".config/Element",
            ".config/1Password", ".password-store", ".local/share/recently-used.xbel", ".config/code-server", ".docker/run", ".docker/desktop", ".colima", ".rd", ".lima")
_PRIVATE_PREFIX = tuple(x + "/" for x in _PRIVATE)
# mentat's tools in ~/.cache/mentat that commands use: the secret scan before a commit, and the GPU queue.
_OWN_TOOLS = ("bin", "gpu-run.sh", "gpu-wait.sh", "gpu_queue.py", "gpu.lock")
# What they share between runs: one full test run at a time.
_OWN_SHARED = ("prepush-*",)
# Private folders' parts that a command may read: a local eval loads a model, and mentat's own programs
# there run on its Python.
_READABLE = (".local/share/mentat/models", ".local/share/mentat/python")
# What git, gh and ssh sign in with. The rest of these folders stays: a tool reads its settings there.
_SIGNINS = (".config/gh/hosts.yml", ".git-credentials", ".config/git/credentials", ".netrc", ".cache/git/credential", ".git-credential-cache")
NEW_KEY = "a new key"  # stands for each one that the person can still make in a folder
_SSH_OPEN = re.compile(r"config|known_hosts.*|authorized_keys|.*\.(pub|conf|config)")
SIGNIN_VARS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GIT_ASKPASS", "SSH_ASKPASS", "SSH_AUTH_SOCK",
               "VSCODE_GIT_IPC_HANDLE", "VSCODE_GIT_ASKPASS_NODE", "VSCODE_GIT_ASKPASS_MAIN", "VSCODE_GIT_ASKPASS_EXTRA_ARGS", "VSCODE_IPC_HOOK_CLI")
# What cloud tools, package registries, databases and others sign in with.
_ACCOUNTS = (".aws", ".azure", ".azure-devops", ".IdentityService", ".local/share/.IdentityService", ".config/gcloud", ".boto", ".s3cfg", ".oci", ".aliyun", ".bluemix",
             ".kube", ".docker", ".config/containers/auth.json", ".config/helm/registry", ".config/openstack", ".config/doctl", ".config/hcloud", ".config/rclone",
             ".terraformrc", ".terraform.d/credentials.tfrc.json", ".pulumi/credentials.json", ".wrangler", ".config/.wrangler", ".fly", ".config/netlify", ".local/share/com.vercel.cli",
             ".config/ngrok", ".ngrok2", ".config/stripe", ".sentryclirc", ".modal.toml", ".config/vastai", ".vast_api_key", ".config/glab-cli", ".config/hub",
             ".pypirc", ".local/share/uv/credentials", ".config/pypoetry/auth.toml", ".local/share/python_keyring", ".cargo/credentials", ".cargo/credentials.toml",
             ".gem/credentials", ".local/share/gem/credentials", ".bundle/config", ".composer/auth.json", ".config/composer/auth.json", ".m2/settings-security.xml",
             ".cache/huggingface/token", ".cache/huggingface/stored_tokens", ".huggingface", ".kaggle", ".config/kaggle",
             ".pgpass", ".mylogin.cnf", ".databrickscfg", ".databricks", ".snowflake", ".config/snowflake", ".snowsql", ".config/sops", ".config/fish/fish_variables",
             ".gradle/init.gradle", ".gradle/init.gradle.kts", ".gradle/init.d", ".julia/logs", ".stack/upload", ".pub-cache/credentials.json", ".android/adbkey", ".duckdb/stored_secrets", ".rye/credentials", ".mamba/auth", ".julia/servers", ".luarocks/upload_config.lua",
             ".wasmer/wasmer.toml", ".dotnet/corefx", ".config/nix/netrc", ".config/pnpm/auth.ini",
             ".hex/hex.config", ".Azure", ".azd", ".mc", ".config/configstore", ".subversion/auth", ".ollama/id_ed25519",
             ".gnupg/private-keys-v1.d", ".gnupg/openpgp-revocs.d", ".gnupg/secring.gpg", ".npm/_logs")  # npm logs its own words, `npm config set ...:_authToken=` too. gpg signs through its agent (_agent_sockets)
_ACCOUNT_FILES = (".env", ".secrets")  # as a folder it is something else, such as a Python environment
# The same places when a variable names them.
_ACCOUNT_VARS = ("KUBECONFIG", "AWS_CONFIG_FILE", "AWS_SHARED_CREDENTIALS_FILE", "AWS_WEB_IDENTITY_TOKEN_FILE", "AZURE_CONFIG_DIR", "CLOUDSDK_CONFIG",
                 "GOOGLE_APPLICATION_CREDENTIALS", "DOCKER_CONFIG", "REGISTRY_AUTH_FILE", "NETRC", "PGPASSFILE", "HF_TOKEN_PATH",
                 "BOTO_CONFIG", "TF_CLI_CONFIG_FILE", "RCLONE_CONFIG", "DATABRICKS_CONFIG_FILE", "SNOWFLAKE_HOME")
_ACCOUNTS_IN = {"HF_HOME": ("token", "stored_tokens"), "CARGO_HOME": ("credentials", "credentials.toml"), "npm_config_cache": ("_logs",), "NPM_CONFIG_CACHE": ("_logs",)}
# Settings that say where packages come from, and can hold a sign-in too. A command gets them without it: with none of them,
# a private package's name would be looked up in the public registry.
_MIXED = (".npmrc", ".yarnrc", ".yarnrc.yml", ".bunfig.toml", ".config/pnpm/rc", ".config/pip/pip.conf", ".pip/pip.conf", ".config/uv/uv.toml", ".condarc",
          ".cargo/config.toml", ".m2/settings.xml", ".gradle/gradle.properties", ".nuget/NuGet/NuGet.Config", ".config/helm/repositories.yaml", ".my.cnf",
          ".gitconfig", ".config/git/config", ".gemrc", ".pg_service.conf", ".cabal/config", ".config/pdm/config.toml", ".config/hatch/config.toml", ".config/nix/nix.conf", ".config/go/env", ".config/mise/config.toml")
# What a shell reads when it starts: `bash -l` in a script would set the left out variables again.
_STARTUP = (".bash_logout", ".zlogout", ".bashrc", ".bash_profile", ".bash_login", ".bash_aliases", ".profile", ".zshrc", ".zshenv", ".zprofile", ".zlogin", ".config/fish/config.fish")
_MIXED_VARS = ("NPM_CONFIG_USERCONFIG", "npm_config_userconfig", "PIP_CONFIG_FILE", "UV_CONFIG_FILE", "CONDARC")
_WORDS = r"token(?!s|iz)|access-tokens|gpr\.key|secret|passw|passphrase|api_?key|access_?key|credential(?!-provider|s_all)"
_SECRET_VAR = re.compile(rf"(?i){_WORDS}|signingkey|connection_?string|auth_config|_auth$|_pass$|sshpass|_pwd$|_pat$|_key\d*$|[bo][wp]_session|webhook_url")
_QUOTED = r"\"(?:\\.|[^\"\\\n])*\"|'[^'\n]*'"
# In a settings file, the value beside such a name: `name=x`, `name: x`, `{name = "x", ...}`, <name>x</name>, key="name" value="x"
_SETTING = re.compile(rf"(?i)((?:{_WORDS}|_auth\b|authident|extraheader|smtppass)[\w.-]*[\"']?\s*[=:][ \t]*)({_QUOTED}|[^\n]+)")
_NAMED = re.compile(rf"(?im)^([ \t]*[\w.-]+(?<!by)(?<!ask)(?:pass|pwd|publish\.key|signing\.key)[ \t]*[=:][ \t]*)({_QUOTED}|\S[^\n]*)")  # nexusPass=x
_ELEMENT = re.compile(rf"(?i)(<[\w.-]*(?:(?:{_WORDS})[\w.-]*|pass)>)[^<]+(?=</)|(key=\"[^\"\n]*(?:{_WORDS})[^\"\n]*\"\s+value=\")[^\"\n]*"
                      rf"|(<name>\s*[\w.-]*(?:{_WORDS}|api-key|auth(?!or))[\w.-]*\s*</name>\s*<value>)[^<]+(?=</)")  # Maven's headers
_ASSIGNED = re.compile(rf"\b(set\s+(?:-\w+\s+)*(\w+)\s+|(\w+)=)({_QUOTED}|[^\s;&|()<>\"'`$]+)")
# The name and password in an address, except of a server on this computer, as tests use.
_FAR = r"(?!(?:localhost|127\.\d+\.\d+\.\d+|\[::1\])(?:[:/?#\s\"']|$))"
_LOGIN = re.compile(rf"(?i)(?:(?<=https://)|(?<=http://))[^/\s@\"'?#]+@{_FAR}|(?<=://)[^/\s:@\"'?#]*:[^/\s@\"'?#]+@{_FAR}")
# Variables that say where a tool or a certificate is. Any other one opens nothing: NOTES=~/Documents is no tool.
_TOOLS = ("PATH", "GOPATH", "GOROOT", "GOMODCACHE", "JAVA_HOME", "CONDA_PREFIX", "CONDA_EXE", "MAMBA_ROOT_PREFIX", "VIRTUAL_ENV", "PYTHONPATH",
          "PYTHONHOME", "NODE_PATH", "LD_LIBRARY_PATH", "LIBRARY_PATH", "CPATH", "PKG_CONFIG_PATH", "CMAKE_PREFIX_PATH", "CUDA_HOME", "CUDA_PATH",
          "ANDROID_HOME", "ANDROID_SDK_ROOT", "FLUTTER_ROOT", "RUSTUP_HOME", "CARGO_HOME", "PYENV_ROOT", "NVM_DIR", "NVM_BIN", "VOLTA_HOME",
          "PNPM_HOME", "BUN_INSTALL", "DENO_INSTALL", "DENO_DIR", "SDKMAN_DIR", "GEM_HOME", "GEM_PATH", "RBENV_ROOT", "ASDF_DIR", "ASDF_DATA_DIR", "MISE_DATA_DIR", "PIPX_HOME", "R_LIBS_USER", "PERL5LIB", "HOMEBREW_PREFIX", "MAVEN_HOME",
          "GRADLE_HOME", "GRADLE_USER_HOME", "DOTNET_ROOT", "UV_CACHE_DIR", "PIP_CACHE_DIR", "HF_HOME", "HF_HUB_CACHE", "TORCH_HOME", "OLLAMA_MODELS",
          "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "GIT_SSL_CAINFO", *_MIXED_VARS)
# Tools that stand in the home folder itself, also when no variable names them.
_TOOL_HOMES = ("go", "miniconda3", "anaconda3", "miniforge3", "mambaforge", "Android/Sdk", "flutter")
# Where a link can lead to a dotfiles folder.
_DOTFILES = (".ssh", ".config", ".config/git", ".config/gh", ".gnupg", ".local/bin")
# Folders that open empty. What a command needs from /run is the name server's file and local databases.
# The computer's own services: also a named folder in there stays shut, and where one of them is a link, the folder it leads to.
_SERVICES = tuple(dict.fromkeys(x for b in ("/run", "/var/snap", "/var/lib/lxd", "/var/lib/incus") for x in (b, os.path.realpath(b))))
_BASES = (*_SERVICES, "/mnt", "/media")
_RUN = ("/run/systemd/resolve", "/run/NetworkManager/resolv.conf", "/run/resolvconf", "/run/nscd", "/run/postgresql",
        "/run/mysqld", "/run/current-system", "/run/booted-system", "/run/wrappers", "/run/opengl-driver", "/mnt/wsl/resolv.conf")
_TMP = Path("/tmp")
_DATABASE = re.compile(r"\.s\.PGSQL\.\d+|mysql.*\.sock|mongodb-.*\.sock|redis.*\.sock")
_GONE = re.compile(r"no such file|not found|does not exist|doesn't exist|cannot find|can't open|cannot open|ENOENT", re.I)
_NO_SIGNIN = re.compile(r"gh auth login|GH_TOKEN|could not read (Username|Password)|Permission denied \([a-z,-]*publickey|terminal prompts disabled|Could not read from remote repository")
# What tools say that miss one of the other sign-ins, and the tools that a card can run again with it.
_NO_ACCOUNT = re.compile(r"az login|Unable to locate credentials|NoCredentialProviders|No valid credential sources|config profile .{1,80} could not be found|You must specify a region|gcloud auth|"
                         r"active account selected|default credentials were not found|ENEEDAUTH|npm (?:login|adduser)|cargo login|cluster unreachable|(?:huggingface-cli|hf auth) login", re.I)
_TURNED_AWAY = re.compile(r"\bE401\b|\b401 (?:Unauthorized|Client Error|Error)|status code 401|no token found", re.I)
_NO_PASSWORD = re.compile(r"no password supplied|password authentication failed|Access denied for user|authentication required", re.I)
_CLOUD_TOOLS = {"az", "aws", "gcloud", "gsutil", "bq", "helm", "terraform", "tofu", "twine", "databricks", "snow"}
_PACKAGE_TOOLS = {"npm", "pnpm", "yarn", "bun", "pip", "pip3", "uv", "poetry", "cargo"}
_PACKAGE_STEPS = {"install", "i", "ci", "add", "update", "publish", "sync", "lock", "fetch", "download", "view", "whoami", "pip"}
_NO_WAY = re.compile(r"Network is unreachable|name resolution|Could not resolve host|Name or service not known|ENETUNREACH|EAI_AGAIN|ENOTFOUND|dns error|no servers could be reached|UnknownHostException|could not translate host name|Unknown (MySQL )?server host|no such host|lookup .{1,200} connection refused", re.I)
_BIG = ("node_modules", ".git", ".venv", "venv", "__pycache__")


def _exists(p: Path) -> bool:
    try:
        return p.exists()
    except OSError:
        return False


def _in(p: Path, folder: Path) -> bool:
    return p == folder or folder in p.parents


def _private(p: Path, home: Path) -> bool:
    if not _in(p, home) or p == home:
        return False
    rel = str(p.relative_to(home)) + "/"  # asked for each part of the home folder before each command: comparing text is quick
    return rel.startswith((".claude", *_PRIVATE_PREFIX)) and not rel.startswith(tuple(x + "/" for x in _READABLE))


def _homes(x: str, home: Path) -> list[Path]:
    """Where this file or folder of the home folder is: XDG_CONFIG_HOME and the like can move a part of it."""
    moved = [Path(at, x.removeprefix(own + "/")) for own, v in _XDG.items() if x.startswith(own + "/") and os.path.isabs(at := os.environ.get(v, ""))]
    return list(dict.fromkeys((home / x, *moved)))


def _shared(home: Path) -> list[Path]:
    """The folders that hold listed ones and others: they never open as a whole."""
    return [*(p for x in _MANY for p in _homes(x, home)), *(Path(at) for v in _XDG.values() if (at := os.environ.get(v)))]


def _listed(p: Path, home: Path) -> bool:
    ways = [(*Path(own).parts, *p.relative_to(at).parts) for own, at in (("", home), *((own, Path(os.environ.get(v) or "/nope")) for own, v in _XDG.items())) if _in(p, at)]
    return any("/".join(w[:n]) in _OPEN for w in ways for n in range(1, 5)) or any(fnmatch.fnmatchcase(w[0], x) for w in ways if w for x in _OPEN_LIKE)


def unlisted(p: Path, home: Path) -> bool:
    """A hidden file or folder in the home folder that isn't on the list: it may hold a sign-in, so a command that names it asks first."""
    parts = p.relative_to(home).parts if _in(p, home) else ()
    return bool(parts) and parts[0].startswith(".") and parts[0] != ".cache" and p not in _shared(home) and not _listed(p, home) and not _private(p, home)


def asks(p: Path, home: Path) -> bool:
    """mentat's own file tools ask before they read this: an unlisted place, or a private one but for mentat's own scratch files."""
    return unlisted(p, home) or _private(p, home) and not _in(p, home / ".cache/mentat")


def opens(folder: Path, p: Path, home: Path) -> bool:
    """A folder that the person opened opens this too. A place that asks only when they opened that one itself."""
    return _in(p, folder) and (not asks(p, home) or asks(folder, home))


def _services(p: Path) -> bool:
    return any(_in(p, Path(b)) for b in _SERVICES)


def _refused(p: Path, home: Path) -> bool:
    """Nothing opens these: the whole home folder, the folders that all programs share in there, what is private, and places where other programs listen."""
    return p in (home, *home.parents, *_shared(home)) or any(p == Path(b) for b in (*_BASES, *_other_homes(home))) or _private(p, home) or _services(p) or p.is_socket()


def _said(home: Path) -> list[Path]:
    """Folders in ~/.cache that a variable names for big downloads."""
    named = (Path(os.path.normpath(os.environ.get(v) or "/nope")) for v in _DATA_VARS)
    return [p for p in named if home / ".cache" in p.parents and not _private(p, home) and p.relative_to(home / ".cache").parts[0] not in (*_CACHES, *_CACHED_PROGRAMS)]


def _account(folder: Path) -> int:
    return folder.stat().st_uid


@functools.lru_cache(1)
def _listed_homes(minute: int, at: Path) -> tuple[Path, ...]:
    out = []
    with contextlib.suppress(OSError):
        for d in at.resolve().iterdir():
            with contextlib.suppress(OSError):  # a folder of the system or of mentat's own account is shared, or holds tools (Linuxbrew)
                if d.is_dir() and not d.is_symlink() and (uid := _account(d)) >= 1000 and uid != os.getuid() and not _in(Path(sys.prefix), d):
                    out.append(d)
    return tuple(out)


def _other_homes(home: Path) -> list[Path]:
    """The home folders of other people on this computer. They open empty."""
    return [d for d in _listed_homes(int(time.time() // 60), Path("/home")) if not _in(home, d)]


def _hidden_at(p: Path, home: Path) -> bool:
    """A command can't see this path unless something opens it."""
    if _in(p, home):
        parts = p.relative_to(home).parts
        if parts[:1] == (".cache",) and len(parts) > 1 and parts[1] not in (*_CACHES, *_CACHED_PROGRAMS):
            return not any(_in(p, x) for x in _said(home))
        return bool(parts) and p not in _shared(home) and (not _listed(p, home) and parts[0] != ".cache" or _private(p, home))
    return any(_in(p, Path(b)) for b in (*_BASES, *_other_homes(home)))


def _tools(home: Path) -> list[tuple[Path, bool]]:
    """Tools in a place that would be hidden: ~/miniconda3 for ~/miniconda3/bin in PATH, and a certificate's file. Each with
    whether to look for passwords in it: not in an installed tool, which is big and holds none of the person's."""
    out = [(home / x, False) for x in _TOOL_HOMES]
    named = dict.fromkeys(x for name in _TOOLS for x in os.environ.get(name, "").split(os.pathsep) if x.startswith("/") and len(x) < 1000 and os.path.exists(x))
    for p in dict.fromkeys(p for x in named for p in (Path(x).resolve(), Path(os.path.normpath(x)))):  # by both ways, when a link leads there
        if not p.is_socket():
            top = p.parent if p.name in ("bin", "Scripts", "shims") else p
            if p != top and _in(top, home) and not _refused(top, home) and top.name.startswith(".") and not (top / "pyvenv.cfg").exists():
                out += [(x, True) for x in top.iterdir() if x.is_dir()]  # ~/.tool/bin leads to what lies beside it. Loose files there can be settings with a sign-in
                continue
            if conda := next((x for x in list(top.parents)[:2] if x != home and (x / "conda-meta").is_dir()), None):
                top = conda  # condabin and CONDA_EXE say only a part of it
            installed = top != home and not (top / ".git").exists() and any((top / y).exists() for y in ("lib", "pyvenv.cfg", "conda-meta")) and not any(map(secret_name, os.listdir(top)))
            out.append((top, False) if installed else (p, True))
    return [(p, look) for p, look in out if _in(p, home) or not any(_in(p, Path(b)) for b in _BASES)]


def _links(folder: Path, real: bool = True) -> list[Path]:
    try:
        return [p.resolve() if real else p for p in folder.iterdir() if p.is_symlink()]
    except (OSError, RuntimeError):
        return []


def _git_includes(home: Path) -> list[Path]:
    """Files that the person's git settings read, such as the name and address for work: without them a commit gets the wrong one."""
    out = []
    for f in (home / ".gitconfig", home / ".config/git/config"):
        try:
            for x in re.findall(r"(?m)^\s*path\s*=\s*\"?([^\"\n]+?)\"?\s*$", f.read_text(errors="replace")):
                p = (f.parent / (str(home) + x[1:] if x.startswith("~/") else x)).resolve()
                out += [p] if p.is_file() else []
        except (OSError, RuntimeError, ValueError):
            pass
    return out


_NEEDS: dict[Path, list[Path]] = {}


def _store(home: Path) -> Path:
    return home / ".local/share/mentat/sietch"


def _project_needs(folder: Path, home: Path) -> list[Path]:
    """What a project points at outside itself. Looked up once, before the first command here ever runs, and kept: a command
    can write all of it, so it is never read from the project again. One that a command may have written before, as part of
    a bigger project, gets nothing. Of a list that an older mentat wrote, only what counts today."""
    if folder not in _NEEDS:
        at = {f: _store(home) / (hashlib.sha256(str(f).encode()).hexdigest()[:32] + ".json") for f in (folder, *folder.parents)}
        try:
            old = at[folder].exists() and "rule" not in (was := json.loads(at[folder].read_text()))
            if old:
                found = [p for p in _points_at(folder) if str(p) in was["needs"]]
                at[folder].unlink()
            if not at[folder].exists():
                found = found if old else [] if any(at[f].exists() for f in folder.parents) else _points_at(folder)
                at[folder].parent.mkdir(parents=True, exist_ok=True)
                part = at[folder].with_suffix(f".{os.getpid()}.{threading.get_ident()}")
                part.write_text(json.dumps({"folder": str(folder), "needs": list(map(str, found)), "rule": 2}))
                try:
                    os.link(part, at[folder])  # the first one stays
                except FileExistsError:
                    pass
                part.unlink()
            _NEEDS[folder] = [Path(x) for x in json.loads(at[folder].read_text())["needs"]]
        except (OSError, ValueError, TypeError, KeyError):
            _NEEDS[folder] = []
    return [p for p in _NEEDS[folder] if p == p.resolve() and not _in(folder, p) and not unlisted(p, home)]


def look_at(folders: list[Path]) -> None:
    for folder in dict.fromkeys(map(_real, folders)) if not missing() else ():
        _project_needs(folder, Path.home().resolve())


def _brought(folder: Path) -> set[bytes] | None:
    """The names at the top of a project that git keeps, so they came with it or go on to others. None: nothing says what was made here."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")}
    try:  # bytes: a name that isn't text would come back as another one
        r = subprocess.run(["git", *_QUIET, "-C", str(folder), "ls-files", "-z"], capture_output=True, timeout=10, env={**env, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none"})
        names = {x.split(b"/")[0] for x in r.stdout.split(b"\0") if x}
        return names if not r.returncode and (names or (folder / ".git").exists()) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _plainly(text: str, folder: Path) -> list[Path]:
    """Where it leads, when the text says it in full and by no way through the project."""
    p = Path(re.sub("/+", "/", text))
    try:
        if not p.is_absolute() or ".." in p.parts or any(_in(p, Path(x)) for x in ("/proc", "/dev", "/sys")) or any(_in(links.real(x), folder) for x in (p, *p.parents)):
            return []
        return [p.resolve()]
    except (OSError, RuntimeError, ValueError):  # it leads round in a circle
        return []


def _points_at(folder: Path) -> list[Path]:
    """Links at its top, the Python its environment comes from, and packages that it runs from their source. Only what was made on
    this computer, and a few: a project from elsewhere doesn't say what its commands can read here."""
    if (brought := _brought(folder)) is None:
        return []
    out = [x for p in _links(folder, real=False) if os.fsencode(p.name) not in brought for x in _plainly(os.readlink(p), folder)]
    try:
        for env in (folder / x for x in (".venv", "venv") if x.encode() not in brought):
            if m := re.search(r"(?m)^home\s*=\s*(/.+)$", (env / "pyvenv.cfg").read_text(errors="replace") if (env / "pyvenv.cfg").is_file() else ""):
                out += [base.parent for base in _plainly(m.group(1).strip(), folder) if base.name == "bin" and (base / "python3").exists()]
            for pth in env.glob("lib/python*/site-packages/*.pth"):
                src = [p for x in _small(pth).splitlines() if x.startswith("/") for p in _plainly(x, folder)]
                out += [p for p in src if any((d / f).is_file() for d in (p, p.parent) for f in ("pyproject.toml", "setup.py"))]
    except (OSError, RuntimeError, ValueError):
        pass
    return out if len(out := list(dict.fromkeys(out))) <= 8 else []


def _repository(folder: Path, home: Path) -> list[Path]:
    """The repository that a project is a part of. Git needs its top."""
    if (folder / ".git").exists():
        return []
    return [p for p in folder.parents if p != home and p not in home.parents and (p / ".git").exists()][:1]


def named(command: str, cwd: Path, home: Path, secret=lambda p: False) -> list[Path]:
    """The hidden paths this command names itself, never the whole home folder, a credential, or a socket. Nor what a link in
    the project leads to: a command can make one, and the next command's words would open it."""
    out = []
    text = re.sub(r"\$(?:HOME\b|\{HOME\})", lambda m: str(home), re.sub(r'"(\$HOME|\$\{HOME\})"(?=/)', r"\1", command))
    quoted = [a or b for a, b in re.findall(r'"([^"\n]*/[^"\n]*)"|\'([^\'\n]*/[^\'\n]*)\'', text)]  # a name with a space
    for w in [*re.findall(r"[^\s'\"(){};|&<>,=`*?\[\]]+", text), *quoted]:
        if "/" not in w and not w.startswith("~") and w != ".." or "$" in w or "://" in w:
            continue
        try:
            said = cwd / (str(home) + w[1:] if re.match(r"~(/|$)", w) else w)
            p = said.resolve()
            if _in(Path(os.path.normpath(said)), cwd) and not _in(p, cwd.resolve()):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        if _hidden_at(p, home) and _exists(p) and not _refused(p, home) and not secret(p) and not (p.is_file() and secret_name(p.name)) and not is_env_file(p) and not any(unlisted(x, home) for x in (p, Path(os.path.normpath(said)))):
            out.append(p)
    return out


_TOO_BIG: set[Path] = set()  # folders that stayed hidden for it
_KEYS = re.compile(r"(?!.*\.pub$)(id_(rsa|dsa|ecdsa|ed25519).*|.+\.(env|ppk|p8)|.+\.(tfvars|tfstate|ovpn)(\..+)?|\.?kubeconfig(\..+)?|\.env[~_-](?!example|sample|template|dist|defaults).*|\.dev\.vars|\.flaskenv"
                   r"|(credentials|secrets|client[-_]?secret[\w-]*)(\.(json|ya?ml|toml|ini|cfg|conf|txt))?|(auth|service[-_]?account[\w-]*|token|local\.settings)\.json"
                   r"|\.htpasswd|_netrc|\.vault-token|\.boto|\.s3cfg|\.my\.cnf|\.dockercfg)")


def secret_name(name: str) -> bool:
    """A file that by its name holds passwords or a key."""
    low = name.lower()
    return is_env_file(Path(low)) or low in _SECRET_FILES or bool(_SECRET_NAMES.match(low) or _KEYS.fullmatch(low))


DOOR = "mentat-git-"  # typedgit.py's socket, made for the sandbox. It comes and goes with the terminal, which must not end other commands


def secrets_in(folder: Path, but: list[Path] = ()) -> list[Path] | None:
    """What stays hidden in an opened folder, however deep: files with passwords or keys, and sockets. Not in `but`, which
    are open anyway. None: too big to look through in time."""
    out: list[Path] = []
    end, todo = time.monotonic() + 1.5, [str(folder)]
    while todo:
        at = todo.pop()
        if time.monotonic() > end or len(out) > 1000:
            _TOO_BIG.add(folder)
            return None
        try:
            with os.scandir(at) as entries:
                for e in entries:
                    try:
                        if e.is_symlink():  # what it leads to is hidden or not by its own place
                            continue
                        if e.is_dir():
                            if e.name not in _BIG and not any(_in(Path(e.path), b) for b in but):
                                todo.append(e.path)
                            elif e.name in (".venv", "venv") and os.path.isfile(env := os.path.join(e.path, ".env")):
                                out.append(Path(env))
                        elif secret_name(e.name) or not e.is_file() and stat.S_ISSOCK(e.stat().st_mode) and not tmp_socket(Path(e.path)) and not e.name.startswith(DOOR):
                            out.append(Path(e.path))
                    except OSError:  # gone since, or not to be looked at: the others still count
                        continue
        except OSError:
            continue
    return out


def masks_in(folder: Path, but: list[Path] = ()) -> list[str] | None:
    found, empty = secrets_in(folder, but), _empty()
    return None if found is None else [w for f in found for w in ("--ro-bind-try", empty, str(f))]


def _real(p: Path) -> Path:
    try:
        return p.resolve()
    except (OSError, RuntimeError):
        return p


def _behind(folder: Path, home: Path, zones: list[Path], seen: list[Path]) -> list[Path]:
    """What a link in ~/.ssh to another folder leads to. All of a small folder. Of a big one, or one that the project has a
    part in, only what is a key by its name or its first lines: the rest is used for other things."""
    out, looked, end = [], 0, time.monotonic() + 1.5
    todo, some = [folder], any(_in(folder, Path(z).resolve()) or _in(Path(z).resolve(), folder) for z in zones)
    while todo and looked < 20_000 and time.monotonic() < end:
        at = todo.pop(0)  # what is near first
        if at in seen or at == home or at in home.parents:
            continue
        seen.append(at)
        try:
            entries = list(at.iterdir())
        except OSError:
            continue
        looked += len(entries)
        todo += [_real(p) for p in entries if p.is_dir()]
        out += [p for p in entries if not p.is_dir() and not _SSH_OPEN.fullmatch(p.name)]
    return [p for p in out if secret_name(p.name) or _is_key(p)] if some or looked > 200 or todo else out


def _is_key(p: Path) -> bool:
    try:
        if not p.is_file():
            return False
        with p.open("rb") as f:
            return bool(re.search(rb"(?m)^(-----BEGIN [A-Z ]*PRIVATE KEY|PuTTY-User-Key-File)", f.read(2000)))
    except (OSError, RuntimeError):
        return False


def _signins(home: Path, zones: list[Path] = (), later: bool = False) -> list[Path]:
    """The files and sockets that git, gh and ssh sign in with, where they really are. `later`: also where one can be made."""
    found, seen, links = [home / x for x in _SIGNINS], [], []
    for at, dirs, files in os.walk(_real(home / ".ssh")):  # all of it, however many
        seen.append(Path(at))
        found += [Path(at, n) for n in files if not _SSH_OPEN.fullmatch(n)]
        links += [Path(at, n) for n in dirs if os.path.islink(os.path.join(at, n))]
    for link in links:
        found += _behind(_real(link), home, zones, seen)
    for f in [f for at in seen[:500] for f in at.glob("*conf*")][:100]:  # ~/.ssh/config can include others
        try:
            found += [home / k.strip().removeprefix("~/") for k in re.findall(r"(?im)^\s*IdentityFile[\s=]+\"?([^\"\n%]+)", _small(f.resolve()))]
        except (OSError, RuntimeError):
            continue
    xdg = os.environ.get("XDG_CONFIG_HOME") or home / ".config"
    beside: dict[Path, list[str]] = {}
    for p in (p for x in (*_SIGNINS, *_ACCOUNTS, *_MIXED) for p in _homes(x, home) if _listed(p.parent, home)):
        beside.setdefault(p.parent, []).append(p.name)
    for at, names in beside.items():  # a copy of one, such as credentials.toml.bak
        with contextlib.suppress(OSError):
            found += [at / n for n in os.listdir(at) if n not in names and n.startswith(tuple(names))]
    found += [Path(os.environ.get("GH_CONFIG_DIR") or Path(xdg, "gh"), "hosts.yml"), Path(xdg, "git/credentials")]
    accounts = [p for x in _ACCOUNTS for p in _homes(x, home)] + [home / x for x in _ACCOUNT_FILES if (home / x).is_file()]
    found += [p for x in accounts for p in (x, *_links(x))]
    named = [Path(x) for v in _ACCOUNT_VARS for x in os.environ.get(v, "").split(os.pathsep) if os.path.isabs(x)] + [Path(os.environ.get(v) or "/nope", n) for v, ns in _ACCOUNTS_IN.items() for n in ns]
    found += [p for p in map(_real, named) if not _of_project(p, home, zones) and _can_hide(p, home)]
    if later:
        found += [at / NEW_KEY for at in seen]
    sockets = [Path(os.environ.get("SSH_AUTH_SOCK") or "/nope"), Path(f"/run/user/{os.getuid()}/gnupg/S.gpg-agent.ssh"), *(home / ".gnupg" / f"S.{x}" for x in ("gpg-agent.ssh", "gpg-agent.browser", "scdaemon", "dirmngr"))]
    return [p for p in dict.fromkeys(_real(p) for p in (*found, *sockets)) if later or _exists(p)]


def _can_hide(p: Path, home: Path) -> bool:
    """Not /dev/null, which often stands for "no settings", and no folder that programs need."""
    return os.path.isfile(p) or os.path.isdir(p) and not _in(home, p) and len(p.parts) > 2 and not re.match(r"/(etc|usr|s?bin|lib\w*|proc|sys|dev|run|nix|snap|boot)/", f"{p}/")


def _of_project(p: Path, home: Path, zones: list[Path]) -> bool:
    """A variable can name a file of the project itself, such as a test cluster's. That is no sign-in of the person."""
    return any(_in(_real(p), z) and not _in(home, z) for z in map(_real, zones))


def _mixed(home: Path, zones: list[Path] = ()) -> list[tuple[Path, str]]:
    """Shells' and package tools' settings, where they really are, each with a copy without sign-ins, also when there is none now."""
    places = {_real(f): x in _STARTUP for x in (*_MIXED, *_STARTUP) for f in _homes(x, home)}
    places |= {_real(p): False for v in _MIXED_VARS if not _of_project(p := Path(os.environ.get(v) or "/nope"), home, zones)}
    places |= {_real(p): False for p in _git_includes(home)}
    out = []
    for p, startup in places.items():
        if os.path.isfile(p):  # False for a place that this user can't look at
            try:
                text = _small(p) if p.stat().st_size <= 100_000 else ""
                out.append((p, _kept(_cleaned(text, startup))))
            except OSError:
                out.append((p, _empty()))
    return out


def _cleaned(text: str, startup: bool = False) -> str:
    """The text of a settings file without the sign-ins in it. The rest has to stay as valid as it was."""
    from . import secretscan  # late: it imports this module
    def empty(m: re.Match) -> str:
        v = m[m.lastindex]
        if startup and (not (_SECRET_VAR.search(m[2] or m[3]) or _key_text(v)) or v[0] != "'" and re.search(r"[$`]", v)) or v.startswith("$"):
            return m[0]  # `$(pass show x)` and ${TOKEN} are no sign-in by themselves
        rest = ""
        if not startup and v[0] not in "\"'":
            if v.strip().lower() in ("true", "false"):
                return m[0]
            inline = "{" in m.string[m.string.rfind("\n", 0, m.start()) + 1:m.start()]
            rest = v[end.start():] if (end := re.search(r"\s*[,}]" if inline else r"\s*-->", v)) else ""
        return m[1] + ('""' if v[0] in "\"'" or m[1].endswith((": ", " ")) and "=" not in m[1] else "") + rest
    text = "".join(ln if startup and re.search(r"(?i)_proxy", ln) else _LOGIN.sub("", ln) for ln in text.splitlines(True))
    if startup:
        return _ASSIGNED.sub(empty, text)
    text = _ELEMENT.sub(lambda m: m[1] or m[2] or m[3], _NAMED.sub(empty, _SETTING.sub(empty, text)))
    for rx in secretscan.RULES.values():  # a key says what it is, whatever its name
        text = "".join(rx.sub("", ln) if len(ln) < 5000 else ln for ln in text.splitlines(True))
    return re.sub(r"/t/[^/\s\"']+", "", text)  # conda's sign-in stands in the path


def _kept(text: str) -> str:
    """A file with this text where no command can write, and which only the person can read."""
    f = Path(_empty()).with_name("clean-" + hashlib.sha256(text.encode()).hexdigest()[:16])
    if not f.exists():
        for old in f.parent.glob("clean-*"):
            if time.time() - old.stat().st_mtime > 30 * 86400:
                old.unlink(missing_ok=True)
        fd, new = tempfile.mkstemp(prefix="clean-", dir=f.parent)
        with os.fdopen(fd, "w") as out:
            out.write(text)
        os.replace(new, f)
    elif time.time() - f.stat().st_mtime > 86400:
        os.utime(f)  # it is in use
    return str(f)


def _key_text(value: str) -> bool:
    """Whether it looks like a key, whatever its name says."""
    from . import secretscan  # late: it imports this module
    return any(rx.search(value[:5000]) for rx in (*secretscan.RULES.values(), secretscan.PRIVATE_KEY))


def _signin_vars(env: dict[str, str] | None = None, own: frozenset[str] = frozenset()) -> tuple[list[str], dict[str, str]]:
    """The variables that no command gets, and those that it gets without the sign-in in them. `env`: what it starts with.
    `own`: the names in it that the project itself sets (direnv). They stay."""
    drop, clean = list(SIGNIN_VARS), {}
    for k, v in (os.environ if env is None else env).items():
        if k in SIGNIN_VARS or k in _ACCOUNT_VARS or k in own:  # those name a file, which is hidden
            continue
        if _SECRET_VAR.search(k) or _key_text(v):
            drop.append(k)
        elif not k.lower().endswith("_proxy") and (short := _LOGIN.sub("", v)) != v:  # without a proxy's there is no network
            clean[k] = short
    return drop, clean


def without_signins(env: dict[str, str] | None = None, own: frozenset[str] = frozenset()) -> list[str]:
    """The words that start a program without them."""
    drop, clean = _signin_vars(env, own)
    return ["/usr/bin/env", *(w for k in (*drop, *_CACHE_VARS) for w in ("-u", k)), *(f"{k}={v}" for k, v in clean.items())]


def powerless() -> list[str]:
    """bwrap's options that leave a command no rights over the sandbox itself. Only root has any, and bwrap keeps them for it."""
    return [*(["--unshare-user"] if os.getuid() == 0 else []), "--cap-drop", "ALL"]


@functools.lru_cache(1)
def _roots_own(minute: int) -> list[Path]:
    """What only root can read of the system's settings and data, such as /etc/shadow. A command of root's mentat could too."""
    out, todo = [], [(Path("/etc"), 9), (Path("/var"), 3), (Path("/srv"), 1), (Path("/root"), 0)]
    while todo:
        at, deeper = todo.pop()
        try:
            mode = at.lstat().st_mode
            folder = stat.S_ISDIR(mode)
            if at.lstat().st_uid == 0 and (folder or stat.S_ISREG(mode)) and mode & (5 if folder else 4) != (5 if folder else 4):
                out.append(at)
            elif folder and deeper:
                todo += [(p, deeper - 1) for p in at.iterdir()]
        except OSError:
            continue
    return out


def roots_own(home: Path, zones: list[Path], opened: list[Path]) -> list[str]:
    """bwrap's options that close it, for a mentat of root: "Permission denied", as for anybody else. What the person opened in there stays."""
    out: list[str] = []
    for p in _roots_own(int(time.monotonic() // 60)) if os.getuid() == 0 else ():
        inside = [x for x in dict.fromkeys(map(_real, [*zones, *opened])) if _in(x, p) and _exists(x)]
        if _in(home, p) or p in inside or not os.path.lexists(p):  # the list is up to a minute old, and /var/tmp changes
            continue
        if inside:
            out += ["--tmpfs", str(p), *(w for x in sorted(inside) for w in ("--bind" if x in map(_real, zones) else "--ro-bind", str(x), str(x))), "--remount-ro", str(p)]
        else:
            out += ["--ro-bind", _closed(p.is_dir()), str(p)]
    return out


def _closed(folder: bool) -> str:
    """An empty file or folder that nobody without root's rights can open."""
    at = Path(_empty()).with_name("closed" + "-folder" * folder)
    if not at.exists():
        at.mkdir(0, exist_ok=True) if folder else at.touch(0)
    return str(at)


def _agent_sockets() -> list[str]:
    """What git signs commits with: gpg's agent and its list of keys. Not the program beside them, which fetches keys from any address."""
    at = f"/run/user/{os.getuid()}/gnupg"
    return [f"{d}/{n}" for d in (at, *glob.glob(f"{at}/d.*")) for n in ("S.gpg-agent", "S.keyboxd")]


def _agents_door(p: Path) -> str:
    """What a command gets in the place of gpg's agent: its second socket, which signs and decrypts but gives no key away. It
    asks for a passphrase by itself, once, also when the person has just typed it elsewhere."""
    second = p.with_name("S.gpg-agent.extra")
    return str(second) if second.is_socket() else _empty()


def procs() -> list[str]:
    """bwrap's options for /proc: this computer's settings read-only, and not the names of the person's keys."""
    return ["--proc", "/proc", "--ro-bind", "/proc/sys", "/proc/sys", *(["--ro-bind", _empty(), "/proc/keys"] if os.path.exists("/proc/keys") else [])]


def without_lookups() -> list[str]:
    """bwrap's options for a room without a network: no socket of a service that looks names up, only the files beside it."""
    return [w for d in ("/run/systemd/resolve", "/run/nscd") if os.path.isdir(d)
            for w in ("--tmpfs", d, *(x for f in glob.glob(f"{d}/*") if os.path.isfile(f) for x in ("--ro-bind-try", f, f)), "--remount-ro", d)]


def tmp_socket(p: Path) -> bool:
    """Whether a command may reach this socket in /tmp: a local database's."""
    return bool(_DATABASE.fullmatch(p.name))


def _real_tmp(command: str) -> list[Path]:
    """What a command gets of the computer's own /tmp: what its words or the environment name there, and databases."""
    named = [f for w in re.findall(r"(?<![\w.~-])/tmp/[^\s'\"(){};|&<>,=`$]+", command) for f in (glob.glob(w)[:200] if set(w) & set("*?[") else [w])]
    named += [v for k, v in os.environ.items() if v.startswith("/tmp/") and k not in ("TMPDIR", "HOME", "PWD", "OLDPWD")]
    out = []
    for x in named:
        p = Path(os.path.normpath(x))
        while len(p.parts) > 3 and not _exists(p):  # a new file in a folder there: the write must still fail as read-only
            p = p.parent
        out += [p] if _TMP in p.parents and _exists(p) and not p.is_socket() else []
    return out + [f for f in _TMP.glob("*") if tmp_socket(f) and f.is_socket()]


def _boxes() -> Path:
    return Path.home().resolve() / ".cache/mentat/box"


def _box(project: Path, home: Path) -> Path | None:
    """Where the downloads of this project's commands stay, a folder for each program. A worktree has those of its main checkout. None:
    no room for it. Commands write in these folders, never beside them, so nothing here can be a link of theirs."""
    top = next(iter(git_folders(project, home)), project.resolve() / ".git")  # not where a .git leads that a command made
    at = _boxes() / hashlib.sha256(os.fsencode(top)).hexdigest()[:16]
    try:
        for name in ("npm", *(n for n, program in _CACHES.items() if shutil.which(program) or (home / ".cache" / n).is_dir())):
            (at / name).mkdir(parents=True, exist_ok=True)
            (at / name).chmod(0o700)  # a command can close it
        os.utime(at)
    except OSError:
        return None
    _tidy(at.parent)
    return at


@functools.lru_cache(1)
def _tidy(boxes: Path) -> None:
    """Once per mentat: deletes the downloads of projects without a command for 30 days."""
    old = []
    with contextlib.suppress(OSError):
        for at in boxes.iterdir():
            with contextlib.suppress(OSError):
                if at.suffix != ".old" and time.time() - at.stat().st_mtime > 30 * 86400:
                    at = at.rename(at.with_name(f"{at.name}-{secrets.token_hex(4)}.old"))  # another mentat may start there right now
                old += [str(at)] if at.suffix == ".old" else []
    if old:  # gigabytes, maybe. Some tools make their folders read-only
        with contextlib.suppress(OSError):
            subprocess.Popen(["/bin/sh", "-c", 'chmod -R u+rwX "$@"; rm -rf "$@"', "sh", *old], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _caches(home: Path, box: Path | None, again: list[Path] = (), zones: list[Path] = ()) -> list[str]:
    """bwrap's options for ~/.cache and ~/.npm. `again`: a project in there."""
    from .approvals import _sandbox_cache
    at, npm, own = home / ".cache", home / ".npm", _sandbox_cache(box.name if box else "")
    out = ["--bind", own, str(at)] if own else ["--tmpfs", str(at)]
    out += [w for p in (at / n for n in _CACHED_PROGRAMS) if p.is_dir() for w in ("--ro-bind", str(p), str(p))]
    if box:
        out += [w for p in sorted(box.iterdir()) for w in ("--bind", str(p), str(at / p.name)) if p.name != "npm"]
        if not again or npm.is_dir():  # in a home folder that is the project bwrap can't make it
            out += ["--bind", str(box / "npm"), str(npm)]
    out += [w for p in _said(home) if p.is_dir() for w in ("--ro-bind-try", str(p), str(p))]
    return out + [w for p in again if _in(p, at) for w in ("--bind" if p in zones else "--ro-bind", str(p), str(p))]


def _cached_data(home: Path, project: Path) -> list[str]:
    """bwrap's options that show the person's models and Poetry's environments, the project's own one to write in: as Poetry names it."""
    out = [w for n in _CACHED_DATA if (home / ".cache" / n).is_dir() for w in ("--ro-bind-try", str(home / ".cache" / n), f"{_DATA_AT}/{n}")]
    mark = base64.urlsafe_b64encode(hashlib.sha256(os.fsencode(os.path.realpath(project))).digest()).decode()[:8]
    for p in (home / ".cache/pypoetry/virtualenvs").glob(f"*-{mark}-py*"):
        out += ["--bind-try", str(p), f"{_DATA_AT}/pypoetry/virtualenvs/{p.name}"] if p.is_dir() and not p.is_symlink() else []
    return out


def links_to_data(words: list[str], home: Path) -> str:
    """What a command's shell does first: it links to what `_cached_data` shows, and drops links to what is gone. In the sandbox, since
    commands can put anything in these folders."""
    names = [n for n in _CACHED_DATA if f"{_DATA_AT}/{n}" in words]
    each = (f'mkdir -p {to}; find {to} -maxdepth 1 -xtype l -delete; find {_DATA_AT}/{n} -mindepth 1 -maxdepth 1 ! -name ".*" -exec ln -s -t {to} {{}} +; '
            for n, to in ((n, shlex.quote(str(home / ".cache" / n))) for n in names))
    return f"{{ {''.join(each)}}} >/dev/null 2>&1; " if names else ""


def view(home: Path, cwd: Path, zones: list[Path], keep: list[Path], tmp: str, command: str = "", scratch: bool = False, later: set[str] | None = None) -> tuple[list[str], list[str]]:
    """bwrap's options before and after the ones that open the writable folders. `tmp`: mentat's scratch folder. `later` gets the
    places where the person can make a sign-in."""
    own = [Path(cwd), *map(Path, zones)]
    real_tmp = not scratch and not any(_in(_TMP, z) for z in own)
    others = [str(d) for d in _other_homes(home) if not any(_in(z, d) for z in own)]
    bases = [b for b in (*(["/tmp"] if real_tmp else []), str(home), *_BASES, *others) if os.path.isdir(b) and not os.path.islink(b)]
    bases.sort(key=lambda b: len(Path(b).parts))  # the home folder can be on /mnt
    project = Path(next(iter(zones), cwd))
    box = _box(project, home)
    front: list[str] = []
    for b in dict.fromkeys([*bases, str(home)]):
        front += ["--tmpfs", b] if b in bases else []
        front += _caches(home, box) if b == str(home) else []
        for p in _real_tmp(command) if b == "/tmp" else []:
            if (hide := masks_in(p, own) if p.is_dir() else []) is not None:
                front += ["--ro-bind-try", str(p), str(p), *hide]
    opened = [p for p in (*(p for x in sorted(_OPEN - {".npm"}) for p in _homes(x, home)), *(p for x in _OPEN_LIKE for p in home.glob(x))) if _exists(p) and not _private(p, home)]
    front += _cached_data(home, project)
    masks: list[str] = []
    linked = [*(_real(p) for x in _DOTFILES for p in _links(home / x, real=False) if x != ".config" or _listed(p, home)), *_git_includes(home)]
    looked = [(p, True) for p in (*keep, *linked, *(n for z in dict.fromkeys(own) for n in (*_project_needs(z, home), *_repository(z, home))))]
    for p, look in [*((p, False) for p in own), *_tools(home), *looked]:
        if p not in own and any(_in(p, z) for z in own):
            continue  # it is there already, and by itself it couldn't be moved or deleted
        if p in opened or not _hidden_at(p, home) or _refused(p, home) and p not in own or p == home:
            continue
        if look and p.is_dir() and not any(_in(p, z) for z in own):
            if (hide := masks_in(p, own)) is None:
                continue
            masks += hide
        opened.append(p)
    for p in [*map(Path, _RUN), *map(Path, _agent_sockets()), *dict.fromkeys(opened)]:
        if _exists(p) and os.access(p, os.R_OK):
            front += ["--ro-bind-try", str(p), str(p)]
    whole = any(_in(home, z) for z in own)  # the person works in the home folder itself
    back = _home_itself(home, list(map(Path, zones))) if any(_in(home, z) for z in map(Path, zones)) else []
    back += _caches(home, box, own, list(map(Path, zones))) if whole else []  # once more, over that folder
    for x in _PRIVATE:
        p = home / x
        if not _exists(p) or p in own or "/" not in x and not whole and not any(_in(z, p) for z in own):  # not there at all
            continue
        # ~/.config can be a link itself. In the sandbox it is a folder, so both places need the cover,
        # but not in a folder of the project, where it is a link again.
        top, rest = home / Path(x).parts[0], Path(x).relative_to(Path(x).parts[0])
        twice = [p] if top.is_symlink() and not any(_in(p, z) for z in own) and p.resolve() == top.resolve() / rest else []
        for p in [*twice, p.resolve()]:
            back += _cover(x, p, home, tmp, own, list(map(Path, zones)))
    if whole:
        mine = [*map(Path, zones), Path(cwd), *(p for p, _ in (*_tools(home), *looked))]
        for p in dict.fromkeys(_real(x) for at in (home, *_shared(home)) if at.is_dir() for x in at.iterdir() if x.name not in _REPOSITORYS and unlisted(x, home)):
            if _in(p, home) and p != home and not any(_in(z, p) and z != home for z in mine) and not any(p == m or p in m.parents for m in _shared(home)):
                back += ["--ro-bind", _closed(p.is_dir()), str(p)]
    shown = [Path(front[i + 2]) for i, w in enumerate(front) if w == "--ro-bind-try"]
    seen = [*(home / ".cache" / n for n in _CACHED_PROGRAMS), *(s for s in shown if not any(_in(s, z) for z in own)), *own]
    seen = [(s, s.resolve()) for s in dict.fromkeys(seen)]
    signins = _signins(home, own, later=True)
    for p in filter(_exists, signins):
        for at in _seen_at(p, seen, home):  # nowhere: it isn't there, and bwrap can't make a place for it
            back += ["--tmpfs", str(at)] if p.is_dir() else ["--ro-bind", _empty(), str(at)]
            back += [w for z in own if p.is_dir() and _in(z, at) for w in ("--bind" if z in map(Path, zones) else "--ro-bind", str(z), str(z))]
    for p in (_real(Path(x)) for x in (*_agent_sockets(), home / ".gnupg/S.gpg-agent") if Path(x).name == "S.gpg-agent" and _exists(Path(x))):
        back += [w for at in _seen_at(p, seen, home) for w in ("--ro-bind", _agents_door(p), str(at))]
    for p, copy in _mixed(home, own):
        back += [w for at in _seen_at(p, seen, home) for w in ("--ro-bind", copy, str(at))]
    made = {str(at) for p in (*signins, *(p for x in _MIXED for p in _homes(x, home))) for at in _seen_at(p, seen, home)}
    if later is not None:
        later |= made
    if not whole and not (scratch and _in(home, _TMP)):  # a /tmp of its own comes over that one
        front, own_folders = _apart(front, {*_targets([*masks, *back]), *made}, home, own)
        back += own_folders
    for b in bases:  # a write there must fail, not vanish
        back += ["--remount-ro", b] if not any(_in(Path(b), z) for z in own) else []
    return front, [*roots_own(home, list(map(Path, zones)), [*own, *(p for p, _ in (*_tools(home), *looked))]), *masks, *back]


def _targets(words: list[str]) -> list[str]:
    """The places that these options of bwrap put something on."""
    return [words[i + (1 if w == "--tmpfs" else 2)] for i, w in enumerate(words) if w in ("--tmpfs", "--bind", "--ro-bind", "--bind-try", "--ro-bind-try")]


@functools.lru_cache(maxsize=1)
def _has_modes() -> bool:
    """Whether this bwrap can give a new folder its mode. One before 0.5 stops at the option."""
    try:
        return "--perms" in subprocess.run([shutil.which("bwrap") or "bwrap", "--help"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _apart(front: list[str], covered: set[str], home: Path, own: list[Path]) -> tuple[list[str], list[str]]:
    """`front`, where a folder of settings in the home folder with a covered place in it is one of the sandbox's own, with the other
    entries in it one by one. And what makes these folders read-only at the end."""
    out, shut, shown, left = [], [], set(), [300]  # each mount takes a command a moment
    def show(p: Path, linked: bool = False) -> list[str]:
        if str(p) in covered:
            return []
        if linked and p.is_symlink():
            return ["--symlink", os.readlink(p), str(p)]
        if not any(c.startswith(f"{p}/") for c in covered) or not p.is_dir():
            return ["--ro-bind-try", str(p), str(p)]
        entries = [Path(e.path) for e in os.scandir(p) if e.path not in covered]
        if str(p / NEW_KEY) in covered:  # a folder with keys is never open as a whole: rather some public ones are missing
            entries = sorted(entries, key=lambda e: (e.suffix == ".pub", e.name))[:300]
        elif len(entries) > left[0] or (p / ".git").exists():  # git doesn't look for its folder across mounts
            return ["--ro-bind-try", str(p), str(p)]
        else:
            left[0] -= len(entries)
        words = [*(["--perms", f"{stat.S_IMODE(p.stat().st_mode) | 0o500:o}"] if _has_modes() else []), "--tmpfs", str(p)]
        shut.extend(("--remount-ro", str(p)))
        return words + [w for e in entries for w in tried(e, linked=True)]
    def tried(p: Path, linked: bool = False) -> list[str]:
        try:
            return show(p, linked)
        except OSError:  # gone, or not for this user
            return []
    options, i = [], 0
    while i < len(front):
        options.append(front[i:i + (2 if front[i] == "--tmpfs" else 3)])
        i += len(options[-1])
    start = options.index(["--tmpfs", str(home)]) if ["--tmpfs", str(home)] in options else 0  # before it, only /tmp and the like
    known = {Path(o[2]) for o in options[start:] if o[0] == "--ro-bind-try" and o[1] == o[2] and o[2].startswith(f"{home}/")}
    known = {p for p in known if p.relative_to(home).parts[0] not in (".npm", ".cache") and not any(_in(p, z) for z in own)}  # these are opened again later
    for n, o in enumerate(options):
        if n < start or o[0] != "--ro-bind-try" or (p := Path(o[2])) not in known:
            out += o
        elif p not in shown and not any(q in known for q in p.parents):
            out += tried(p)
            shown.add(p)
    return out, shut


def sets_up(p: Path, folders: list[Path], home: Path) -> bool:
    """`folders` hold the home folder, and p is hidden in it, a program of its own, or where a hidden link leads (~/.bashrc to
    ~/dotfiles/bashrc): what is written there runs or counts later, outside the sandbox, so an edit asks. Not in a project in there."""
    if not _in(p, home) or p == home or not any(_in(home, z) for z in folders) or any(_in(p, z) and z != home and _in(z, home) for z in folders):
        return False
    parts = p.relative_to(home).parts
    if parts[0].startswith(".") or ".git" in parts:
        return True
    links = (x for at in (".*", ".config/*", ".config/*/*", ".local/*", ".ssh/*") for x in home.glob(at) if x.is_symlink())
    programs = [home / "bin", home / "go/bin", *map(Path, filter(None, os.environ.get("PATH", "").split(os.pathsep)))]
    beside = (x.parent for x in programs if x.name == "bin")  # what the programs load, as in ~/miniconda3/lib
    return any(_in(p, at) for at in map(_real, (*links, *programs, *beside)) if _in(at, home) and at != home)


def _home_itself(home: Path, zones: list[Path]) -> list[str]:
    """bwrap's options for a home folder that is the project. Too much in there runs later (.bashrc, ~/tools/bin, a link's target), so
    a command that writes there asks. Writable are the projects in there that were picked too."""
    return ["--ro-bind", str(home), str(home), *(w for p in zones if _in(p, home) and p != home for w in ("--bind-try", str(p), str(p)))]


def _seen_at(p: Path, shown: list[tuple[Path, Path]], home: Path) -> list[Path]:
    """Where a command sees this file. A folder that is a link is a folder in there, so what is in it has two places. `shown`: each
    place that is open, and what it really is."""
    out = [] if _in(p, home) or any(_in(p, Path(b)) for b in (*_BASES, _TMP)) else [p]
    for s, real in shown:
        out += [s / p.relative_to(real)] if f"{p}/".startswith(f"{real}/") else []
    return list(dict.fromkeys(out))


def _cover(x: str, p: Path, home: Path, tmp: str, own: list[Path], zones: list[Path]) -> list[str]:
    """bwrap's options that put something empty over the private place x, which is at p."""
    if not p.is_dir():
        return ["--ro-bind", _empty(), str(p)]
    back = ["--tmpfs", str(p)]
    mine = [w for z in own if _in(z, p) for w in ("--bind" if z in zones else "--ro-bind", str(z), str(z))]
    if x == ".cache/mentat":
        back += [w for n in _OWN_TOOLS for w in ("--ro-bind-try", str(p / n), str(p / n))]
        back += [w for n in _OWN_SHARED for f in p.glob(n) for w in ("--bind-try", str(f), str(f))]
        return [*back, *(["--bind", tmp, tmp] if tmp and _in(Path(tmp), p) else []), *mine]
    # a mentat that a command starts, as in its own tests, has a cache that is gone afterwards
    back += [w for y in _READABLE if y.startswith(x + "/") for w in ("--ro-bind-try", str(home / y), str(home / y))]
    return [*back, *mine, "--remount-ro", str(p)]


def _small(p: Path) -> str:
    """The text of one of git's small files. A command can put a pipe or an endless device in its place."""
    with open(p, "rb", opener=lambda name, flags: os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))) as f:  # also when it changes right now
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError("not a file")
        return f.read(100_000).decode(errors="replace")


def _path_in(p: Path, before: str = "", ends: str = "\r\n") -> str:
    """The path in one of git's small files, as git itself reads it: every blank counts, but for line ends at the very end.
    ValueError for what git doesn't take, or what could mean another path to it than to Python."""
    text = _small(p).rstrip(ends)
    if not text.startswith(before) or not 0 < len(text) - len(before) < 4096 or "\0" in text or "\ufffd" in text:
        raise ValueError("not a path")
    return text[len(before):]


def leads_to(dotgit: Path) -> Path:
    """The folder that a .git file sends git to."""
    return (dotgit.parent / _path_in(dotgit, "gitdir: ")).resolve()


@functools.lru_cache(256)
def _worktree(config: str) -> str:
    """The folder that a submodule's settings name, as git reads them."""
    if "worktree" not in config.lower():
        return ""
    if len(config) >= 100_000:  # _small stopped there
        raise ValueError("too long")
    try:
        return subprocess.run(["git", "config", "--no-includes", "-f", "-", "core.worktree"], input=config, capture_output=True, text=True, timeout=5, cwd="/").stdout.removesuffix("\n")
    except subprocess.SubprocessError as e:
        raise ValueError("git gave no answer") from e


def git_folders(folder: Path, home: Path) -> list[Path]:
    """Where a worktree or a submodule keeps its git files: the main checkout's .git. Only when that place points back
    here, since a command can write any path into the .git file."""
    dotgit = folder / ".git"
    try:
        if not dotgit.is_file():
            return []
        at = leads_to(dotgit)
        if at.parent.name == "worktrees":
            back, repo = Path(_path_in(at / "gitdir", ends=" \t\r\n")), at.parent.parent
            back = (at / back).resolve()  # git can write it relative
            if (at / _path_in(at / "commondir")).resolve() != repo:
                return []
        else:
            w = _worktree(_small(at / "config"))
            back, repo = (at / w).resolve() / ".git" if w else at, at
    except (OSError, RuntimeError, ValueError):
        return []
    return [repo] if back == dotgit.resolve() and (repo / "HEAD").is_file() and not _private(repo, home) and not _in(home, repo) else []


def nested(zones: list[Path], home: Path) -> list[Path]:
    """The repositories in the folders, each mounted by itself: a command can't move one away and put another in its place.
    Not in a home folder that is the project: that one can't be written to anyway."""
    return [p for p in _places(zones) if p not in map(Path, zones) and (p / ".git").is_dir() and any(_in(p, z) and not _in(home, z) for z in map(Path, zones))]


def git_settings(zones: list[Path], repos: list[Path], home: Path | None = None) -> list[str]:
    """bwrap's options that keep git's hooks and settings as they are: git starts programs from both, also when mentat or
    the person runs it later, outside the sandbox."""
    out: list[str] = []
    places = _places(zones)
    for g in dict.fromkeys([*repos, *(p / ".git" for p in places)]):
        if not g.is_dir():
            out += ["--ro-bind-try", str(g), str(g)]  # a worktree's file, so it can't be swapped for a new repository
            continue
        out += ["--bind", str(g), str(g)]  # and nor can the folder: what is mounted can't be moved
        _own_folder(g)
        trees = _trees(g, zones)  # each has a .githooks of its own
        for at in [g, *_submodules(g)]:
            hooks = at / "hooks"
            if not hooks.is_dir() or not os.path.lexists(at / "config"):
                _alone()
            try:
                hooks.mkdir(exist_ok=True)  # so a command can't make one
            except OSError:
                pass
            if not os.path.lexists(at / "config"):  # nor this one. Git reads an empty one as none
                try:
                    (at / "config").touch()
                except OSError:
                    pass
            for p in (hooks, *_settings_in(at, [*places, *trees] if at == g else places), at / "config", at / "config.worktree",
                      *(f for n in ("config.worktree", "commondir", "gitdir") for f in at.glob(f"worktrees/*/{n}") if _in(f.parent.resolve(), at.resolve()))):
                if p.is_symlink():  # a link itself can't be held in place, only what it leads to in the project
                    p = p.resolve()
                    if not any(_in(p, z) for z in places):
                        continue
                out += ["--ro-bind-try", str(p), str(p)]
    for z in zones if home else ():  # the hooks of the repository that the project is a part of can be in the project
        out += [w for r in _repository(Path(z), home) if (r / ".git").is_dir() for p in _settings_in(r / ".git", [Path(z)], r) for w in ("--ro-bind-try", str(p), str(p))]
    return out


def gits_own(p: Path) -> bool:
    """A file of git itself, also in a git folder with another name, or one that would make a folder into one."""
    if {".git", "git~1"} & {x.lower() for x in p.parts}:  # some disks take .GIT for it, and Windows ones git~1
        return True
    def has(folder: Path, name: str) -> bool:
        return p.relative_to(folder).parts[0] == name or os.path.lexists(folder / name)
    return any(has(d, "HEAD") and (has(d, "commondir") or has(d, "objects") and has(d, "refs")) for d in p.parents)


def git_starts(p: Path) -> bool:
    """Whether git runs this file or reads it as settings: a hook in the project (.githooks), or a file that its settings
    include. Commands can't change these, so an edit asks."""
    for top in (d for d in p.parents if os.path.lexists(d / ".git")):
        git = next(iter(git_folders(top, Path.home())), top / ".git")
        if git.is_dir() and any(_in(p, x) for x in _settings_in(git, [top], top, make=False)):
            return True
    return False


def _trees(git: Path, zones: list[Path]) -> list[Path]:
    """This repository's worktrees in the zones."""
    out = []
    for f in git.glob("worktrees/*/gitdir"):
        try:
            top = (f.parent / _path_in(f, ends=" \t\r\n")).resolve().parent
        except (OSError, RuntimeError, ValueError):
            continue
        out += [top] if top.is_dir() and any(_in(top, Path(z)) for z in zones) else []
    return out


_MADE: set[Path] = set()  # empty files that hold a place while commands run


def _take_back() -> None:
    for p in [] if ROOM.left() else list(_MADE):
        _MADE.discard(p)
        with contextlib.suppress(OSError):
            if not p.is_symlink() and p.is_file() and not p.stat().st_size:
                p.unlink()


@functools.lru_cache(1)
def _everywhere(second: int) -> list[Path] | None:
    """What the person's settings for all repositories name: their files and an absolute folder of hooks. None: it depends on
    the repository. Asked once a second at most."""
    r = subprocess.run(["git", "config", "--show-origin", "--includes", "-z", "--list"], capture_output=True, text=True, timeout=5, cwd="/", env={**os.environ, "GIT_DIR": "/nope"})
    parts, out = r.stdout.split("\0"), []
    for origin, setting in zip(parts[::2], parts[1::2]):
        key, _, value = setting.partition("\n")
        hooks = [os.path.expanduser(value)] if key == "core.hookspath" and value else []
        if key.startswith("includeif.") or hooks and not os.path.isabs(hooks[0]):
            return None
        out += [_real(Path(x)) for x in (*hooks, origin.removeprefix("file:"))]
    return list(dict.fromkeys(out))


def _settings_in(git: Path, places: list[Path], top: Path | None = None, make: bool = True) -> list[Path]:
    """What git's settings name in the project: the folder of hooks (.githooks, made if it isn't there, as above), and
    files with more settings."""
    try:
        local = "".join(_small(f) for f in (git / "config", git / "config.worktree") if os.path.lexists(f)).lower()
        if len(local) < 100_000 and "hookspath" not in local and "include" not in local and (named := _everywhere(int(time.monotonic()))) is not None:
            if not any(_in(p, z) for p in named for z in places):
                return []  # the usual case, without a program for each repository
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        r = subprocess.run(["git", f"--git-dir={git}", "config", "--show-origin", "--includes", "-z", "--list"], capture_output=True, text=True, timeout=5, cwd=git)
        parts, found = r.stdout.split("\0"), []
        for origin, setting in zip(parts[::2], parts[1::2]):
            key, _, value = setting.partition("\n")
            files = [git / origin.removeprefix("file:")] if origin.startswith("file:") else []
            more = files[0].parent / os.path.expanduser(value) if files and value and re.fullmatch(r"include(if\..*)?\.path", key, re.S) else None
            if more and any(_in(_real(more), z) for z in places):  # git names no file that is empty or not there yet, and a command could fill it
                if make and not os.path.lexists(more) and more.parent.is_dir():
                    _alone()
                    more.touch()
                    _MADE.add(more)
                files.append(more)
            hooks = [(top or z) / os.path.expanduser(value) for z in places] if key == "core.hookspath" and value else []
            for p in (Path(os.path.normpath(x)).resolve() for x in (*files, *hooks)):
                if not any(_in(p, z) and p != z for z in places) or make and _in(git, p) or p in (git / "config", git / "config.worktree"):
                    continue
                if hooks:
                    p = p.parent if p.name == "_" and p.parent not in places else p  # husky's start the ones in the folder above
                if hooks and key == "core.hookspath" and make and p not in found and not p.is_file():
                    if not p.is_dir():
                        _alone()
                    p.mkdir(parents=True, exist_ok=True)
                found.append(p)
        return list(dict.fromkeys(found))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return []


def _places(zones: list[Path]) -> list[Path]:
    """The folders that can be a project of their own: each zone and the repositories directly in it."""
    from . import projects
    out = []
    for z in map(Path, zones):
        # A worktree inside keeps its .git file free, so it can be removed. settle() sees when it changes.
        out += [z, *(z / n for n in projects.inside(z) if not (z / n).is_symlink()), *(g.parent for g, text in _near([z]) if text is None and g.name == ".git")]
    return list(dict.fromkeys(out))


def _own_folder(git: Path) -> bool:
    """Take away a file that sends git to other hooks and settings than the ones that stay as they are. A repository's own
    .git never has one, only a worktree's folder does. Whether there was one."""
    at = [g for g in (git, *_submodules(git)) if os.path.lexists(g / "commondir")] if git.is_dir() and not git.is_symlink() else []
    for g in at:
        _away(g / "commondir")
    return bool(at)


class _Runs(Exception):
    """mentat is about to change something in a repository while a program that a command left still runs."""


def _alone() -> None:
    """Before each such change: that program could put a link in the place of a folder meanwhile, so it ends first."""
    if ROOM.left():
        raise _Runs


def _end() -> None:
    """End what commands left running, for a repository's sake: `settle` says so."""
    ROOM.ended = True
    ROOM.end()


def _surely(change):
    """What `change` returns. When a program still ran, it is ended and `change` starts over: it has changed nothing yet.
    The same when a folder is gone while mentat looks at it, for the second time."""
    for _ in range(2):
        try:
            return change()
        except _Runs:
            break
        except OSError:
            if not ROOM.left():
                raise
    _end()
    return change()


def _away(p: Path) -> None:
    """Out of git's way, also when a command took the right to change the folder. The content stays beside it."""
    _alone()
    try:
        p.parent.chmod(p.parent.stat().st_mode | 0o700)
        os.replace(p, p.with_name(f"{p.name}.off-{time.time_ns()}"))
    except OSError:
        pass


def repositories(zones: list[Path]) -> set[tuple[Path, str | None]]:
    """The repositories in the folders, to compare with after a command. With the number of each folder that stays as it is in
    the sandbox: a command can't change what is in it, but can move the folder above and put another one there."""
    return _surely(lambda: _repositories(zones))


def _repositories(zones: list[Path]) -> set[tuple[Path, str | None]]:
    found = _found(zones)
    near = _near(zones)
    places, marks = _places(zones), {(g, _state(g, zones)) for g, text in found - near if text is None}
    gits = {g for g, text in near if text is None}
    for g in {*gits, *(r for z in zones for r in git_folders(Path(z), Path.home()))}:
        marks |= {(g, f"git {_number(g)}"), *((t, f"tree {_number(t)}") for t in g.glob("worktrees/*") if t.is_dir() and not t.is_symlink())}
        for p in _settings_in(g, [*places, *_trees(g, zones)]):
            marks.add((p, f"settings {_number(p if p.is_dir() else p.parent)}"))
        marks |= {(p, "there") for p in _more(g)}
    return found | marks


def _more(git: Path) -> list[Path]:
    """The files with a worktree's own settings, the main one's too. One that isn't there yet can't be held as it is."""
    return [p for at in (git, *(t for t in git.glob("worktrees/*") if not t.is_symlink())) if os.path.lexists(p := at / "config.worktree")]


def _number(folder: Path) -> int:
    try:
        return folder.stat().st_ino
    except OSError:
        return 0


def _swapped(before: set, off: list[str]) -> list[Path]:
    """The repositories that aren't the ones from before the command, and other folders dealt with, named in `off`."""
    out = []
    for p, (kind, _, number) in ((p, text.partition(" ")) for p, text in before if text and re.fullmatch(r"(git|tree|settings) \d+", text)):
        link = next((x for x in (*reversed(p.parents), p) if x.is_symlink()), None)
        if link:  # there was none: these paths are without links
            _away(link)
            off.append("a link in the place of a folder")
        elif not _exists(p) or str(_number(p if p.is_dir() or kind != "settings" else p.parent)) == number:
            continue
        elif kind == "git":
            out.append(p)
        elif kind == "tree":
            off += _tree(p)
        elif not p.is_dir() or any(p.iterdir()):
            _away(p)
            off.append(f"{p.name}, which was replaced")
    for g in [p for p, text in before if text and text.startswith("git ") and p not in out]:
        off += [x for p in _more(g) if (p, "there") not in before for x in _own_settings(p)]
    return out


def _own_settings(more: Path) -> list[str]:
    if not more.is_symlink() and more.is_file() and more.stat().st_nlink == 1 and not _keys(more, more.parent):
        return []
    _away(more)
    return ["a worktree's settings"]


def _tree(at: Path) -> list[str]:
    """Turn off what leads a worktree away from the settings of its repository. What was turned off."""
    off = []
    try:
        away = (at / "commondir").is_symlink() or (at / _path_in(at / "commondir")).resolve() != at.parent.parent
    except (OSError, RuntimeError, ValueError):
        away = True
    if away:
        _away(at / "commondir")
        (at / "commondir").write_text("../..\n")
        off.append("a worktree's way to other settings")
    return off + (_own_settings(at / "config.worktree") if os.path.lexists(at / "config.worktree") else [])


def _near(zones: list[Path]) -> set[tuple[Path, str | None]]:
    """Each .git in the folders, directly below, and where git itself looks into one deeper: a submodule. And what it says
    when it isn't a folder, to compare with later, with where that leads: a link on the way can be changed alone."""
    found = set()
    for z in map(Path, zones):
        try:
            tops = [z, *(x for x in z.iterdir() if x.is_dir() and not x.is_symlink())]
            tops += [w for t in tops for w in _trees(t / ".git", [z])]
            found |= {(m, None) for t in tops for g in (t / ".git", *git_folders(t, Path.home())) if g.is_dir() and not g.is_symlink() for m in _submodules(g)}
            for g in (t / ".git" for t in dict.fromkeys([*tops, *_linked(tops)])):
                found |= _says(g)
        except OSError:
            if ROOM.left():  # it moved a folder at that moment: _surely looks again
                raise
    return found


def _says(g: Path) -> set[tuple[Path, str | None]]:
    if g.is_symlink():
        return {(g, os.readlink(g))}
    if g.is_dir():
        return {(g, None)}
    if not g.is_file():
        return set()
    try:
        to = str(leads_to(g))
    except (OSError, RuntimeError, ValueError):
        to = ""
    return {(g, f"{_small(g)}\0{to}")}


_SEEN: dict[str, tuple[tuple, list[str], bool, bool]] = {}


@contextlib.contextmanager
def _listable(d: str, st: os.stat_result) -> Iterator[str]:
    """git can work in a folder that can't be listed: such a one is opened for a moment."""
    if st.st_uid != os.getuid() or st.st_mode & 0o500 != 0o100:
        yield d
        return
    fd = os.open(d, os.O_PATH | os.O_NOFOLLOW | os.O_DIRECTORY)  # this very folder, whatever is put in its place
    at, mode = f"/proc/self/fd/{fd}", stat.S_IMODE(os.fstat(fd).st_mode)
    try:
        os.chmod(at, mode | 0o400)
        yield at
    finally:
        os.chmod(at, mode)
        os.close(fd)


def _walk(zone: Path) -> tuple[list[Path], list[Path]]:
    """The folders at any depth with a .git, and the ones that git takes for a git folder as they are. A folder is read
    again only when it changed, which its time shows: a command can't set that one."""
    tops, bare, todo = [], [], [str(zone)]
    while todo:
        d = todo.pop()
        try:
            st, now = os.lstat(d), time.time_ns()
            mark = (st.st_dev, st.st_ino, st.st_ctime_ns)
            if (known := _SEEN.get(d)) is None or known[0] != mark:
                with _listable(d, st) as at, os.scandir(at) as entries:
                    names = {e.name: e.is_dir(follow_symlinks=False) for e in entries}
                known = (mark, [n for n, folder in names.items() if folder and n != ".git"], ".git" in names,
                         "HEAD" in names and ("commondir" in names or {"objects", "refs"} <= names.keys()))
                if now - st.st_ctime_ns > 100_000_000:  # else it could change again within the same tick of the clock
                    _SEEN[d] = known
        except OSError:
            continue
        tops += [Path(d)] if known[2] else []
        bare += [Path(d)] if known[3] else []
        todo += [f"{d}/{n}" for n in known[1]]
    if len(_SEEN) > 500_000:
        _SEEN.clear()
    return tops, bare


def _found(zones: list[Path]) -> set[tuple[Path, str | None]]:
    """The same at any depth, and each folder that git takes for a git folder as it is."""
    found = _near(zones)
    known = {g for g, _ in found}
    for z in map(Path, zones):
        tops, bare = _walk(z)
        for g in [g for g in (*(t / ".git" for t in tops), *bare) if g not in known]:
            try:
                found |= {(g, None)} if g.name != ".git" else _says(g)
                found |= {(m, None) for m in _submodules(g)} if g.is_dir() and not g.is_symlink() else set()
            except OSError:
                continue
    return found


# What git starts in a folder of hooks, and husky's own two. Other files there can be the project's.
_HOOK = re.compile(r"(pre|post|p4)-[a-z-]+|(applypatch|prepare-commit|commit)-msg|update|proc-receive|reference-transaction|push-to-checkout|sendemail-validate|fsmonitor-watchman|h|husky\.sh")


def _state(git: Path, zones: list[Path]) -> str:
    """What git starts programs from here. A repository deeper down isn't held as it is during a command, since each takes
    the sandbox time and couldn't be deleted. What a command changed in one is turned off after it."""
    def look(p: Path) -> list | None:
        try:
            s = p.lstat()
            return [s.st_ino, s.st_ctime_ns, s.st_size]
        except OSError:
            return None
    def text(p: Path) -> list | None:  # not its time: tools write their hooks again as they were
        try:
            if p.is_symlink():
                return [os.readlink(p), None if p.is_dir() else text(links.real(p))]
            s = p.stat()
            return look(p) if not p.is_file() or s.st_size > 1_000_000 or len(names) > 1000 else [s.st_mode, hashlib.sha256(p.read_bytes()).hexdigest()]
        except (OSError, RuntimeError):
            return look(p)
    inside = lambda p: any(_in(p, Path(z)) for z in zones)
    names: dict[str, list | None] = {}
    try:
        config = _small(git / "config") if (git / "config").is_file() and not (git / "config").is_symlink() else ""
        named = _worktree(config) if git.name != ".git" else ""
        top = (git / named).resolve() if named else git.parent if git.name == ".git" else git
    except (OSError, RuntimeError, ValueError):
        config, top = "", git
    for p in dict.fromkeys([git / "hooks", *(p for t in (top, *_trees(git, zones)) for p in _settings_in(git, list(map(Path, zones)), t, make=False))]):
        for d in (p, p / "_"):  # husky's are one deeper
            if d.is_symlink() or d.is_file() or d.is_dir() and not os.access(d, os.R_OK):  # git can start one in a folder that can't be listed
                names[str(d)] = text(d)
            real = Path(os.path.realpath(d))
            for f in d.iterdir() if d.is_dir() and inside(real) and os.access(d, os.R_OK) else ():
                if (_in(real, git) or _HOOK.fullmatch(f.name)) and f.suffix != ".sample" and ".off-" not in f.name:
                    names[str(f)] = text(f)
    trees = {str(f): look(f) for n in ("commondir", "config.worktree") for f in git.glob(f"worktrees/*/{n}") if not (git / "worktrees").is_symlink()}
    own = {str(f): look(f) for f in (git / "commondir", git / "config.worktree", git / "config") if os.path.lexists(f)}
    return "state " + json.dumps([config, names, trees, own], sort_keys=True)


def _values(config: str) -> set[str]:
    """Each setting in this text that isn't plain, with its value."""
    r = subprocess.run(["git", "config", "--no-includes", "-f", "-", "-z", "--list"], input=config, capture_output=True, text=True, timeout=20, cwd="/")
    return {x for x in r.stdout.split("\0") if x and not _PLAIN.fullmatch(x.partition("\n")[0])} | ({"\0"} if r.returncode else set())


def _moved(state: str) -> str:
    """The same for a repository whose folder was only moved. "": its settings lead to other files from there."""
    config, *rest = json.loads(state[6:])
    return "" if re.search(r"include|hookspath|\.\./", config, re.I) else json.dumps([config, *(sorted(map(str, x.values())) for x in rest)])


def _undo(git: Path, state: str, zones: list[Path]) -> list[str]:
    """Turn off what a command changed in a repository deeper down. What was turned off."""
    if any(p.is_symlink() for z in zones if _in(git, Path(z)) for p in (git, *git.parents) if p != Path(z) and _in(p, Path(z))):
        return []  # behind a link is another one, which can be the person's
    if state == (after := _state(git, zones)):
        return []
    config, names, trees, own = json.loads(state[6:])
    config2, names2, trees2, own2 = json.loads(after[6:])
    more, at = git / "config.worktree", git / "config"
    other = own2.get(str(more)) != own.get(str(more)) and os.path.lexists(more)
    changed = own2.get(str(at)) != own.get(str(at)) and os.path.lexists(at) and (
        at.is_symlink() or not at.is_file() or at.stat().st_nlink > 1 or at.stat().st_size > 99_999 or not _values(config2) <= _values(config))
    if (names2 != names or trees2 != trees or other or changed or os.path.lexists(git / "commondir")) and ROOM.left():
        _end()  # what still runs could put a link in the place of a folder while mentat works in it
        return _undo(git, state, zones)
    off = ["a file that sends git to other settings"] if _own_folder(git) else []
    off += _own_settings(more) if other else []
    if changed:
        _away(at)
        at.write_text(config)
        off.append("its settings, which are as before")
    _, names2, trees2, _ = json.loads(_state(git, zones)[6:])  # with the settings from before: not what only the command calls a hook
    for f in [Path(f) for f, now in names2.items() if now != names.get(f)]:
        _away(f)
        off.append(f"the hook {f.name}")
    for t in {Path(f).parent for f in {*trees, *trees2} if trees.get(f) != trees2.get(f)}:
        off += _tree(t) if t.is_dir() and not t.is_symlink() else []
    return off


# What a new repository's settings may say. Any other one can start a program, or read more settings.
_PLAIN = re.compile(r"core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks|autocrlf|eol|sparsecheckout|sparsecheckoutcone)|index\.sparse|"
                    r"user\.(name|email)|remote\..*\.(url|fetch|promisor|partialclonefilter)|branch\..*\.(remote|merge|rebase)|lfs\.repositoryformatversion|"
                    r"extensions\.(objectformat|refstorage|partialclone)|submodule\.(.*\.(url|active)|active)", re.I | re.S)


# What `git init` writes, word for word: no need to start git for it.
_NEW = re.compile(r"\[core\]\n(\t(repositoryformatversion|filemode|bare|logallrefupdates) = (0|1|true|false)\n)*")


def _keys(config: Path, at: Path) -> list[str]:
    """The settings in this file that aren't plain."""
    if len(text := _small(config)) < 1000 and _NEW.fullmatch(text):  # _small stops reading at some length: more could follow
        return []
    def own_tree() -> bool:  # a submodule names its folder, and that one's .git names the submodule
        try:
            tree = (at / subprocess.run(["git", "config", "--no-includes", "-f", str(config), "core.worktree"], capture_output=True, text=True, timeout=20).stdout.removesuffix("\n")).resolve()
            return leads_to(tree / ".git") == at.resolve()
        except (OSError, RuntimeError, ValueError):
            return False
    r = subprocess.run(["git", "config", "--no-includes", "-f", str(config), "--name-only", "-z", "--list"], capture_output=True, text=True, timeout=20)
    return list(dict.fromkeys(k for k in r.stdout.split("\0") if k and not _PLAIN.fullmatch(k) and not (k == "core.worktree" and own_tree())))


def _plain(at: Path) -> list[str]:
    """Turn off the hooks and settings of a git folder that a command made. What was turned off."""
    off, hooks, config = [], at / "hooks", at / "config"
    if hooks.is_symlink():
        _away(hooks)
        off.append("its hooks")
    for h in list(hooks.iterdir()) if hooks.is_dir() else ():
        if h.suffix != ".sample" and ".off-" not in h.name:
            _away(h)
            off.append(f"the hook {h.name}")
    for p in (at / "config.worktree", *([config] if config.is_symlink() else [])):
        if os.path.lexists(p):
            _away(p)
            off.append("its settings")
    if config.is_file() and config.stat().st_nlink > 1:  # a second name for it stays open to commands
        text = config.read_bytes()
        _away(config)
        config.write_bytes(text)
    keys = _keys(config, at) if config.is_file() else []
    for key in keys:
        _alone()
        subprocess.run(["git", "config", "-f", str(config), "--unset-all", key], capture_output=True, timeout=5)
        off.append(key)
    if keys and config.is_file() and _keys(config, at):  # a lock file or a read-only folder kept them
        _away(config)
        off.append("its settings")
    return off


def settle(zones: list[Path], before: set) -> str:
    """After a command in the sandbox. What the person has to know, in a sentence or two."""
    from .envrc import WATCH
    return " ".join(x for x in (_settle_git(zones, before), WATCH.said()) if x)


def _settle_git(zones: list[Path], before: set) -> str:
    """A repository that it made keeps no hooks or settings that start programs, since mentat,
    an editor or the person runs git there next, outside the sandbox. What was turned off, in a sentence."""
    key = tuple(map(str, zones))
    before = ROOM.pending.get(key, before)  # a program that ran on can have made one since then
    from .holds import HOLDS
    earlier, room = [*HOLDS.mend(), *ROOM.found], ROOM.proc
    ROOM.found = []
    off = _surely(lambda: _settle(zones, before))
    ended = ROOM.proc is not room
    if off and ROOM.left():
        ended = True
        ROOM.end()
    if ended:  # what ran until now could have set it again
        off += _surely(lambda: _settle(zones, before))
    off = earlier + off
    if ROOM.left():
        ROOM.pending[key] = before
    else:
        ROOM.pending.pop(key, None)
    _untell(key)
    _take_back()
    mine, ROOM.ended = ROOM.ended, False
    changed, HOLDS.ended = HOLDS.ended, ""
    if changed and not off:
        return f"{changed}, so mentat ended what ran in the sandbox. Start it again if it is needed."
    said = mine or changed or ended and off  # without either, they ended for something else, such as text from outside that the chat read
    if not off:
        return ("mentat ended the programs that commands left running: one could have changed a repository while mentat looked after it. "
                "Start them again if they are needed.") if said else ""
    return ("mentat turned off what could start a program outside the sandbox, in a repository that this command made or changed: "
            + ", ".join(dict.fromkeys(off))[:300] + ". The person can set it again."
            + (" It also ended the programs that commands left running." if said else ""))


_PATIENCE = 5  # seconds that a program may go on making repositories while mentat looks at them


def _settle(zones: list[Path], before: set) -> list[str]:
    off: list[str] = []
    other = "a file that sends git to other settings"
    places = _places(zones)
    for g in (*(p / ".git" for p in places), *(g for p in places for g in git_folders(p, Path.home()))):
        off += [other] if _own_folder(g) else []
    for g, state in before:
        if state and state.startswith("state ") and g.is_dir() and not g.is_symlink():
            try:
                off += _undo(g, state, zones)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                _away(g)
                off.append("a .git that couldn't be read")
    moved = {_moved(state) for _, state in before if state and state.startswith("state ")} - {""}
    swapped, now, done, rounds, end = _swapped(before, off), _found(zones), set(), 0, time.monotonic() + _PATIENCE
    while new := {*swapped, *(g for g, _ in now - before)} - done:
        rounds += 1
        for g in sorted(new):
            if time.monotonic() > end and ROOM.left():  # a program that ran on may never stop making them, and each is work here
                _end()
            try:
                if rounds > 10:  # each showed only when the one above it was dealt with: not by chance
                    raise ValueError
                if g.is_dir() and not g.is_symlink():
                    if moved and g not in swapped and _moved(_state(g, zones)) in moved:
                        continue
                    off += [other] if _own_folder(g) else []
                    off += [x for at in (g, *_submodules(g)) for x in _plain(at)]
                    continue
                at = leads_to(g) if g.is_file() and not g.is_symlink() else g
                own = [r for r in (*(g for g, _ in now), *(x for p in places for x in git_folders(p, Path.home()))) if r.is_dir() and not r.is_symlink()]
                if any(_in(at, r / "worktrees") and (at / _path_in(at / "commondir")).resolve() == r.resolve() for r in own if (at / "commondir").is_file()):
                    off += _tree(at)  # a worktree, with the settings of a repository that is taken care of
                    continue
                if any(_in(at, r / "modules") or _in(at, r / "worktrees") and at.relative_to(r / "worktrees").parts[1:2] == ("modules",) for r in own):
                    off += [other] if _own_folder(at) else []
                    off += _plain(at)
                    continue
                _away(g)
                off.append("a .git that leads to another folder")
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                _away(g)
                off.append("a .git that couldn't be read")
        done |= new
        now = _found(zones)  # git can read a new repository only now, and list the ones in it
    return off


def _settle_rest() -> None:
    for key, before in list(ROOM.pending.items()):  # a program that ran on has ended: what did it leave?
        ROOM.found += _settle([Path(z) for z in key], before)
        ROOM.pending.pop(key, None)
        _untell(key)


# Each mentat of the person keeps a note for the folders that its commands work in, where commands can't see it. While it has the
# note's lock, another mentat's git in these folders goes the careful way too. A note without a lock is from a mentat that is gone.

def _notes() -> Path:
    return Path.home() / ".local/share/mentat/running"


def _around(at: Path) -> list[Path]:
    """This folder, and where git keeps the files of a worktree: another worktree has them too."""
    return [Path(os.path.realpath(at)), *(g.resolve() for g in git_folders(Path(at), Path.home()))]


def tell(zones: list[Path], before: set) -> None:
    """Right before a command starts in the sandbox. settle() takes it back."""
    import fcntl
    from .envrc import WATCH
    WATCH.hold(zones)
    key = tuple(map(str, zones))
    text = json.dumps([[str(p) for z in zones for p in _around(z)], key, [[str(p), state] for p, state in before]])
    with ROOM.lock, contextlib.suppress(OSError):
        if key not in ROOM.notes:
            _notes().mkdir(parents=True, exist_ok=True, mode=0o700)
            at = _notes() / f"{os.getpid()}-{secrets.token_hex(6)}.json"
            ROOM.notes[key] = (at, os.open(at, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600), set())
            fcntl.flock(ROOM.notes[key][1], fcntl.LOCK_EX)
        _, fd, users = ROOM.notes[key]
        first = not users and key not in ROOM.pending  # else what was there before the first of them counts
        users.add(threading.get_ident())  # a command stays in its thread
        if first:
            os.ftruncate(fd, 0)
            os.pwrite(fd, text.encode(errors="surrogateescape"), 0)


def _untell(key: tuple) -> None:
    with ROOM.lock:
        at, fd, users = ROOM.notes.get(key, (None, -1, set()))
        users.discard(threading.get_ident())
        if at and not users and key not in ROOM.pending:
            at.unlink(missing_ok=True)
            os.close(fd)
            del ROOM.notes[key]


def others(at: Path) -> list[set]:
    """What `repositories` said before the commands that other mentats run in or around this folder now. First it looks after what
    the commands of a mentat that is gone left there."""
    import fcntl
    out, here = [], _around(at)
    mine = {str(p) for p, *_ in list(ROOM.notes.values())}
    for note in glob.glob(str(_notes() / "*.json")):
        if note in mine:
            continue
        try:
            fd = os.open(note, os.O_RDWR | os.O_NOFOLLOW)
        except OSError:  # taken back
            continue
        with open(fd, encoding="utf-8", errors="surrogateescape") as f:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                runs = False
            except BlockingIOError:
                runs = True
            try:
                places, zones, before = json.load(f)
                before = {(Path(p), state) for p, state in before}
            except ValueError:  # it is being written
                out += [set()] if runs else []
                continue
            if not any(_in(x, p) or _in(p, x) for p in map(Path, places) for x in here):
                continue
            if runs:
                out.append(before)
            elif os.path.exists(note) and os.path.samestat(os.stat(note), os.fstat(fd)):  # else its mentat has just taken it back
                off = _surely(lambda zones=zones, before=before: _settle([Path(z) for z in zones], before))
                ROOM.found += [f"{x} (left by a mentat that has ended)" for x in off]
                os.unlink(note)
    return out


# With these, the commands below start no program, whatever the repository's settings say.
_QUIET = [w for s in ("core.fsmonitor=false", "core.hooksPath=/dev/null", "log.showSignature=false") for w in ("-c", s)]
_READS = {"rev-parse", "rev-list", "symbolic-ref", "merge-base", "cat-file", "remote", "config"}


def git_words(args: tuple, cwd: Path | str, scratch: Path | None = None) -> list[str]:
    """git as mentat runs it itself, outside the sandbox: with the repository's own settings, and `git status` and `git diff`
    don't look into a repository inside the project. While a program from the sandbox runs, it can change those settings at any
    moment. Then git runs in the sandbox too, where it can write to the
    project and `scratch`, or in a way that starts nothing."""
    at = Path(os.path.abspath(cwd))
    top = next((p for p in (at, *at.parents) if os.path.lexists(p / ".git")), at)
    for g in (top / ".git", *git_folders(top, Path.home())):
        _surely(lambda g=g: _own_folder(g))
    i = 0
    while args[i:i + 1] == ("-c",):
        i += 2
    name = args[i] if i < len(args) else ""
    words = [*args[:i + 1], *(["--ignore-submodules=dirty"] if name in ("status", "diff") else []), *args[i + 1:]]
    if not ROOM.busy() and not others(top):
        from .holds import HOLDS
        ROOM.found += HOLDS.mend() if ROOM.pending else []
        _settle_rest()
        return ["git", *words]
    own = next(iter(git_folders(top, Path.home())), top / ".git")
    quiet = ["env", "GIT_ALLOW_PROTOCOL=none", "GIT_NO_LAZY_FETCH=1", *([f"GIT_COMMON_DIR={own}", f"GIT_OBJECT_DIRECTORY={own / 'objects'}"] if own.is_dir() else []), "git", *_QUIET, *words]
    removes = name == "worktree" and args[i + 1:i + 2] in (("remove",), ("prune",), ("list",))
    if removes or name in _READS:
        return quiet
    from . import approvals
    places = [top, *([scratch] if scratch else []), *(Path(a).parent for a in args[i + 1:] if name == "worktree" and os.path.isabs(a) and os.path.isdir(os.path.dirname(a)))]
    plain = ["-c", "core.hooksPath=/dev/null"] if name == "switch" else []  # a hook that can't write outside would fail it
    return approvals.sandbox_argv(shlex.join(["git", "-c", "commit.gpgsign=false", *plain, *words]), places, at, apart=True) or quiet


_LISTED: dict[Path, tuple[tuple, list[str]]] = {}


def listed(at: Path, *words: str) -> subprocess.CompletedProcess:
    """`git ls-files` here. A command can have written this repository's settings: no way to fetch what is missing in it, which can start a program."""
    for more in (["--sparse"], []):  # git before 2.36 doesn't know the word, and says so with 129
        r = subprocess.run(["git", *_QUIET, "-C", str(at), "ls-files", *more, *words], capture_output=True, text=True, errors="replace", timeout=10,
                           env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none"})
        if r.returncode != 129:
            break
    return r


def _index(top: Path) -> tuple:
    """Changes with each change of git's list of files here, also when a command sets its time back. (): not known, or it has a second part."""
    try:
        git = top / ".git"
        git = git if git.is_dir() else leads_to(git)
        s = (git / "index").stat()
        return () if any(git.glob("sharedindex.*")) else (str(git), s.st_ino, s.st_ctime_ns, s.st_size)
    except FileNotFoundError:
        return ("none",) if git.is_dir() and not os.path.lexists(git / "index") else ()
    except (OSError, RuntimeError, ValueError):
        return ()


def _plainly_new(git: Path) -> bool:
    """A repository's own folder, which git is sure to use as it stands. For any other, git can read another list of files than _index looks for."""
    try:
        return (not os.environ.keys() & {"GIT_DIR", "GIT_INDEX_FILE"} and not any(p.is_symlink() for p in (git, git / "HEAD", git / "objects", git / "refs")) and not os.path.lexists(git / "commondir")
                and all((git / x).is_dir() and os.access(git / x, os.X_OK) for x in ("objects", "refs")) and re.fullmatch(r"ref: refs/heads/[\w./-]+\n", _small(git / "HEAD")) is not None)
    except (OSError, ValueError):
        return False


def _linked(tops: list[Path]) -> list[Path]:
    """The folders that these repositories list as another repository. `git status` looks into them."""
    out, todo = [], [t for t in tops if os.path.lexists(t / ".git")]
    while todo:
        top = todo.pop()
        now, (then, names) = _index(top), _LISTED.get(top, ((), []))
        if now == ("none",) and _plainly_new(top / ".git"):  # git would list nothing, and a command can leave thousands of these
            _LISTED.pop(top, None)
            names = []
        elif not now or now != then:
            try:
                r = listed(top, "-s", "-z")
            except (OSError, subprocess.SubprocessError):
                continue
            names = [x.partition("\t")[2] for x in r.stdout.split("\0") if x.startswith("160000 ")]
            if r.returncode == 0:
                _LISTED[top] = now, names
        new = [p for p in (top / n for n in names) if p not in out and os.path.lexists(p / ".git") and _in(p.resolve(), top.resolve())]
        out, todo = [*out, *new], [*todo, *new]
    return out


def _submodules(git: Path) -> list[Path]:
    """The git folders of a repository's submodules, also of those in its worktrees."""
    return [m for at in (git, *(() if (git / "worktrees").is_symlink() else git.glob("worktrees/*"))) if not at.is_symlink() for m in _modules(at / "modules")]


def _modules(folder: Path) -> list[Path]:
    """The git folders of submodules, whose names can have slashes."""
    out: list[Path] = []
    if folder.is_symlink():  # a command can point it at any folder
        return out
    for at, dirs, files in os.walk(folder):
        # Look on below it too: a command can put one above another, to hide it. logs and refs/remotes/origin have a HEAD as well
        git, names = Path(at), {*dirs, *files}
        if "HEAD" in names and ("commondir" in names and not _own_tree(git, out) or {"objects", "refs"} <= names):
            out.append(git)
    return out


def _own_tree(git: Path, modules: list[Path]) -> bool:
    """A worktree of one of these modules, which git reads the settings of."""
    top = git.parent.parent
    try:
        return git.parent.name == "worktrees" and top in modules and (git / _path_in(git / "commondir")).resolve() == top.resolve()
    except (OSError, RuntimeError, ValueError):
        return False


def gap() -> str:
    """Why this computer isn't safe enough for mentat, and what to update. "": Sietch was tried here and held."""
    if why := missing():
        return why
    if scope.others():
        return f"A command could reach your screen or other programs. Sietch needs Linux 6.12 or later with Landlock for that, and this is {os.uname().release.split('-')[0]}. {_update()}"
    return failing()


def _update() -> str:
    """How this computer gets the Linux that Sietch needs."""
    kernel = os.uname().release
    how = ("Switch on Linux's Landlock protection" if tuple(map(int, re.findall(r"\d+", kernel)[:2])) >= (6, 12) else
           "In Windows, run: wsl --update" if "microsoft" in kernel.lower() else
           "Run: sudo apt install linux-generic-hwe-24.04" if _ubuntu_2404(kernel) else "Update its kernel or the system")
    return f"{how}, then restart"


def failing() -> str:
    """Why a command that was tried here got out of Sietch or didn't start. "": it held."""
    try:
        if _holds():
            return ""
        from .release import SECURITY
        return f"Sietch doesn't hold on this computer: a test command read or changed something outside its folder. Update mentat and the system. If it stays, report it in private: {SECURITY}"
    except (OSError, subprocess.SubprocessError):
        return "Sietch's test command didn't start or didn't finish on this computer. Try again. If it stays, restart the computer"


def _ubuntu_2404(kernel: str) -> bool:
    """With a kernel for PCs (not a cloud's or a small board's): Ubuntu offers a newer one there."""
    with contextlib.suppress(OSError):
        about = platform.freedesktop_os_release()
        return (about.get("ID"), about.get("VERSION_ID")) == ("ubuntu", "24.04") and bool(re.fullmatch(r"6\.(8|11)\..*-generic", kernel))
    return False


def _holds() -> bool:
    """A real command in a made-up home folder with a made-up key: it sees neither the key nor a socket outside, and changes nothing."""
    from .approvals import sandbox_argv
    key = secrets.token_hex(8)
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as s:
        home = Path(tmp).resolve() / "home"
        proj, mine = home / "dev/proj", home / ".aws/credentials"
        proj.mkdir(parents=True), mine.parent.mkdir(), mine.write_text(key)
        s.bind(f"\0mentat-{key}"), s.listen()
        # it says the key turned round, or it would find itself
        call = f"import socket; socket.socket(socket.AF_UNIX).connect(chr(0) + 'mentat-' + '{key[::-1]}'[::-1]); print('open')"
        said = subprocess.run(sandbox_argv(f"touch ran; echo x > '{home}/out'; cat '{mine}' /proc/[0-9]*/root'{mine}'; python3 -c \"{call}\"", [proj], proj, home) or ["false"],
                              cwd=proj, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL).stdout
        if not (proj / "ran").exists():
            raise OSError("it didn't start")
        return not (home / "out").exists() and key not in said and not ("open" in said and (scope.known() or ROOM.cut()))


def stopped_working() -> bool:
    """The sandbox worked before in this mentat and is gone now: then a command asks, instead of running without it."""
    from . import approvals
    return any(approvals._BWRAP_OK.values()) and not approvals.sandbox_ready() or ROOM.failed and bool(ROOM.closed or ROOM.alone)


def stopped_why() -> str:
    """The same on the command's card."""
    return f"the sandbox {OLD[0].lower() + OLD[1:]}. {_update()}" if scope.open_bus() else "mentat's sandbox stopped working. To get it back, start mentat again"


OLD = "Needs Linux 6.12 or later: saved passwords are in reach"
PROFILE = "/etc/apparmor.d/bwrap-userns-restrict"  # as Ubuntu names it


def missing() -> str:
    """Why commands run without the sandbox, in a few words. "": they run in it."""
    from . import approvals
    if approvals.sandbox_ready() and not stopped_working():
        return ""
    if not sys.platform.startswith("linux"):
        return "Needs Linux or WSL"
    if scope.open_bus():
        return f"{OLD}. {_update()}"
    if stopped_working():
        return "It stopped: commands ask first. To get it back, start mentat again"
    if not shutil.which("bwrap"):
        return "To turn it on, run: mentat sietch on"
    return "Ubuntu blocks bubblewrap here. To allow it, run: mentat sietch on" if blocked() else "This system doesn't let bubblewrap start" + (
        ", since it is a container. Use a virtual machine instead" if any(map(os.path.exists, ("/.dockerenv", "/run/.containerenv"))) else
        ". User namespaces may be off: ask whoever looks after this computer")


def blocked() -> bool:
    """Ubuntu lets only programs with an AppArmor profile make a sandbox, and 24.04 has none for bubblewrap. 26.04 has it."""
    try:
        return Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns").read_text().strip() == "1" and Path("/etc/apparmor.d").is_dir() and not Path(PROFILE).exists()
    except OSError:
        return False


def _empty() -> str:
    """An empty file to put in the place of a hidden one, where no command can write. /dev/null isn't readable there."""
    try:
        f = Path.home() / ".cache" / "mentat" / "empty"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("")
        return str(f)
    except (OSError, RuntimeError):
        return "/dev/null"


def opened(ui, command: str, cwd: Path, yes: bool = False) -> list[Path]:
    """The folders outside the project that this command may read: opened by the person, or named in its words. The words count
    in Hands-off and with the person's `yes` to them. A command from a list has none outside, whatever its text looks like."""
    from . import approvals
    acc = getattr(ui, "access", None)
    if acc is None:
        return []
    return [*acc.read_folders(), *acc.folders, *acc.session_ok,
            *(named(command, cwd, acc.home, acc.is_secret) if yes or getattr(ui, "hands_off", None) or approvals._remembered_exact(ui, command) else [])]


def note(out: str, home: Path | None = None, project: Path | None = None) -> str:
    """For a failed command: the hidden file that it missed, so the model doesn't take it for gone."""
    home = (home or Path.home()).resolve()
    if re.search(r"docker\.sock|docker daemon|Docker Desktop is", out):
        return "\nnote: scripts here can't reach Docker. Run the docker command by itself, so the person can allow it."
    if _NO_SIGNIN.search(out):
        from . import signin
        return f"\nnote: {signin.why()}"
    if "could not write config file" in out or "could not lock config file" in out:
        return ("\nnote: git's settings and hooks can't change from here, because git starts programs from them. A commit or a push "
                "doesn't need it: `git push origin HEAD:<branch>`. Else tell the person what to set.")
    if "gpg failed to sign the data" in out:
        return "\nnote: gpg asks for the passphrase in a window of its own here, once, and got none. Tell the person, who can answer it or make this commit."
    if re.search(r"/worktrees/[^\n]*(Device or resource busy|Read-only file system)", out):
        return "\nnote: a git worktree can't be removed from here. Leave it, and tell the person that `git worktree remove` is left to do."
    closed = {p.name: x for p in (_links(project, real=False) if project else ()) if _hidden_at(x := _real(p), home) and _exists(x) and x not in _NEEDS.get(project, ())}
    for line in out.splitlines()[-200:]:
        if closed and _GONE.search(line) and (name := next((w for w in re.findall(r"[^\s'\":,()\[\]/]+", line) if w in closed), "")):
            to = closed[name]
            return f"\nnote: {name[:80]} leads to {'~/' + str(to.relative_to(home)) if _in(to, home) else to}"[:300] + ", outside the project, so scripts here don't see it. Ask the person before you name that path in a command."
        for w in re.findall(r"/[^\s'\":,()\[\]]+", line) if _GONE.search(line) else ():
            p = Path(w)
            p = p if _exists(p) else p.parent  # a new file in a hidden folder
            if ".." not in p.parts and p != home and not (project and any(_in(p, d) and _in(project, d) for d in (project, *_other_homes(home)))) and str(p) not in (*_BASES, "/tmp") and (_hidden_at(p, home) or _in(p, _TMP)) and _exists(p):
                if any(_in(p, big) for big in _TOO_BIG):
                    return f"\nnote: {str(p)[:80]} is in a folder too big to check for passwords. Name a smaller folder or the file in the command itself."
                shown = "~/" + str(p.relative_to(home)) if _in(p, home) else str(p)
                return f"\nnote: {shown[:80]} exists, but scripts here only see the project." + (
                    " It is private." if _private(p, home) or _services(p) else " It may hold a sign-in, so it stays hidden. Tell the person if this needs it." if unlisted(p, home) else " Give the path in the command itself to use it.")
    if os.getuid() == 0 and re.search(r"(bwrap|unshare|newuidmap|podman).*(Operation not permitted|Permission denied)", out):
        return "\nnote: mentat runs as root here, so commands can't make a sandbox or container of their own."
    if _NO_ACCOUNT.search(out):
        return ("\nnote: scripts here have no sign-in for cloud tools, package registries or other services. Tell the person which command needs it, "
                "so they can run it in a terminal.")
    drop, clean = _signin_vars()
    if missing := next((k for k in drop if k in os.environ and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", out)), ""):
        return f"\nnote: {missing} is set on this computer, but commands here don't get it, since it can hold a key. Tell the person if this needs it."
    if clean and _NO_PASSWORD.search(out):
        return f"\nnote: commands here get {', '.join(list(clean)[:3])} without the name and password in it. Tell the person if this needs them."
    return ""


def misses_account(command: str, out: str) -> str:
    """The one tool that a failed command runs, when it missed the person's sign-in, or "". With anything else in the command,
    a yes would run that outside the sandbox too: then only the note says so."""
    from .approvals import _FILTERS, split_chain
    end, tools = "\n".join(out.splitlines()[-30:]), set()
    if not _NO_ACCOUNT.search(end) and not _TURNED_AWAY.search(end):
        return ""
    for part in split_chain(command.strip()) or [command.strip()]:
        words = re.sub(r"^(\w+=[^\s$`\"']*\s+)+", "", part).split()
        name = words[0].rsplit("/", 1)[-1] if words else ""
        if name != "cd" and name not in _FILTERS:
            tools.add(name if name in _CLOUD_TOOLS or name in _PACKAGE_TOOLS and words[1:2] and words[1] in _PACKAGE_STEPS else "")
    return tools.pop() if len(tools) == 1 else ""


def kept_from(ui, failed: bool) -> list[str]:
    """After every command, also one that was stopped: the sites it didn't get to, for the lines under the answer."""
    names = ROOM.net.gate.since() if ROOM.net else []
    if names and failed and not ROOM.alone:  # trusting one opens nothing in a chat that has read text from outside
        blocked_sites.add(ui, [x.removesuffix(":443") for x in names])
    return names


def network(ui, out: str, failed: bool) -> str:
    """After a command: the sites that it didn't get to. The person hears of each once a chat, the model when the command failed."""
    told = ui.__dict__.setdefault("sietch_told", set())
    net = ROOM.net  # another thread can close it meanwhile
    if not net:
        if switches.on("NETGATE") and ROOM.failed and not ROOM.closed and "open" not in told:
            told.add("open")
            ui.info("Sietch can't limit the network here, so commands can reach any site.")
        return ""
    lines, new = [], net.gate.news(told)
    for at in new:
        name = at.removesuffix(":443")
        try:
            sites.check(name)
            why = ("it is not a trusted site. Only the person can trust it, under your answer or in Settings under Security" if not ROOM.alone else
                   f"this chat has read something from outside ({ROOM.alone}), so its commands only reach package servers and this computer")
        except ValueError as e:
            why = str(e)
        lines.append(f"\nnote: commands here can't reach {name}: {why}.")
    if new:
        ui.info("Blocked: " + ", ".join(x.removesuffix(":443") for x in new[:3]) + (f" and {len(new) - 3} more" if len(new) > 3 else ""))
    if failed and not lines and _NO_WAY.search(out):
        if "way" not in told:
            told.add("way")
            ui.info("A program couldn't reach another computer: only web requests to trusted sites and package servers leave the sandbox. For a host in your ~/.ssh/config, mentat has its own SSH: ask it to use that.")
        lines.append("\nnote: programs here reach other computers only through the proxy in HTTPS_PROXY, and only trusted sites and package servers. "
                     "This one doesn't use it: ssh, dig and databases on other computers don't work here. Tell the person if the task needs one.")
    return "".join(lines[:5]) if failed else ""


# The room's first program. Ignoring SIGCHLD clears away ended programs whose parent is gone; without it they stay
# listed, and a script that waits for one to end waits forever. sh can't pass that on to cat.
_FIRST = "import os, signal; signal.signal(signal.SIGCHLD, signal.SIG_IGN); os.write(1, b'ready\\n'); os.environ['PATH'] = '/usr/bin:/bin:/run/current-system/sw/bin'; os.execlp('cat', 'cat')"


class _Room:
    """The list of programs that this mentat's commands share, so a server from one command is there for the next."""

    def __init__(self) -> None:
        self.lock, self.proc, self.pid, self.failed, self.up = threading.Lock(), None, 0, False, False
        self.pending: dict[tuple, set] = {}  # the repositories there were before a command whose programs ran on
        self.notes: dict[tuple, tuple[Path, int, set]] = {}  # for the person's other mentats: the file, its lock, the threads that use it
        self.found: list[str] = []  # turned off since, not said yet
        self.ended = False  # programs were ended, not said yet
        self.net, self.closed = None, False  # roomnet.RoomNet, when the room has no network of its own; whether it ever had one
        self.alone = ""  # what the chat has read from outside: from then on its commands have no network, and no trusted sites
        self.sites: dict[str, object] = {}  # project folder -> its trusted sites; what programs of one room reach is all of them

    def cut(self) -> bool:
        """Whether commands go without a network of their own."""
        return bool(self.alone) or switches.on("NETGATE")

    def set_alone(self, read: str) -> bool:
        """The chat has read this from outside ("": another chat, which hasn't). A program from before could still send something
        for it, so all of them end. Whether one did."""
        with self.lock:
            if bool(read) != bool(self.alone):
                ran, self.closed, self.alone = self.left(), self.closed and switches.on("NETGATE"), read  # before what runs ends: its note reads it
                self.close()
            else:
                ran = False
            self.alone = read
            return ran

    def let(self, sites: tuple[str, ...]) -> None:
        """The `host:port`s that the command running now may reach too: the person's yes on its card."""
        if net := self.net:
            net.gate.open(sites)

    def enter(self) -> list[str]:
        """The words before bwrap that put a command in the room. []: it can't be made here."""
        with self.lock:
            if self.failed:
                return []
            if self.proc is None or self.proc.poll() is not None:
                self.close()  # what is left of an ended one
                try:
                    self._open()
                except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                    self.close()
                    self.failed = True
                    return []
            if self.net:
                try:
                    self.net.sync()
                except (OSError, ValueError, subprocess.SubprocessError):
                    pass  # a server of this computer may not answer yet
            return [self.nsenter, "-t", str(self.pid), "-U", "-m", "-p", *(["-n"] if self.net else []), "--preserve-credentials", "--"]

    def _open(self) -> None:
        self.nsenter = shutil.which("nsenter") or ""
        if not self.nsenter:
            raise OSError("no nsenter")
        drop, clean = _signin_vars()
        env = {k: v for k, v in {**os.environ, **clean}.items() if k not in drop}
        cut = self.cut()
        r, w = os.pipe()
        try:
            # When this mentat ends, nobody holds cat's input: it ends too and, as the room's first program, takes the rest along.
            # Not --die-with-parent: that means the thread.
            self.proc = subprocess.Popen(
                [shutil.which("bwrap") or "bwrap", "--dev-bind", "/", "/", "--proc", "/proc", "--unshare-user", "--unshare-pid", *(["--unshare-net"] if cut else []),
                 "--as-pid-1", "--info-fd", str(w), "--", sys.executable, "-ISc", _FIRST],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, pass_fds=(w,), start_new_session=True,
                env=env)
        finally:
            os.close(w)
        with os.fdopen(r) as info:
            ready = self.proc.stdout.readline()
            self.pid = json.loads(info.read())["child-pid"]
        if ready.strip() != b"ready":
            raise OSError("the sandbox didn't start")
        test = subprocess.run([self.nsenter, "-t", str(self.pid), "-U", "-m", "-p", "--preserve-credentials", "--", shutil.which("bwrap") or "bwrap",
                               "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--", "/bin/true"], env=env, capture_output=True, timeout=10)
        if test.returncode:
            raise OSError("bwrap doesn't run in it")
        if cut:
            from .roomnet import RoomNet
            self.closed, self.net = True, RoomNet([*without_signins(), self.nsenter, "-t", str(self.pid), "-U", "-n", "--preserve-credentials", "--"], self.pid, lambda: None if self.alone else [s for f in list(self.sites.values()) for s in f()])
        self.up = True

    def left(self) -> bool:
        """Whether a program that a command left behind still runs: the room's first program took it over."""
        try:
            return self.proc is not None and self.proc.poll() is None and bool(Path(f"/proc/{self.pid}/task/{self.pid}/children").read_text().strip())
        except OSError:
            return True  # not to be seen here

    def busy(self) -> bool:
        """Whether anything runs in the room, also a command that hasn't ended."""
        if self.proc is None or self.proc.poll() is not None:
            return False
        if self.left():
            return True
        try:
            room = os.readlink(f"/proc/{self.pid}/ns/pid")
            pids = [p for p in os.listdir("/proc") if p.isdigit() and int(p) != self.pid]
        except OSError:
            return True
        for p in pids:
            try:
                if os.readlink(f"/proc/{p}/ns/pid") == room:
                    return True
            except OSError:
                pass
        return False

    def end(self) -> None:
        first = self.proc
        if self.up and first is not None:  # at once: the lock can be held while a command starts
            with contextlib.suppress(OSError, ValueError):
                first.stdin.close()
        with self.lock:
            self.close()

    def close(self) -> None:
        self.up = False
        if self.net:
            self.net.close()
            self.net = None
        if self.proc is not None:
            for f in (self.proc.stdin, self.proc.stdout):
                if f:
                    f.close()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None


ROOM = _Room()


@atexit.register
def _leave() -> None:
    ROOM.close()
    with contextlib.suppress(OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        _settle_rest()
        for at, *_ in ROOM.notes.values():
            at.unlink(missing_ok=True)
