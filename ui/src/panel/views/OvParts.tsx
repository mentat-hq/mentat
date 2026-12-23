// What the Overview and the Context page are built from: icons and the head of a section that folds.
import type { JSX } from "@solidjs/web";

const GPU_ICON = {
  run: () => <circle cx="8" cy="8" r="3.6" fill="currentColor" stroke="none" />,
  idle: () => <circle cx="8" cy="8" r="3.3" />,
  lock: () => <><circle cx="8" cy="8" r="3.3" /><circle cx="8" cy="8" r="1" fill="currentColor" stroke="none" /></>,
  ram: () => <><rect x="2.5" y="5" width="11" height="5.5" rx="1" /><path d="M5.5 10.5v2M8 10.5v2M10.5 10.5v2" /></>,
};
const File = () => <><path d="M4 1.8h5.5L12 4.3v9.9H4z" /><path d="M9.5 1.8v2.5H12" /></>;
const ICON = {
  chev: () => <path d="m4 6 4 4 4-4" />,
  wait: () => <><circle cx="8" cy="8" r="5.6" /><path d="M8 2.4a5.6 5.6 0 0 1 0 11.2z" fill="currentColor" /></>,
  work: () => <path d="M8 2.4a5.6 5.6 0 1 1-5.6 5.6" />,
  queue: () => <><circle cx="8" cy="8" r="5.6" /><path d="M8 5v3.2l2 1.3" /></>,
  done: () => <><circle cx="8" cy="8" r="5.6" /><path d="m5.6 8.2 1.7 1.7 3.2-3.4" /></>,
  stop: () => <rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor" />,
  hold: GPU_ICON.run, idle: GPU_ICON.idle, lock: GPU_ICON.lock, ram: GPU_ICON.ram,
  cx: () => <><path d="M8 2.2 2.2 5.2 8 8.2l5.8-3z" /><path d="m2.2 8 5.8 3 5.8-3" /><path d="m2.2 10.8 5.8 3 5.8-3" /></>,
  inbox: () => <><path d="M2.5 9.5 4.2 3.5h7.6l1.7 6" /><path d="M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z" /></>,
  rules: () => <><path d="M4 1.8h5.5L12 4.3v9.9H4z" /><path d="M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2" /></>,
  file: File, file_saved: File,
  lines: () => <><path d="M4 1.8h5.5L12 4.3v9.9H4z" /><path d="M6 8h4M6 10.5h2.5" stroke-width="1.8" /></>,
  folder: () => <path d="M1.8 4.2h4.3l1.5 1.5h6.6v7.5H1.8z" />,
  note: () => <><path d="M3 2.5h10v7.2L9.7 13H3z" /><path d="M9.7 13V9.7H13" /></>,
  screenshot: () => <><rect x="1.8" y="3" width="12.4" height="10" rx="1.5" /><circle cx="5.6" cy="6.6" r="1.2" /><path d="m2.4 12 3.8-3.6 2.6 2.4 2-1.8 3 2.6" /></>,
  report: () => <><path d="M2.5 13.5h11" /><path d="M4.5 11V8M8 11V4.5M11.5 11V6.5" stroke-width="1.8" /></>,
  plan: () => <><path d="M6.5 4h7M6.5 8h7M6.5 12h7" /><path d="m2 4 1 1 1.6-1.8M2 8l1 1 1.6-1.8" /><circle cx="3" cy="12" r=".9" /></>,
  diff: () => <><path d="M4.5 2v12M11.5 2v12" /><path d="M2.5 6h4M9.5 6h4M11.5 4v4" stroke-width="1.5" /><path d="M2.5 11h4" stroke-width="1.5" /></>,
  plus: () => <path d="M8 3.5v9M3.5 8h9" />,
  x: () => <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" />,
  on: () => <><circle cx="8" cy="8" r="6.3" /><path d="M5.3 8.2 7.2 10l3.5-3.8" /></>,
  look: () => <><path d="M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8s-2.4 4.5-6.5 4.5S1.5 8 1.5 8z" /><circle cx="8" cy="8" r="1.8" /></>,
  ask: () => <><path d="M6 6.2a2 2 0 1 1 2.6 1.9c-.4.2-.6.6-.6 1V10M8 12.4h.01" /><circle cx="8" cy="8" r="6.3" /></>,
  job: () => <><rect x="2" y="2.5" width="12" height="11" rx="1.5" /><path d="M8 2.5v11M8 8h6" /></>,
  terminal: () => <><rect x="1.5" y="2.5" width="13" height="11" rx="1.6" /><path d="M4.3 6.2 6.4 8l-2.1 1.8M8 10.2h3.6" /></>,
  halt: () => <rect x="4.5" y="4.5" width="7" height="7" rx="1.2" fill="currentColor" stroke="none" />,
} satisfies Record<string, () => JSX.Element>;
export type IconName = keyof typeof ICON;
export const isIcon = (name: string): name is IconName => Object.hasOwn(ICON, name);

export const Icon = (p: { name: IconName; w?: number }): JSX.Element =>
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width={p.w || 1.5} stroke-linecap="round" stroke-linejoin="round">{ICON[p.name]()}</svg>;

/** Whether an event came from inside a part of this element. */
export const within = (e: Event, selector: string): boolean => e.target instanceof Element && !!e.target.closest(selector);

/** Rows get their own name, so a row keeps its element while others come and go. The same name twice gets a number. */
export function named<T extends { key: string }>(rows: T[]): T[] {
  const seen = new Map<string, number>();
  return rows.map((r) => {
    const n = seen.get(r.key) || 0;
    seen.set(r.key, n + 1);
    return n ? { ...r, key: r.key + "#" + n } : r;
  });
}
