// mentat's shortcuts, one table for the whole page. Where mentat does the same as VS Code, it has VS Code's key: `code` is
// the name of that action there. Keys inside the file editor are in editor/editor.ts.
export interface Key {
  act: string;
  keys: string;  // as VS Code writes them; ctrl is Cmd on a Mac
  code: string;
  ctrl?: true;  // Ctrl on a Mac too
  box?: true;  // only while the message box has the keyboard: elsewhere the key means something else
}
export const KEYS: readonly Key[] = [
  { act: "find", keys: "ctrl+p", code: "workbench.action.quickOpen" },
  { act: "files", keys: "ctrl+shift+e", code: "workbench.view.explorer" },
  { act: "changes", keys: "ctrl+shift+g", code: "workbench.view.scm" },
  { act: "settings", keys: "ctrl+,", code: "workbench.action.openSettings" },
  { act: "new", keys: "ctrl+l", code: "workbench.action.chat.newChat", box: true },
  { act: "box", keys: "ctrl+alt+i", code: "workbench.action.chat.open" },
  { act: "mode", keys: "ctrl+.", code: "workbench.action.chat.openModePicker", box: true },
  { act: "models", keys: "ctrl+alt+.", code: "workbench.action.chat.openModelPicker", box: true },
  { act: "stop", keys: "ctrl+escape", code: "workbench.action.chat.cancel" },
  { act: "last", keys: "ctrl+alt+up", code: "workbench.action.chat.previousUserPrompt" },
  { act: "next", keys: "ctrl+alt+down", code: "workbench.action.chat.nextUserPrompt" },
  { act: "close", keys: "ctrl+w", code: "workbench.action.closeActiveEditor" },  // a browser tab keeps this one for itself
  { act: "tab-last", keys: "ctrl+pageup", code: "workbench.action.previousEditor" },
  { act: "tab-next", keys: "ctrl+pagedown", code: "workbench.action.nextEditor" },
  { act: "tab-used", keys: "ctrl+tab", code: "workbench.action.quickOpenPreviousRecentlyUsedEditorInGroup" },
  { act: "tab-back", keys: "ctrl+shift+t", code: "workbench.action.reopenClosedEditor" },
  ...Array.from({ length: 9 }, (_, i): Key => ({ act: `tab-${i + 1}`, keys: `alt+${i + 1}`, code: `workbench.action.openEditorAtIndex${i + 1}` })),
  { act: "column", keys: "ctrl+alt+b", code: "workbench.action.toggleAuxiliaryBar" },
  { act: "terminal", keys: "ctrl+`", code: "workbench.action.terminal.toggleTerminal", ctrl: true },
  { act: "part", keys: "f6", code: "workbench.action.focusNextPart" },
];

interface Press { key: string; code: string; keyCode: number; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean; getModifierState(name: string): boolean }

/** What a key is called in the table. The letter itself doesn't do: a Russian or Hebrew keyboard types others, a French one
 *  types & and é where 1 and 2 are, a Mac with Option types ¡. The browser's keyCode has the layout worked in, as in VS Code. */
function names(e: Pick<Press, "key" | "code" | "keyCode">): string[] {
  if (e.code === "Backquote") return [e.key, "`"];  // by its place, left of the 1: elsewhere it is ^ or ² and often dead
  const typed = e.key.toLowerCase().replace(/^arrow/, ""), n = e.keyCode;
  const known = n === 188 ? "," : n === 190 ? "." : (n >= 65 && n <= 90) || (n >= 48 && n <= 57) ? String.fromCharCode(n).toLowerCase() : "";
  if (known || /^[ -~]$/.test(typed)) return [typed, known];
  return [typed, e.code.toLowerCase().replace(/^(key|digit)/, "").replace("period", ".").replace("comma", ",")];  // where it stands, as for the Turkish ı
}
/** Whether this is the key of a letter, on any keyboard. */
export const isKey = (e: Pick<Press, "key" | "code" | "keyCode">, letter: string): boolean => names(e).includes(letter);

/** The action of a key press. */
export function actOf(e: Press, box: boolean, mac: boolean): string {
  if (e.getModifierState("AltGraph")) return "";  // with it people type letters, and Windows calls that Ctrl+Alt
  const called = names(e);
  return KEYS.find((k) => {
    const parts = k.keys.split("+"), key = parts.at(-1) ?? "", [main, other] = mac && !k.ctrl ? [e.metaKey, e.ctrlKey] : [e.ctrlKey, e.metaKey];
    return !other && called.includes(key) && (box || !k.box)
      && main === parts.includes("ctrl") && e.altKey === parts.includes("alt") && e.shiftKey === parts.includes("shift");
  })?.act ?? "";
}

/** For a key's inset (Keycap.tsx): "Ctrl Shift E". */
export const capOf = (act: string, mac: boolean): string => {
  const k = KEYS.find((x) => x.act === act);
  return (k?.keys ?? "").split("+").map((p) => (p === "ctrl" && mac && !k?.ctrl ? "Cmd" : p.charAt(0).toUpperCase() + p.slice(1))).join(" ");
};

/** For a tip: "All files (Ctrl+Shift+E)". */
export function withKey(tip: string, act: string, mac: boolean): string {
  const k = KEYS.find((x) => x.act === act);
  if (!k) return tip;
  const parts = k.keys.split("+").map((p) => p.charAt(0).toUpperCase() + p.slice(1));
  const signs: Record<string, string> = { Ctrl: k.ctrl ? "⌃" : "⌘", Alt: "⌥", Shift: "⇧" };
  return `${tip} (${mac ? parts.map((p) => signs[p] ?? p).join("") : parts.join("+")})`;
}
