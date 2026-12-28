// The editor of mentat's page: CodeMirror 6 with mentat's look, compiled into src/mentat/page/editor.min.js. The page loads
// it with the first file. It knows nothing of the page: no messages, no saving.
import { acceptCompletion, autocompletion, closeBrackets, closeBracketsKeymap, closeCompletion, completeAnyWord, completeFromList, completionKeymap, completionStatus } from "@codemirror/autocomplete";
import type { Completion, CompletionContext, CompletionResult, CompletionSource } from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap, indentWithTab, isolateHistory } from "@codemirror/commands";
import { bracketMatching, HighlightStyle, indentOnInput, indentUnit, syntaxHighlighting } from "@codemirror/language";
import { diff } from "@codemirror/merge";
import { findNext, findPrevious, selectNextOccurrence, selectSelectionMatches } from "@codemirror/search";
import { ChangeSet, Compartment, EditorSelection, EditorState, RangeSet, StateEffect, StateField, Transaction } from "@codemirror/state";
import type { Extension } from "@codemirror/state";
import { Decoration, drawSelection, EditorView, gutter, GutterMarker, highlightActiveLine, highlightActiveLineGutter, keymap, lineNumbers, rectangularSelection } from "@codemirror/view";
import type { DecorationSet, KeyBinding } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { closeFind, finder, openFind } from "./find";
import { languageOf } from "./languages";

export type Mark = "new" | "gone";  // on a line: it is new or changed, or lines before it are gone
export interface Options {
  text: string; name: string; readOnly?: boolean;
  onType: () => void;  // the person changed the text, not setText()
  onSave: () => void;  // Ctrl+S
  onMark: (line: number) => void;  // a click on a mark
}
/** A place in the file. Lines count from 1, both included. */
export interface Spot { start: number; end: number; text: string }

const KEPT = 10, SPOT = 2000;  // files whose cursor and undo steps stay, letters of a spot at most

const look = HighlightStyle.define([
  { tag: [tags.heading, tags.strong], class: "h" },
  { tag: [tags.keyword, tags.tagName, tags.propertyName, tags.meta], class: "k" },
  { tag: [tags.function(tags.variableName), tags.function(tags.definition(tags.variableName)), tags.function(tags.definition(tags.propertyName)), tags.className], class: "f" },
  { tag: [tags.number, tags.bool, tags.null], class: "n" },
  { tag: [tags.string, tags.regexp, tags.url, tags.monospace], class: "s" },
  { tag: [tags.comment, tags.quote], class: "c" },
]);
/** A property has a colour only where it is a key, as in JSON. In code it is a name like others. */
const PLAIN_NAMES = /\.(?:[cm]?[jt]sx?|py[iw]?|java|kts?|cs|go|rs|rb|swift|scala|c|h|cc|[ch]pp)$/i;
const codeLook = HighlightStyle.define(look.specs.map((s) => ({ ...s, tag: Array.isArray(s.tag) ? s.tag.filter((t) => t !== tags.propertyName) : s.tag })));

class Sign extends GutterMarker {
  readonly kind: Mark;
  constructor(kind: Mark) { super(); this.kind = kind; }
  override eq(o: GutterMarker): boolean { return o instanceof Sign && o.kind === this.kind; }
  override toDOM(): Node {
    const el = document.createElement("i");
    el.className = "ed-mark " + this.kind;
    el.dataset.tip = "Show this change";
    return el;
  }
}
const setMarks = StateEffect.define<RangeSet<Sign>>();
const marks = StateField.define<RangeSet<Sign>>({
  create: () => RangeSet.empty,
  update: (was, t) => t.effects.reduce((m, e) => (e.is(setMarks) ? e.value : m), was.map(t.changes)),
});
const setAsked = StateEffect.define<number | null>();  // where the asked line starts
const asked = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update: (was, t) => t.effects.reduce((d, e) => (!e.is(setAsked) ? d : e.value === null ? Decoration.none : Decoration.set(Decoration.line({ class: "ed-asked" }).range(e.value))), was.map(t.changes)),
  provide: (f) => EditorView.decorations.from(f),
});

/** What the language offers here, then the other words of the file. */
async function suggest(c: CompletionContext): Promise<CompletionResult | null> {
  const word = c.matchBefore(/[\w$]*/), from = word?.from ?? c.pos;
  if (!c.explicit && from === c.pos) return null;
  const its = c.state.languageDataAt<CompletionSource | readonly (string | Completion)[]>("autocomplete", c.pos).map((s) => (typeof s === "function" ? s : completeFromList(s)));
  const options: Completion[] = [], seen = new Set<string>();
  let start = from;
  for (const source of [...its, completeAnyWord]) {
    const got = await source(c);
    if (!got || c.aborted) continue;
    if (!options.length) start = got.from; else if (got.from !== start) continue;
    for (const o of got.options) if (!seen.has(o.label)) { seen.add(o.label); options.push(o); }
  }
  return options.length ? { from: start, options, validFor: /^[\w$]*$/ } : null;
}

/** Typing over a selection that isn't drawn, or not all of it. Left to the browser, CodeMirror takes it as one change of
    everything drawn and what lies between: a line break gets lost, and undo takes back more than was typed. */
const overUnseen = EditorView.domEventHandlers({ beforeinput(e, view) {
  const { main } = view.state.selection;
  if (e.inputType !== "insertText" || !e.data || view.state.readOnly || view.composing || main.empty) return false;
  if (view.visibleRanges.some((r) => r.from <= main.from && main.to <= r.to)) return false;
  view.dispatch(view.state.replaceSelection(e.data), { userEvent: "input.type", scrollIntoView: true });
  return true;
} });

/** What one step to the right is in this file: a tab, or the fewest spaces that a line starts with. */
function step(text: string): string {
  let least = 0;
  for (const [, space = ""] of text.slice(0, 100_000).matchAll(/^(\t| {2,8})(?=[^\s*])/gm)) {
    if (space === "\t") return "\t";
    if (!least || space.length < least) least = space.length;
  }
  return " ".repeat(least || 4);
}

/** What turns one text into the other. */
function between(a: string, b: string): ChangeSet {
  let parts: readonly { fromA: number; toA: number; fromB: number; toB: number }[];
  try { parts = diff(a, b, { scanLimit: 500, timeout: 200 }); }
  catch { parts = [{ fromA: 0, toA: a.length, fromB: 0, toB: b.length }]; }  // half a character in it, which diff can't take
  return ChangeSet.of(parts.map((d) => ({ from: d.fromA, to: d.toA, insert: b.slice(d.fromB, d.toB) })), a.length);
}
const plain = (text: string): string => text.replace(/\r\n?/g, "\n");
/** Esc is the page's: it asks escape() first, so that one press closes one thing. */
const noEscape = (keys: readonly KeyBinding[]): KeyBinding[] => keys.filter((k) => k.key !== "Escape");

interface Kept { state: EditorState; scroll: StateEffect<unknown>; disk: string }
const kept = new Map<string, Kept>();  // by name, the one used last at the end
const locked = new Compartment(), calls = new Compartment();

export class Editor {
  readonly #view: EditorView;
  readonly #name: string;
  #disk: string;  // the file as last read or saved: what differs from it is the person's, not saved yet
  #later = 0;
  #kept: Kept | undefined;  // once it is closed

  constructor(parent: HTMLElement, o: Options) {
    this.#name = o.name;
    const text = plain(o.text);
    const own = calls.of(this.#calls(o)), was = kept.get(o.name), lang = languageOf(o.name);
    this.#disk = was?.disk ?? text;
    this.#view = new EditorView({ parent, ...(was ? { scrollTo: was.scroll } : {}), state: was?.state ?? EditorState.create({ doc: text, extensions: [
      overUnseen, own, locked.of(EditorState.readOnly.of(false)),
      marks, asked, history(), drawSelection(), EditorState.allowMultipleSelections.of(true), rectangularSelection(),
      lineNumbers(), highlightActiveLine(), highlightActiveLineGutter(), bracketMatching(), closeBrackets(), indentOnInput(),
      indentUnit.of(step(text)), lang ?? [], syntaxHighlighting(PLAIN_NAMES.test(o.name) ? codeLook : look),
      autocompletion({ override: [suggest], icons: false, maxRenderedOptions: 50, activateOnTypingDelay: 60 }), finder,
      EditorView.contentAttributes.of({ "aria-label": o.name.split("/").pop() ?? o.name }),
      keymap.of([
        { key: "Mod-f", run: openFind }, { key: "F3", run: findNext, shift: findPrevious }, { key: "Mod-d", run: selectNextOccurrence, preventDefault: true },
        { key: "Mod-Shift-l", run: selectSelectionMatches }, { key: "Tab", run: acceptCompletion },
        ...closeBracketsKeymap, ...noEscape(completionKeymap), ...historyKeymap, ...noEscape(defaultKeymap), indentWithTab]),
    ] }) });
    if (was) {
      this.#view.dispatch({ effects: calls.reconfigure(this.#calls(o)) });
      if (!this.unsaved()) this.setText(text);  // else the page asks the person
    }
    this.lock(o.readOnly ?? false);
  }

  #calls(o: Options): Extension {
    return [
      EditorView.updateListener.of((u) => { if (u.docChanged && u.transactions.some((t) => t.docChanged && !t.annotation(Transaction.remote))) o.onType(); }),
      keymap.of([{ key: "Mod-s", preventDefault: true, run: () => { o.onSave(); return true; } }]),
      gutter({ class: "ed-marks", markers: (v) => v.state.field(marks), domEventHandlers: { click: (v, line) => {
        let hit = false;
        v.state.field(marks).between(line.from, line.from, () => { hit = true; });
        if (hit) o.onMark(v.state.doc.lineAt(line.from).number);
        return hit;
      } } }),
    ];
  }

  /** With \n at the end of every line, whatever the file has. */
  text(): string { return this.#view.state.doc.toString(); }

  /** The file as it is on disk now. Only what differs changes: the cursor, the view and the undo steps stay, and what the
      person typed since the last save too, unless drop: undo then brings that back. */
  setText(text: string, drop = false): void {
    clearTimeout(this.#later);
    // Letters still being put together (Japanese, accents) would be left half done. To drop them is what drop asks for.
    if (!drop && this.composing()) { this.#later = window.setTimeout(() => this.setText(text, drop), 100); return; }
    const to = plain(text), now = this.text(), changes = drop ? between(now, to) : between(this.#disk, to).map(between(this.#disk, now));
    this.#disk = to;
    if (!changes.empty) this.#view.dispatch({ changes, annotations: [Transaction.addToHistory.of(drop), isolateHistory.of("full"), Transaction.remote.of(true)] });
    if (this.#kept) { this.#kept.state = this.#view.state; this.#kept.disk = to; }  // closed meanwhile: it opens again as this
  }
  /** Letters are being put together, as for Japanese or an accent. */
  composing(): boolean { return !this.#kept && this.#view.composing; }
  /** This text is on disk now; there may be newer typing. */
  saved(text: string): void { this.#disk = text; if (this.#kept) this.#kept.disk = text; }
  unsaved(): boolean { return this.text() !== this.#disk; }

  /** Read-only while a change to this file waits for an answer. */
  lock(on: boolean): void { if (on !== this.#view.state.readOnly) this.#view.dispatch({ effects: locked.reconfigure(EditorState.readOnly.of(on)) }); }

  mark(lines: ReadonlyMap<number, Mark>): void {
    const doc = this.#view.state.doc;
    this.#view.dispatch({ effects: setMarks.of(RangeSet.of([...lines].filter(([n]) => n >= 1 && n <= doc.lines).map(([n, kind]) => new Sign(kind).range(doc.line(n).from)), true)) });
  }

  /** Brings a line into view and colours it, unless mark is off. The cursor stays where the person has it. */
  show(line: number, mark = true): void {
    const doc = this.#view.state.doc, at = line >= 1 ? doc.line(Math.min(line, doc.lines)).from : null;
    this.#view.dispatch({ effects: [setAsked.of(mark ? at : null), ...(at === null ? [] : [EditorView.scrollIntoView(at, { y: "center" })])] });
  }

  /** The line at the top of the view. */
  top(): number { return this.#view.state.doc.lineAt(this.#view.lineBlockAtHeight(this.#view.scrollDOM.scrollTop).from).number; }

  /** What "here" is: the selection, or the cursor's line. */
  spot(): Spot {
    const { doc, selection: { main } } = this.#view.state, first = doc.lineAt(main.from);
    if (main.empty) return { start: first.number, end: first.number, text: first.text.slice(0, SPOT) };
    const last = doc.lineAt(main.to), end = last.from === main.to ? last.number - 1 : last.number;  // up to a line's start: not that line
    return { start: first.number, end: Math.max(first.number, end), text: doc.sliceString(main.from, main.to).slice(0, SPOT) };
  }

  focus(): void { this.#view.focus(); }
  find(): void { openFind(this.#view); }

  /** Esc: true when something was open here, or more than one cursor. */
  escape(): boolean {
    const v = this.#view;
    if (completionStatus(v.state) !== null && closeCompletion(v)) return true;
    if (closeFind(v)) return true;
    if (v.state.selection.ranges.length < 2) return false;
    v.dispatch({ selection: EditorSelection.single(v.state.selection.main.anchor, v.state.selection.main.head) });
    return true;
  }

  /** Off the page. The file's unsaved typing, cursor and undo steps wait for the next time. */
  close(): void {
    clearTimeout(this.#later);
    closeFind(this.#view);
    this.show(0);
    kept.delete(this.#name);
    this.#kept = { state: this.#view.state, scroll: this.#view.scrollSnapshot(), disk: this.#disk };
    kept.set(this.#name, this.#kept);
    for (const [name, k] of [...kept].slice(0, -KEPT)) if (k.state.doc.toString() === k.disk) kept.delete(name);
    this.#view.destroy();
  }
}
/** Another project: nothing of the old one stays. */
export const forget = (): void => kept.clear();
