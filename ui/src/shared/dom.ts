import { createEffect, createRoot } from "solid-js";

// Small helpers for the page's own elements (panel.html), which the views fill and drive.

/** The element with this id, checked to be the kind the caller expects. */
export function byId(id: string): HTMLElement;
export function byId<T extends HTMLElement>(id: string, kind: new () => T): T;
export function byId(id: string, kind: new () => HTMLElement = HTMLElement): HTMLElement {
  const e = document.getElementById(id);
  if (!(e instanceof kind)) throw new Error("no #" + id + " on this page");
  return e;
}

/** Reduced motion: the system's setting, or VS Code's own. */
export const lessMotion = () => document.body.classList.contains("vscode-reduce-motion") || matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The element an event started in or under, by selector. */
export function closest(e: Event, sel: string): HTMLElement | null {
  const x = e.target instanceof Element ? e.target.closest(sel) : null;
  return x instanceof HTMLElement ? x : null;
}

/** Rendered markdown as nodes, for a place where its parts sit beside other children. */
export function nodes(html: string): Node[] {
  const t = document.createElement("template");
  t.innerHTML = html;
  return Array.from(t.content.childNodes);
}

/** Runs apply with the value now and after every change: for the page's own elements, which no view draws. */
export function watch<T>(value: () => T, apply: (v: T) => void): void {
  createRoot(() => createEffect(value, (v) => { apply(v); }));
}
