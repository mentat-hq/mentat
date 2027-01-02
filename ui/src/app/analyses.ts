// The open analyses (NAME.mentat): what each holds, what is typed in its boxes, its last run and the one that goes on. mentat reads and computes them
// (src/mentat/analysispage.py). They stay while their tab is open, so a run goes on behind another tab.
import { createSignal, flush, untrack } from "solid-js";
import type { Its } from "../chart/view";
import { clock } from "../shared/format";
import { picksOf, words } from "./asking";
import type { Col, Filter } from "./asking";
import { notice } from "./Dialogs";
import { ask, hear, post } from "./host";
import { valuesOf } from "./listed";

export interface Input { name: string; ask: string; type: string; value: string; choices: readonly string[] }
export interface Page { title: string; rows: readonly (readonly string[])[] }
/** forms: what goes to each of its databases. open: questions without an answer, so it can't run. missing: a data file that isn't there. stamp: another one means that a file changed. */
export interface Holds { name: string; pages: readonly Page[]; charts: Readonly<Record<string, string>>; left_out: readonly string[]; open: readonly string[]; missing: string; inputs: readonly Input[]; stamp: string; forms: readonly Sign[] }
/** text: a kind that only the terminal draws. */
export type Drawn = Its & { text?: string };
/** titles: of the charts, with the inputs filled in. empty: for each list, where it can be told, the values that no row has. filters: those it ran with. */
interface Ran { charts: Readonly<Record<string, Drawn>>; wrong: Readonly<Record<string, string>>; titles: Readonly<Record<string, string>>; values: Readonly<Record<string, string>>; empty?: Readonly<Record<string, readonly string[]>>; said: readonly string[]; from: string; rows: number | null; read: number; filters: readonly Filter[] }
/** What goes to a database once the person says yes. mark: of this query. holds: the database's own name. signs: nobody is signed in there yet, or not any more. whole: the word that makes mentat read a query whole and filter here. commands: those of mentat use the sign-in too. */
export interface Sign { database: string; mark: string; server: string; holds: string; file: string; sql: readonly { name: string; lines: readonly string[]; table: string; whole: string; columns: readonly Col[] }[]; commands: boolean; signs: boolean; user: string; key_file: string; why: string }
/** A script that the person never said yes to. code: as it would run, a notebook by its cells. mark: of this text. */
export interface Script { name: string; reads: readonly string[]; mark: string; code: readonly { name: string; lines: readonly string[] }[] }
/** mark: of the form that was clicked. way: to sign in, person (in the browser) or key. */
export interface Yes { database: string; mark: string; way?: "person" | "key"; user?: string; key_file?: string }
/** far: how far the run is. since: when it began. late: it takes long enough to show. asked: the person pressed Run. waits: its data is only read on Run. sign, script: it needs a yes first (SignIn.tsx). yes: those given so far, for a file that reads several databases. filters: the rows wanted of its queries. asks: the person opened the page with them (QueryPage.tsx). at: what that page shows, an input or a column. */
export interface State { holds?: Holds; typed: Readonly<Record<string, string>>; ran?: Ran; busy: boolean; asked: boolean; late: boolean; since: number; far: { big: string; line: string }; waits: boolean; why: string; first: string; sign?: Sign | undefined; script?: Script | undefined; yes?: readonly Yes[]; filters: readonly Filter[]; asks: boolean; at: string }
/** seen: since when the query stands there, 0 if it doesn't. */
export interface Analysis { path: string; seen: number; looked: boolean; now: () => State; set: (part: Partial<State>) => void; turn: number }

const all = new Map<string, Analysis>();  // by the path of its tab
const [names, setNames] = createSignal<ReadonlyMap<string, string>>(new Map());
/** What its tab is called, once it was opened. */
export const analysisName = (tab: string): string => names().get(tab) ?? "";
/** path: as mentat names the file. */
export function analysisOf(tab: string, path: string): Analysis {
  const old = all.get(tab);
  if (old) return old;
  const [now, put] = createSignal<State>({ typed: {}, filters: [], asks: false, at: "", busy: false, asked: false, late: false, since: 0, far: { big: "", line: "" }, waits: false, why: "", first: "" });
  const a: Analysis = { path, now, turn: 0, seen: 0, looked: false, set: (part) => { put((was) => ({ ...was, ...part })); flush(); } };
  all.set(tab, a);
  return a;
}
/** Their tabs are gone: so are they, and their runs. */
export function onlyOpen(tabs: readonly string[]): void {
  for (const [tab, a] of all) if (!tabs.includes(tab)) { stop(a); a.turn++; say(""); all.delete(tab); }
  if ([...untrack(names).keys()].some((t) => !all.has(t))) { setNames((was) => new Map([...was].filter(([t]) => all.has(t)))); flush(); }
}

/** The filters that still mean the same: their query is the one that it was, and has that column. */
const fit = (all: readonly Filter[], forms: readonly Sign[], old: readonly Sign[] = forms): Filter[] => {
  const of = (some: readonly Sign[], table: string): Sign["sql"][number] | undefined => some.flatMap((d) => d.sql).find((q) => q.table === table);
  return all.filter((f) => { const q = of(forms, f.table); return q && q.lines.join("\n") === of(old, f.table)?.lines.join("\n") && (!q.columns.length || q.columns.some((c) => c.as === f.as && c.name === f.name && c.kind === f.kind)); });
};
/** Reads what the file holds, again when it may have changed. fails: it is no analysis that mentat can read. */
export async function openIt(tab: string, a: Analysis, fails: (why: string) => void): Promise<void> {
  if (untrack(a.now).busy) return;
  const mine = ++a.turn, got = await ask<Partial<Holds>>({ type: "analysis_open", path: a.path });
  if (mine !== a.turn) return;
  if (got.why || !got.pages) { a.set({ holds: undefined, ran: undefined }); fails(got.why ?? "This analysis couldn't be read."); return; }
  const was = untrack(a.now), name = got.name ?? "", inputs = got.inputs ?? [], forms = got.forms ?? [];
  if (was.holds?.stamp === got.stamp) { if (was.holds && JSON.stringify(was.holds.forms) !== JSON.stringify(forms)) a.set({ holds: { ...was.holds, forms } }); return; }  // a run saw more of its columns
  // what the person typed stays, where the file still asks for it
  const typed = Object.fromEntries(inputs.map((i) => { const old = was.holds?.inputs.find((x) => x.name === i.name), had = was.typed[i.name]; return [i.name, old && old.type === i.type && had !== undefined && had !== old.value ? had : i.value]; }));
  setNames((m) => new Map([...m, [tab, name]]));
  a.set({ holds: { name, pages: got.pages, charts: got.charts ?? {}, left_out: got.left_out ?? [], open: got.open ?? [], missing: got.missing ?? "", inputs, stamp: got.stamp ?? "", forms }, filters: fit(was.filters, forms, was.holds?.forms), typed, ran: undefined, waits: Boolean(was.sign || was.script), why: "" });  // a question from Run stays: mentat asks anew if its text isn't the one that runs
}

/** Only the last one about a run stays. */
const say = (text: string): void => notice({ notice: "analysis", text, level: "warn", gone: !text });
/** The inputs that aren't as the file has them. */
const given = (s: State): Record<string, string> => Object.fromEntries((s.holds?.inputs ?? []).filter((i) => s.typed[i.name] !== i.value).map((i) => [i.name, s.typed[i.name] ?? ""]));
export const LIST = "list";  // of an input, no message
export const isList = (i: Input): boolean => i.type === LIST;
/** How many values a list may have (LISTED in src/mentat/erg/inputs.py). */
export const MOST = 100_000;
/** "L0102 and 36 more" */
export const brief = (list: string): string => { const [first = "", ...more] = valuesOf(list); return first + (more.length ? ` and ${more.length.toLocaleString("en")} more` : ""); };
/** A list is too long to run. */
export const tooLong = (s: State): boolean => (s.holds?.inputs ?? []).some((i) => isList(i) && valuesOf(s.typed[i.name] ?? "").length > MOST) || s.filters.some((f) => f.values.length > MOST);
const parts = (all: readonly Filter[]): string => all.flatMap((f) => { const own = JSON.stringify(picksOf([f])); return own === "{}" ? [] : [own]; }).sort().join();
const same = (x: readonly Filter[], y: readonly Filter[]): boolean => parts(x) === parts(y);
/** The last run had other inputs or filters than now: what those were. */
export const others = (s: State): string[] => (s.ran ? [...(same(s.ran.filters, s.filters) ? [] : s.ran.filters.length ? s.ran.filters.map((f) => `${f.name} ${words(f)}`) : ["No filters"]), ...(s.holds?.inputs ?? []).filter((i) => s.ran?.values[i.name] !== s.typed[i.name]).map((i) => `${i.ask} ${isList(i) ? brief(s.ran?.values[i.name] ?? "") : s.ran?.values[i.name] ?? ""}`)] : []);
/** Of these charts the ones that were neither drawn nor failed. */
export const lacking = (s: State, charts: readonly string[]): string[] => charts.filter((n) => !s.ran || !(n in s.ran.charts || n in s.ran.wrong));

/** What goes to the databases, the form that a run sent back before the one from opening it. */
export const formsOf = (s: State): readonly Sign[] => { const all = s.holds?.forms ?? [], { sign } = s; return !sign ? all : all.some((f) => f.database === sign.database) ? all.map((f) => (f.database === sign.database ? sign : f)) : [...all, sign]; };
/** The page with the query and its filters stands there, in place of the charts. */
export const queryShown = (s: State): boolean => formsOf(s).length > 0 && !s.late && !s.script && !s.holds?.missing && !s.holds?.open.length && (s.asks || Boolean(s.sign) || (!s.ran && (s.waits || Boolean(s.why))));
/** The one whose query is on the screen. */
export const formAt = (s: State): Sign | undefined => { const all = formsOf(s); return s.sign ?? all.find((f) => f.sql.some((q) => s.at.startsWith(`${q.table}/`))) ?? all.find((f) => f.signs) ?? all[0]; };

/** look: only for the columns of its queries, after a sign-in. asked: the person pressed Run, so large files and databases are read too. Without it only what is small or kept. yes: from a click where the query stands, and from nowhere else. */
export async function run(a: Analysis, charts: readonly string[], asked: boolean, yes?: Yes, look = false): Promise<void> {
  const from = untrack(a.now), holds = from.holds;
  if (!holds || holds.missing || holds.open.length || tooLong(from) || (!asked && from.busy && from.asked)) return;
  const mine = ++a.turn, { typed, filters } = from;
  const given_ = yes ? [...(from.yes ?? []).filter((y) => y.database !== yes.database), yes] : [];
  say("");
  a.set({ busy: true, sign: asked ? undefined : from.sign, script: asked ? undefined : from.script, asked, late: false, since: Date.now(), far: { big: "", line: "" }, why: "" });
  setTimeout(() => { if (mine === a.turn && untrack(a.now).busy) a.set({ late: true }); }, 300);  // a quick one changes nothing but the charts
  const got = await ask<Partial<Ran> & { waits?: boolean; stopped?: boolean; sign?: Sign; script?: Script; looked?: readonly Sign[] }>({ type: "analysis_run", path: a.path, given: given(from), picks: picksOf(filters), charts: asked ? Object.keys(holds.charts) : charts, asked, ...(look ? { look } : {}), ...(yes ? { sign: given_ } : {}) });
  if (mine !== a.turn) return;
  const over = { busy: false, late: false }, now = untrack(a.now);
  if (got.stopped || got.waits) { a.set({ ...over, waits: true }); return; }
  if (got.looked) { a.looked = true; a.set({ ...over, waits: true, yes: [], filters: fit(now.filters, got.looked), ...(now.holds ? { holds: { ...now.holds, forms: got.looked } } : {}) }); return; }
  if (got.sign || got.script) { a.set({ ...over, waits: true, sign: got.sign, script: got.script, yes: given_ }); return; }
  if (got.why || !got.charts) {
    const why = got.why ?? "This analysis couldn't run.";
    if (now.ran) say(why);
    a.set({ ...over, why: now.ran ? "" : why, waits: true });
    return;
  }
  const drawn = got.charts, wrong = { ...Object.fromEntries((asked ? [] : charts).filter((n) => !(n in drawn)).map((n) => [n, "This chart wasn't drawn."])), ...got.wrong };  // else it would be asked for without end
  const values = got.values ?? {}, kept = !asked && now.ran && same(now.ran.filters, filters) && Object.entries(values).every(([k, v]) => now.ran?.values[k] === v) ? now.ran : undefined;  // another page of the same run
  a.set({ ...over, waits: false, asks: asked ? false : now.asks, ran: { filters, charts: { ...kept?.charts, ...drawn }, wrong: { ...kept?.wrong, ...wrong }, titles: { ...kept?.titles, ...got.titles }, values, empty: { ...kept?.empty, ...got.empty }, said: got.said ?? [], from: got.from ?? "", rows: kept && kept.rows !== got.rows ? null : got.rows ?? null, read: got.read ?? 0 },
    typed: Object.fromEntries(Object.entries(now.typed).map(([k, v]) => [k, v === typed[k] ? values[k] ?? v : v])) });  // as mentat read them
}
/** The charts that were there stay. */
export function stop(a: Analysis): void {
  if (!untrack(a.now).busy) return;
  a.turn++;
  post({ type: "analysis_stop", path: a.path });
  a.set({ busy: false, late: false, waits: true });
}
hear("analysis_far", (m) => { if (typeof m.signed === "string") notice({ notice: "analysis-in", text: m.signed, level: "info" }); for (const a of all.values()) if (a.path === m.path && untrack(a.now).busy) a.set({ far: { big: typeof m.big === "string" ? m.big : "", line: typeof m.line === "string" ? m.line : "" } }); });

/** "From tablets.csv, 400 rows, read at 4:12 PM" */
export function footOf(s: State): string {
  if (!s.ran) return s.waits && !s.busy && !s.why ? "Not run yet" : "";
  if (!s.ran.from) return "";  // nothing could be read
  const at = new Date(s.ran.read * 1000), today = at.toDateString() === new Date().toDateString(), rows = s.ran.rows;
  const read = today ? `read at ${clock(+at)}` : `read ${at.toLocaleDateString("en-US", { month: "short", day: "numeric", ...(at.getFullYear() === new Date().getFullYear() ? {} : { year: "numeric" }) })}, ${clock(+at)}`, old = others(s);
  return [...(old.length ? old : [`From ${s.ran.from}`, ...(rows === null ? [] : [`${rows.toLocaleString("en")} ${rows === 1 ? "row" : "rows"}`])]), read].join(", ");
}

/** What is on the screen at once. The file's own rows of charts where they fit, else as many as do. */
export interface Screen { title: string; rows: readonly (readonly string[])[] }
const WIDE = 360, HIGH = 250;  // px that a chart needs
export function screens(pages: readonly Page[], w: number, h: number): Screen[] {
  return pages.flatMap((p): Screen[] => {
    const most = Math.max(1, ...p.rows.map((r) => r.length));
    if (p.rows.length <= 1 && most <= 1 || (w / most >= WIDE && h / p.rows.length >= HIGH)) return [p];
    const names = p.rows.flat(), across = Math.min(most, Math.max(1, Math.floor(w / WIDE))), room = across * Math.max(1, Math.floor(h / HIGH));
    const some = <T,>(of: readonly T[], n: number): T[][] => Array.from({ length: Math.ceil(of.length / n) }, (_, i) => of.slice(i * n, (i + 1) * n));
    return some(names, room).map((part) => ({ title: p.title, rows: some(part, across) }));
  });
}
