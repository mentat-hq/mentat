// The door between the page's own parts (this folder), the panel (../panel) and mentat behind them. The panel posts the same
// messages as in VS Code; page/host.js offers each one here first. What a part takes with local() never reaches mentat.
// Only this file uses "as": it is where untyped messages come in.
export interface Msg { type: string; [field: string]: unknown }
type On = (m: Msg) => void;
type Take = (m: Msg) => void | boolean;

const api = acquireVsCodeApi();
const locals = new Map<string, Take[]>(), heard = new Map<string, On[]>();
const waiting = new Map<string, (m: Msg) => void>();
const load = Date.now().toString(36);  // an answer to a question from before a reload fits none of the new ones
let ids = 0;

window.mentatPage = { take(m) {
  return (locals.get((m as Msg).type) ?? []).some((on) => on(m as Msg) !== false);
} };
/** Takes over a message that the panel meant for VS Code. false from on: not this one, it goes to
 *  the taker before it, then to mentat: the last to ask comes first. */
export function local(type: string, on: Take): void { locals.set(type, [on, ...(locals.get(type) ?? [])]); }

/** To mentat (webhost.py), as the panel's own messages go. */
export function post(m: Msg): void { api.postMessage(m); }
/** A piece of a dropped file, past the messages. `word` says of what (webdrop.py). false: mentat didn't take it. */
export const piece = (word: string, data: ArrayBuffer): Promise<boolean> => window.mentatPiece(word, data);
/** As post, and gives back the answer: the message with the same id. Its `why` says in one sentence what went wrong. */
export function ask<T extends object>(m: Msg): Promise<T & { why?: string }> {
  const id = `p-${load}-${++ids}`;  // a card's id is never like this
  return new Promise((done) => { waiting.set(id, (got) => done(got as unknown as T & { why?: string })); post({ ...m, id }); });
}
/** To the panel, as if mentat had said it. The parts here hear it too. */
export function tell(m: Msg): void { window.dispatchEvent(new MessageEvent("message", { data: m })); }
/** Every message of this type from mentat, answers to ask() aside. The panel gets them as well. */
export function hear(type: string, on: On): void { heard.set(type, [...(heard.get(type) ?? []), on]); }

window.addEventListener("message", ({ data }: MessageEvent<unknown>) => {
  const m = data as Msg | null;
  if (typeof m?.type !== "string") return;
  const answer = typeof m.id === "string" ? waiting.get(m.id) : undefined;
  if (answer) { waiting.delete(m.id as string); answer(m); return; }
  for (const on of heard.get(m.type) ?? []) on(m);
});

const loading = new Map<string, Promise<void>>();
/** page/<name>.min.js, once. Its tag carries the mark that the page's policy asks for. */
export function packed(name: "editor" | "term"): Promise<void> {
  const now = loading.get(name) ?? new Promise<void>((done) => {
    const tag = document.createElement("script");
    tag.nonce = document.querySelector<HTMLScriptElement>("script[nonce]")?.nonce ?? "";
    tag.src = `/media/${name}.min.js`;
    tag.onload = () => done();
    tag.onerror = () => { loading.delete(name); tag.remove(); done(); };
    document.head.append(tag);
  });
  loading.set(name, now);
  return now;
}
