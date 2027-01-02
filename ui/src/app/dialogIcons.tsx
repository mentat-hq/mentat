// The 16 px line icons of the page's own lists and questions. Those that Settings has already come from there.
import { Icon as Shared } from "../settings/icons";
import { BURST, COG, PROMPT, REDO, ROCKET, UNDO } from "../shared/chat/icons";

const EYE = '<path d="M1.6 8S4 3.6 8 3.6 14.4 8 14.4 8 12 12.4 8 12.4 1.6 8 1.6 8z"/><circle cx="8" cy="8" r="2"/>';
const PIN = '<path d="M5.8 2.5h4.4M6.4 2.5v4L4.2 9.2v.6h7.6v-.6L9.6 6.5v-4M8 9.8v3.9"/>';
const P: Record<string, string> = {
  add: '<path d="M8 3v10M3 8h10"/>',
  close: '<path d="M4 4l8 8M12 4l-8 8"/>',
  search: '<circle cx="7" cy="7" r="4.4"/><path d="m10.3 10.3 3.2 3.2"/>',
  history: '<circle cx="8" cy="8" r="5.7"/><path d="M8 4.8V8l2.2 1.6"/>',
  ghost: '<path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"/><path d="M6.2 7.6v.4M9.8 7.6v.4"/>',
  stats: '<path d="M1.8 8.5h2.7L6.4 3.4l3 9.2 1.8-4.1h3"/>',
  log: '<path d="M3.5 2.5h9v11h-9z"/><path d="M6 5.5h4M6 8h4M6 10.5h2.5"/>',
  engine: '<rect x="2.5" y="3" width="11" height="4.3" rx="1.2"/><rect x="2.5" y="8.7" width="11" height="4.3" rx="1.2"/><path d="M5 5.2h.01M5 10.9h.01"/>',
  settings: `<path d="${COG}"/>`,
  flask: '<path d="M6 2.3v4L3 12.1a1.2 1.2 0 0 0 1.1 1.7h7.8a1.2 1.2 0 0 0 1.1-1.7L10 6.3v-4M5 2.3h6"/>',
  file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
  project: '<path d="M2 3.5h4.5L8 5h6v7.5H2z"/>',
  terminal: '<rect x="2" y="3" width="12" height="10" rx="1.6"/><path d="M4.8 6.2 6.6 8 4.8 9.8M8.2 10h3"/>',
  prompt: `<path d="${PROMPT}"/>`,
  chart: '<path d="M2.5 13.5h11M4.5 11V7.5M8 11V3.5M11.5 11V6"/>',
  copy: '<path d="M5.8 5.8h7.4v7.4H5.8zM10.2 5.8V2.8H2.8v7.4h3"/>',
  starts: '<path d="M2.5 5h11M2.5 8h6M2.5 11h.01M5 11h.01M7.5 11h.01"/>',
  back: '<path d="M12.6 8H3.4M6.8 4.7C6.1 6.4 5 7.5 3.4 8c1.6.5 2.7 1.6 3.4 3.3"/>',
  ticks: '<path d="M2.4 4.6 3.5 5.7 5.6 3.1M2.4 11 3.5 12.1 5.6 9.5M8.2 4.7h5.4M8.2 11.1h5.4"/>',
  redo: `<path d="${REDO}"/>`,
  undo: `<path d="${UNDO}"/>`,
  spark: `<path d="${BURST}"/>`,
  gilb: '<path d="M1.8 13.5h12.4M5 13.5V6a3 3 0 0 1 6 0v7.5M5 8.2h6M5 10.8h6"/><path d="M7.2 5.4h1.6"/>',
  rocket: `<path d="${ROCKET[0]}"/><path d="${ROCKET[1]}"/><circle cx="10.2" cy="5.8" r=".8" fill="currentColor" stroke="none"/>`,
  tick: '<path d="M4.4 8.3 6.9 10.8 11.6 5.4"/>',
  pin: PIN,
  pinned: PIN.replace("<path", '<path fill="currentColor" fill-opacity=".45"'),
  eye: EYE,
  hidden: EYE + '<path d="M3 13 13 3"/>',
  info: '<circle cx="8" cy="8" r="6"/><path d="M8 7.4v3.8M8 4.9v.1"/>',
  warn: '<path d="M8 2.4 14.2 13H1.8z"/><path d="M8 6.4v3.2M8 11.3v.1"/>',
  up: '<path d="M4 10l4-4 4 4"/>',
  down: '<path d="M4 6l4 4 4-4"/>',
  send: '<path d="M8 10.5v-8M4.8 5.5 8 2.5l3.2 3M2.8 10.5v3h10.4v-3"/>',
  commit: '<circle cx="8" cy="8" r="2.6"/><path d="M1.5 8h3.9M10.6 8h3.9"/>',
  label: '<path d="M2.5 2.5h5l6 6-5 5-6-6zM5.2 5.2v.01"/>',
  remove: '<path d="M3 8h10"/>',
  error: '<path d="M5.4 2h5.2L14 5.4v5.2L10.6 14H5.4L2 10.6V5.4z"/><path d="M8 4.9v3.8M8 11v.1"/>',
};
export const Icon = (p: { name: string }) => <>{p.name in P
  ? <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" innerHTML={P[p.name]} />
  : <Shared name={p.name} />}</>;
