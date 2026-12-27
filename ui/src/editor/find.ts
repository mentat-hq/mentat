// The editor's find line, drawn like the one of a change (.fv-find), with a second field to replace.
import { closeSearchPanel, findNext, findPrevious, getSearchQuery, openSearchPanel, replaceAll, replaceNext, search, SearchQuery, searchPanelOpen, setSearchQuery } from "@codemirror/search";
import type { Extension } from "@codemirror/state";
import { EditorView } from "@codemirror/view";
import type { Panel, ViewUpdate } from "@codemirror/view";

const MOST = 5000;  // found places counted at most

function field(name: string): HTMLInputElement {
  const el = document.createElement("input");
  el.type = "text"; el.spellcheck = false; el.autocomplete = "off"; el.placeholder = name; el.ariaLabel = name + " in this file";
  return el;
}

function panel(view: EditorView): Panel {
  const dom = document.createElement("div"), find = field("Find"), put = field("Replace"), count = document.createElement("span");
  dom.className = "fv-find ed-find";
  count.dataset.tip = "Enter: next, Shift+Enter: back"; put.dataset.tip = "Enter: one, Ctrl+Enter: all";
  count.setAttribute("aria-live", "polite");
  find.setAttribute("main-field", "true");  // the one that Ctrl+F goes to
  dom.append(find, count, put);
  const tell = (): void => {
    const q = getSearchQuery(view.state), at = view.state.selection.main;
    let n = 0, now = 0;
    if (q.valid) for (const all = q.getCursor(view.state); n < MOST;) {
      const hit = all.next();
      if (hit.done) break;
      n++;
      if (hit.value.from === at.from && hit.value.to === at.to) now = n;
    }
    count.textContent = !q.valid ? "" : !n ? "none" : (now ? `${now} of ${n}` : String(n)) + (n >= MOST ? "+" : "");
    put.hidden = view.state.readOnly;
  };
  const typed = (): void => {
    view.dispatch({ effects: setSearchQuery.of(new SearchQuery({ search: find.value, replace: put.value, literal: true })) });
  };
  find.addEventListener("input", () => {
    typed();
    // From where the last one started, so that the place stays while the word gets longer. (findNext would select this field's text.)
    const q = getSearchQuery(view.state), from = view.state.selection.main.from;
    if (!q.valid) return;
    const after = q.getCursor(view.state, from).next(), hit = after.done ? q.getCursor(view.state).next() : after;
    if (!hit.done) view.dispatch({ selection: { anchor: hit.value.from, head: hit.value.to }, effects: EditorView.scrollIntoView(hit.value.from, { y: "nearest", yMargin: 60 }) });
  });
  put.addEventListener("input", typed);
  dom.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    if (e.target === put) (e.ctrlKey || e.metaKey ? replaceAll : replaceNext)(view);
    else (e.shiftKey ? findPrevious : findNext)(view);
    e.preventDefault(); e.stopPropagation();
  });
  const q = getSearchQuery(view.state);
  find.value = q.search; put.value = q.replace;
  tell();
  return { dom, top: true, mount: () => find.select(), update(u: ViewUpdate) {
    const now = getSearchQuery(u.state);
    if (now.search !== find.value) find.value = now.search;
    if (u.docChanged || u.selectionSet || u.transactions.some((t) => t.effects.some((x) => x.is(setSearchQuery))) || u.startState.readOnly !== u.state.readOnly) tell();
  } };
}

export const finder: Extension = search({ top: true, literal: true, createPanel: panel });
export const openFind = (view: EditorView): boolean => openSearchPanel(view);
/** true when there was a find line to close. */
export function closeFind(view: EditorView): boolean {
  if (!searchPanelOpen(view.state)) return false;
  closeSearchPanel(view);
  view.focus();
  return true;
}
