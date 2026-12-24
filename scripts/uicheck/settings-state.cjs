// The Settings page's values for the headless panel (serve.py): the extension's own rows and defaults, with example models.
//   node settings-state.cjs REPO '{"allowCommands": ["git"]}'      prints the "state" message
const Module = require("module");
const path = require("path");
const [root, set] = [process.argv[2], JSON.parse(process.argv[3] || "{}")];
const props = require(path.join(root, "vscode-extension/package.json")).contributes.configuration.properties;
const fallback = (k) => (props["mentat." + k] || {}).default;
const vscode = { workspace: { getConfiguration: () => ({
  get: (k, d) => (k in set ? set[k] : fallback(k) ?? d),
  inspect: (k) => ({ defaultValue: fallback(k), globalValue: set[k] }),
}) } };
const load = Module._load;
Module._load = (name, ...rest) => (name === "vscode" ? vscode : load(name, ...rest));
const { Settings } = require(path.join(root, "vscode-extension/settings/panel.js"));
const page = new Settings(() => {});
page.models = ["qwen3.8:27b-q3", "gemma4:12b"];
page.ollama = { known: true, running: true, loaded: ["qwen3.8:27b-q3"] };
process.stdout.write(JSON.stringify(page.state()));
