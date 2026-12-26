// How a check starts mentat's own page, for page.mjs (the page's security checks) and run.mjs --page (the UI recipes):
// a home of the check's own with the project trusted, and the environment that points mentat at the fake model.
import fs from "node:fs";
import path from "node:path";
import { engineEnv, homeEnv } from "./engine_env.mjs";

const HERE = path.dirname(new URL(import.meta.url).pathname);
// What the recipes run on. standin.py is `mentat web` plus answers that webhost.py doesn't give yet: change this to
// ["-m", "mentat", "web"] once it does. page.mjs always runs `mentat web` itself.
export const PAGE_SERVER = [path.join(HERE, "standin.py")];
export const MENTAT_WEB = ["-m", "mentat", "web"];
export const ADDRESS = /http:\S+#\S+/;  // as `mentat web --no-open` prints it

export const python = (root) => (fs.existsSync(path.join(root, ".venv", "bin", "python")) ? path.join(root, ".venv", "bin", "python") : "python3");

// Writes the home that mentat starts in and gives back its environment. real: this machine's llama.cpp, not the fake model.
export function pageHome(root, home, project, settings, modelUrl, real = false) {
  const env = { ...homeEnv(home, real), PYTHONPATH: path.join(root, "src"), ...(real ? {} : { MENTAT_NO_GPU_PROBE: "1" }), MENTAT_HW: "full",
    ...engineEnv(root, modelUrl, real) };
  const config = path.join(home, ".config", "mentat");
  fs.mkdirSync(config, { recursive: true });
  fs.writeFileSync(path.join(config, "access.json"), JSON.stringify({ trusted_folders: [fs.realpathSync(project)] }));
  fs.writeFileSync(path.join(config, "settings.json"), JSON.stringify(settings));
  return env;
}

// Only two pages of one computer fit on mentat's ports (6767, 7676), so recipes side by side take any free port. Only the
// port is changed, in the check's own process: web.py still lets in this account, this start's name and the key, and
// nobody else. views: a folder with Solid's development build of views.js, which warns where the shipped one is silent.
const ANY_PORT = `
import os, runpy, sys
from mentat import web, webhost
door, files_of, views = web.Door, webhost.page_and_files, os.environ.get("MENTAT_UICHECK_VIEWS")
web.Door = lambda *a: door(*a, ports=(0,) * 4)
def with_views():
    page, files = files_of()
    with open(os.path.join(views, "views.js"), "rb") as f:
        files["views.js"] = f.read()
    return page, files
if views:
    webhost.page_and_files = with_views
sys.argv = sys.argv[1:]
if sys.argv[0] == "-m":
    del sys.argv[0]
    runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
else:
    runpy.run_path(sys.argv[0], run_name="__main__")
`;

// The arguments for python(root): PAGE_SERVER on a port of its own.
export const anyPort = (project) => ["-c", ANY_PORT, ...PAGE_SERVER, "--no-open", "--dir", project];
