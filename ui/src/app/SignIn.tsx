// Before a query of a saved analysis goes to a database: which server, the whole query, and who signs in there. Only a click on its button says yes
// (src/mentat/analysispage.py, _form). The same before a script beside the analysis runs for the first time (_script). The names and the query come from the file, which may be a stranger's: they are only ever text here.
import { createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { run } from "./analyses";
import type { Analysis, Script, Sign, Yes } from "./analyses";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";

const LINE = 19;  // px, as in analysis.css
const SLIP = 300;  // ms after which a click is meant for what stands here now
const Fact = (p: { icon: FileIconName; says: string }): JSX.Element => <span><FileIcon name={p.icon} /><bdi>{p.says}</bdi></span>;

/** A click on a button that stood there long enough to be read, not one meant for what was there before, or a page's own. */
const meant = (e: MouseEvent, since: number): boolean => e.isTrusted && e.detail <= 1 && performance.now() - since >= SLIP;

/** What the person says yes to, line by line, and how much of it is below. */
function Lines(p: { name: string; of: Sign["sql"]; open: boolean }): JSX.Element {
  const [more, setMore] = createSignal(0);
  let box: HTMLDivElement | undefined;
  const below = (): void => { setMore(box?.clientHeight ? Math.floor((box.scrollHeight - box.clientHeight - box.scrollTop) / LINE) : 0); flush(); };
  onSettled(() => { const size = new ResizeObserver(below); if (box) size.observe(box); return () => size.disconnect(); });
  return <div class={["an-query", { shut: !p.open }]} ref={(el) => { box = el; }} tabindex="0" role="group" aria-label={p.name} onScroll={below}><For each={p.of}>{(one) => <><Show when={one.name}><b>{one.name}</b></Show><For each={one.lines}>{(line) => <pre>{line}</pre>}</For></>}</For>
    <Show when={more()}><button type="button" class="an-more" onClick={() => { if (box) box.scrollTop = box.scrollHeight; }}><FileIcon name="fold" />{more()} more {more() === 1 ? "line" : "lines"}</button></Show></div>;
}

/** The script is one click away. No key says yes, since Enter in an input above runs the analysis. */
export function RunScript(p: { of: Analysis; its: Script }): JSX.Element {
  const { of, its } = untrack(() => ({ of: p.of, its: p.its })), since = performance.now(), [open, setOpen] = createSignal(false);
  return <section class="an-sign an-script" aria-label={`Run ${its.name}?`}>
    <div class="an-to"><h2><bdi>{its.name}</bdi></h2><button type="button" class="fv-btn" aria-pressed={open() ? "true" : "false"} aria-label="The script" data-tip="The script" onClick={() => { setOpen((was) => !was); flush(); }}><FileIcon name="find" /></button></div>
    <p class="an-facts"><Fact icon="eye" says={its.reads.join(", ") || "no files"} /><Fact icon="offline" says="no internet" /></p>
    <div class="an-way"><button type="button" class="yn" aria-label="Don't run it" data-tip="Don't run it" onClick={() => of.set({ script: undefined, yes: [] })}><FileIcon name="close" /></button>
      <button type="button" class="yn yes" onClick={(e) => { if (meant(e, since)) void run(of, [], true, { database: its.name, mark: its.mark }); }}><FileIcon name="run" /><span class="yn-word">Run script</span></button></div>
    <Lines name="The script" of={its.code} open={open()} />
  </section>;
}

export function SignIn(p: { of: Analysis; its: Sign }): JSX.Element {
  const { of, its } = untrack(() => ({ of: p.of, its: p.its })), since = performance.now();
  const [open, setOpen] = createSignal(true), [key, setKey] = createSignal(Boolean(its.key_file)), [user, setUser] = createSignal(its.user), [file, setFile] = createSignal(its.key_file);
  const can = (): boolean => !its.signs || !key() || Boolean(user().trim() && file().trim());
  const yes = (e: MouseEvent): void => {
    if (!meant(e, since)) return;
    const way: Partial<Yes> = !its.signs ? {} : key() ? { way: "key", user: user().trim(), key_file: file().trim() } : { way: "person" };
    void run(of, [], true, { database: its.database, mark: its.mark, ...way });
  };
  const Way = (w: { on: boolean; name: string; icon: FileIconName }): JSX.Element => <button type="button" class="fv-btn" aria-pressed={key() === w.on ? "true" : "false"} aria-label={w.name} data-tip={w.name} onClick={() => { setKey(w.on); flush(); }}><FileIcon name={w.icon} /></button>;
  const Typed = (t: { name: string; value: string; put: (v: string) => void }): JSX.Element => <input type="text" spellcheck="false" autocomplete="off" aria-label={t.name} placeholder={t.name} value={t.value} onInput={(e) => { t.put(e.currentTarget.value); flush(); }} />;
  return <section class="an-sign" aria-label={`Sign in to ${its.server}`}>
    <div class="an-to"><h2><bdi>{its.server}</bdi></h2><button type="button" class="fv-btn" aria-pressed={open() ? "true" : "false"} aria-label="The query" data-tip="The query" onClick={() => { setOpen((was) => !was); flush(); }}><FileIcon name="find" /></button></div>
    <p class="an-facts"><Fact icon="table" says={its.holds} /><Fact icon="whole" says={its.file} /><Fact icon="eye" says="read only" /><Show when={its.commands}><Fact icon="terminal" says="commands too" /></Show></p>
    <Lines name="The query" of={its.sql} open={open()} />
    <div class="an-way"><Show when={its.signs} fallback={<span class="an-who"><FileIcon name={its.key_file ? "key" : "person"} />{its.user}</span>}>
      <span class="fv-turn" role="group" aria-label="How to sign in"><Way on={false} name="In the browser" icon="person" /><Way on={true} name="With a key file" icon="key" /></span>
      <Show when={key()} fallback={<span>{its.user}</span>}><Typed name="User" value={user()} put={setUser} /><Typed name="Key file" value={file()} put={setFile} /></Show></Show></div>
    <Show when={its.why}><p class="an-bad" role="alert"><FileIcon name="warn" /><span>{its.why}</span></p></Show>
    <div class="an-way"><button type="button" class="yn" aria-label="Cancel" data-tip="Cancel" onClick={() => of.set({ sign: undefined, yes: [] })}><FileIcon name="close" /></button>
      <button type="button" class="yn yes" disabled={!can()} onClick={yes}><FileIcon name={its.signs ? "enter" : "run"} /><span class="yn-word">{its.signs ? "Sign in" : "Run"}</span></button></div>
  </section>;
}
