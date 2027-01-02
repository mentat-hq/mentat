// Before a query of a saved analysis goes to a database: which server, the whole query, and who signs in there. Only a click on its button says yes
// (src/mentat/analysispage.py, _form). The names and the query come from the file, which may be a stranger's: they are only ever text here.
import { createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import { run } from "./analyses";
import type { Analysis, Sign, Yes } from "./analyses";
import { FileIcon } from "./fileicons";
import type { FileIconName } from "./fileicons";

const LINE = 19;  // px, as in analysis.css
const SLIP = 300;  // ms after which a click is meant for what stands here now
const Fact = (p: { icon: FileIconName; says: string }): JSX.Element => <span><FileIcon name={p.icon} /><bdi>{p.says}</bdi></span>;

export function SignIn(p: { of: Analysis; its: Sign }): JSX.Element {
  const { of, its } = untrack(() => ({ of: p.of, its: p.its })), since = performance.now();
  const [open, setOpen] = createSignal(true), [key, setKey] = createSignal(Boolean(its.key_file)), [user, setUser] = createSignal(its.user), [file, setFile] = createSignal(its.key_file), [more, setMore] = createSignal(0);
  const can = (): boolean => !its.signs || !key() || Boolean(user().trim() && file().trim());
  let query: HTMLDivElement | undefined;
  const below = (): void => { setMore(query?.clientHeight ? Math.floor((query.scrollHeight - query.clientHeight - query.scrollTop) / LINE) : 0); flush(); };
  onSettled(() => { const size = new ResizeObserver(below); if (query) size.observe(query); return () => size.disconnect(); });
  const yes = (e: MouseEvent): void => {
    if (!e.isTrusted || e.detail > 1 || performance.now() - since < SLIP) return;
    const way: Partial<Yes> = !its.signs ? {} : key() ? { way: "key", user: user().trim(), key_file: file().trim() } : { way: "person" };
    void run(of, [], true, { database: its.database, mark: its.mark, ...way });
  };
  const Way = (w: { on: boolean; name: string; icon: FileIconName }): JSX.Element => <button type="button" class="fv-btn" aria-pressed={key() === w.on ? "true" : "false"} aria-label={w.name} data-tip={w.name} onClick={() => { setKey(w.on); flush(); }}><FileIcon name={w.icon} /></button>;
  const Typed = (t: { name: string; value: string; put: (v: string) => void }): JSX.Element => <input type="text" spellcheck="false" autocomplete="off" aria-label={t.name} placeholder={t.name} value={t.value} onInput={(e) => { t.put(e.currentTarget.value); flush(); }} />;
  return <section class="an-sign" aria-label={`Sign in to ${its.server}`}>
    <div class="an-to"><h2><bdi>{its.server}</bdi></h2><button type="button" class="fv-btn" aria-pressed={open() ? "true" : "false"} aria-label="The query" data-tip="The query" onClick={() => { setOpen((was) => !was); flush(); below(); }}><FileIcon name="find" /></button></div>
    <p class="an-facts"><Fact icon="table" says={its.holds} /><Fact icon="whole" says={its.file} /><Fact icon="eye" says="read only" /><Show when={its.commands}><Fact icon="terminal" says="commands too" /></Show></p>
    <div class={["an-query", { shut: !open() }]} ref={(el) => { query = el; }} tabindex="0" role="group" aria-label="The query" onScroll={below}><For each={its.sql}>{(one) => <><Show when={one.name}><b>{one.name}</b></Show><For each={one.lines}>{(line) => <pre>{line}</pre>}</For></>}</For>
      <Show when={more()}><button type="button" class="an-more" onClick={() => { if (query) query.scrollTop = query.scrollHeight; }}><FileIcon name="fold" />{more()} more {more() === 1 ? "line" : "lines"}</button></Show></div>
    <div class="an-way"><Show when={its.signs} fallback={<span class="an-who"><FileIcon name={its.key_file ? "key" : "person"} />{its.user}</span>}>
      <span class="fv-turn" role="group" aria-label="How to sign in"><Way on={false} name="In the browser" icon="person" /><Way on={true} name="With a key file" icon="key" /></span>
      <Show when={key()} fallback={<span>{its.user}</span>}><Typed name="User" value={user()} put={setUser} /><Typed name="Key file" value={file()} put={setFile} /></Show></Show></div>
    <Show when={its.why}><p class="an-bad" role="alert"><FileIcon name="warn" /><span>{its.why}</span></p></Show>
    <div class="an-way"><button type="button" class="yn" aria-label="Cancel" data-tip="Cancel" onClick={() => of.set({ sign: undefined, yes: [] })}><FileIcon name="close" /></button>
      <button type="button" class="yn yes" disabled={!can()} onClick={yes}><FileIcon name={its.signs ? "enter" : "run"} /><span class="yn-word">{its.signs ? "Sign in" : "Run"}</span></button></div>
  </section>;
}
