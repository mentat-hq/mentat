// The language of a file, by its name: colours, brackets, indenting, and the words that the language itself offers.
import { StreamLanguage } from "@codemirror/language";
import type { LanguageSupport, StreamParser } from "@codemirror/language";
import { css } from "@codemirror/lang-css";
import { html } from "@codemirror/lang-html";
import { javascript } from "@codemirror/lang-javascript";
import { json } from "@codemirror/lang-json";
import { markdown } from "@codemirror/lang-markdown";
import { python } from "@codemirror/lang-python";
import { sql } from "@codemirror/lang-sql";
import { yaml } from "@codemirror/lang-yaml";
import { c, cpp, csharp, java, kotlin, scala } from "@codemirror/legacy-modes/mode/clike";
import { dockerFile } from "@codemirror/legacy-modes/mode/dockerfile";
import { go } from "@codemirror/legacy-modes/mode/go";
import { powerShell } from "@codemirror/legacy-modes/mode/powershell";
import { properties } from "@codemirror/legacy-modes/mode/properties";
import { ruby } from "@codemirror/legacy-modes/mode/ruby";
import { rust } from "@codemirror/legacy-modes/mode/rust";
import { shell } from "@codemirror/legacy-modes/mode/shell";
import { swift } from "@codemirror/legacy-modes/mode/swift";
import { toml } from "@codemirror/legacy-modes/mode/toml";
import { xml } from "@codemirror/legacy-modes/mode/xml";

type Lang = LanguageSupport | StreamLanguage<unknown>;
const old = <T>(parser: StreamParser<T>) => (): StreamLanguage<unknown> => StreamLanguage.define<unknown>(parser);

const BY_END = new Map<string, () => Lang>();
for (const [ends, its] of [
  ["py pyi pyw", () => python()],
  ["js mjs cjs jsx", () => javascript({ jsx: true })], ["ts mts cts", () => javascript({ typescript: true })], ["tsx", () => javascript({ jsx: true, typescript: true })],
  ["json jsonc jsonl json5 ipynb", () => json()], ["html htm vue svelte", () => html()], ["css scss less", () => css()], ["md markdown mdx", () => markdown()],
  ["sql ddl", () => sql()], ["yaml yml", () => yaml()], ["toml", old(toml)], ["ini cfg conf editorconfig gitconfig properties", old(properties)],
  ["sh bash zsh fish bashrc zshrc profile", old(shell)], ["ps1 psm1", old(powerShell)], ["dockerfile containerfile", old(dockerFile)], ["xml svg xaml csproj", old(xml)],
  ["c h", old(c)], ["cc cpp cxx hpp hh ino", old(cpp)], ["cs", old(csharp)], ["java", old(java)], ["kt kts", old(kotlin)], ["scala", old(scala)],
  ["go", old(go)], ["rs", old(rust)], ["rb rake gemfile", old(ruby)], ["swift", old(swift)],
] satisfies [string, () => Lang][]) for (const e of ends.split(" ")) BY_END.set(e, its);

export function languageOf(path: string): Lang | undefined {
  const parts = (path.split(/[\\/]/).pop() ?? "").toLowerCase().split(".");
  return (BY_END.get(parts.at(-1) ?? "") ?? BY_END.get(parts[0] ?? ""))?.();  // the second for Dockerfile and its like
}
