// The question before a typed gh command changes something on GitHub (src/mentat/ghcard.py). Framed is what goes out, the rest
// are mentat's own words. A long text has pages, and there is no yes before the last one was on screen.
import { createSignal, flush, For, onSettled, Show } from "solid-js";
import { Icon } from "./dialogIcons";
import { keySays, YesNo } from "./YesNo";

interface Chip { sign: string; kind: string; text: string }
/** say: the question; in a list is the name of a branch. of: GitHub's title of it. */
export interface GhCard { id: string; say: (string | string[])[]; red: boolean; of?: string; title?: string | null; old?: string; body?: string | null; chips?: Chip[]; commits?: string; checks?: string; state?: string }
const MOST = 18;  // lines of a page

export const isGhCard = (m: object): m is GhCard => "id" in m && typeof m.id === "string" && "say" in m && Array.isArray(m.say);

export function GhBox(p: { o: GhCard; done: (v: true | null) => void }) {
  const o = p.o, LINE = o.chips?.length ? 22 : 18, sign: Record<string, string> = { good: "tick", bad: "close", open: "history" };
  const [page, setPage] = createSignal(0), [pages, setPages] = createSignal(1), [read, setRead] = createSignal(false);
  let box: HTMLElement | undefined, text: HTMLElement | undefined, all: HTMLElement | undefined, since = performance.now(), last = 0, high = 0;
  const go = (to: number) => {
    const at = Math.max(0, Math.min(to, last));
    setPage(at); flush();
    if (text) text.scrollTop = at * text.clientHeight;
    if (at === last && !read()) { since = performance.now(); setRead(true); flush(); }
    if (document.activeElement === document.body) box?.focus();  // the arrow that was pressed is off now
  };
  const fit = () => {
    if (box && text && all) {
      text.style.height = all.style.height = "";
      const labels = [...all.querySelectorAll<HTMLElement>(".gh-chips > span")];
      for (const l of labels) l.style.marginTop = "";
      const room = Math.floor((window.innerHeight - box.offsetTop - 8 - (box.offsetHeight - text.offsetHeight)) / LINE), each = Math.max(3, Math.min(MOST, room)), tall = each * LINE;
      for (const l of labels) {  // one of two lines starts on the next page rather than stand on both
        const top = l.getBoundingClientRect().top - all.getBoundingClientRect().top, edge = Math.ceil((top + 1) / tall) * tall;
        if (top + l.offsetHeight > edge + 1 && l.offsetHeight <= tall) l.style.marginTop = `${edge - top}px`;
      }
      const rows = Math.ceil(text.scrollHeight / LINE);
      text.style.height = `${Math.min(rows, each) * LINE}px`;
      all.style.height = `${Math.ceil(rows / each) * Math.min(rows, each) * LINE}px`;  // the last page is as high as the others
      last = Math.ceil(rows / each) - 1;
      setPages(last + 1); flush();
    }
    const was = high;
    high = text?.clientHeight ?? 0;
    go(high === was ? page() : 0);  // other lines stand on each page now
  };
  onSettled(() => { queueMicrotask(fit); window.addEventListener("resize", fit); return () => window.removeEventListener("resize", fit); });
  const key = (e: KeyboardEvent) => {
    const by = e.key === "ArrowDown" || e.key === "PageDown" ? 1 : e.key === "ArrowUp" || e.key === "PageUp" ? -1 : 0;
    if (by) { e.preventDefault(); if (!e.repeat) go(page() + by); }
    else if (keySays(e, box, since)) p.done(true);
  };
  return <div class="dl-box dl-ask dl-gh" role="alertdialog" aria-modal="true" aria-label="GitHub" aria-describedby="dlText" tabindex="-1" autofocus ref={(el) => { box = el; }} onKeyDown={key}>
    <p id="dlText"><For each={o.say}>{(s) => <>{typeof s === "string" ? s : <code>{s[0]}</code>}</>}</For></p>
    <Show when={o.of}><div class="gh-of">“{o.of}”</div></Show>
    <Show when={o.commits}><div class="gh-facts"><span><Icon name="commit" />{o.commits}</span><Show when={o.checks}><span class={o.state}><Icon name={sign[o.state ?? ""] ?? "close"} />{o.checks}</span></Show></div></Show>
    <Show when={o.title || o.body || o.chips?.length}><div class="gh-out"><Icon name="send" />
      <Show when={o.title}><div><Show when={o.old}><del>{o.old}</del>{"\n"}</Show>{o.title}</div></Show>
      <Show when={o.body || o.chips?.length}><div class={["gh-text", { chips: !!o.chips?.length }]}><div ref={(el) => { text = el; }}><div ref={(el) => { all = el; }}>{o.body}<Show when={o.chips?.length}><div class={["gh-chips", { under: !!o.body }]}><For each={o.chips}>{(c) => <span aria-label={`${c.sign} ${c.kind} ${c.text}`}>
        <Show when={c.sign}><Icon name={c.sign} /></Show><Show when={!c.sign || c.kind !== "label"}><Icon name={c.kind === "label" ? "label" : c.kind === "reviewer" ? "eye" : "person"} /></Show>{c.text}</span>}</For></div></Show></div></div></div></Show>
    </div></Show>
    <div class="dl-foot"><div class="gh-page"><Show when={pages() > 1}>
      <button class="dl-ib" data-tip="Page up" aria-label="Page up" disabled={!page()} onClick={() => go(page() - 1)}><Icon name="up" /></button>
      <button class="dl-ib" data-tip="Page down" aria-label="Page down" disabled={page() === pages() - 1} onClick={() => go(page() + 1)}><Icon name="down" /></button>
      <span role="status">{page() + 1} of {pages()}</span></Show></div>
      <YesNo yes="Send to GitHub" danger={o.red} disabled={!read()} answer={(yes) => p.done(yes || null)} /></div>
  </div>;
}
