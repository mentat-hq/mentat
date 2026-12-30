import { LEFT, LineIcon, RIGHT } from "../shared/chat/icons";
// 16px line icons (stroke = currentColor) for buttons and the section strip.
const FOLDER = '<path d="M2 4.5V12.5a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1H8L6.5 3H3a1 1 0 0 0-1 1.5z"/>';
export const SPARKLES = ["M6.5 3.7c.5 3.2 1.6 4.3 4.8 4.8-3.2.5-4.3 1.6-4.8 4.8-.5-3.2-1.6-4.3-4.8-4.8 3.2-.5 4.3-1.6 4.8-4.8z", "M12.5 1.8v3.4M10.8 3.5h3.4"];
const P: Record<string, string> = {
  agent: '<path d="M8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2"/><rect x="4" y="4" width="8" height="8" rx="2"/>',
  project: FOLDER,
  security: '<path d="M8 1.8 13 3.8v4c0 3-2.2 5.2-5 6.4-2.8-1.2-5-3.4-5-6.4v-4z"/>',
  models: '<path d="M8 1.9 13.2 4.9v6.2L8 14.1 2.8 11.1V4.9z"/><path d="M8 5.2 10.4 8 8 10.8 5.6 8z" fill="currentColor" stroke="none"/>',  // Qwen's sign, as below the message box
  build: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M2 6h12"/>',
  list: '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><path d="M2.5 4h.5M2.5 8h.5M2.5 12h.5"/>',
  folder: FOLDER + '<path d="M8 7.5v4M6 9.5h4"/>',
  key: '<circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 13.5 2.5M11.5 4.5l1.5 1.5"/>',
  edit: '<path d="M10.5 2.5l3 3-8 8H2.5v-3z"/>',
  out: '<path d="M9.5 2.8h3.7v3.7M13.2 2.8 7.8 8.2M11.5 9.8v3.4H2.8V4.5h3.4"/>',
  person: '<circle cx="8" cy="5.5" r="2.8"/><path d="M2.8 14c.6-2.8 2.7-4.3 5.2-4.3s4.6 1.5 5.2 4.3"/>',
  bolt: '<path d="M9 1.8 3.6 9h4L7 14.2 12.4 7h-4z"/>',
  eject: '<path d="M8 3 13 9H3z"/><path d="M3 12.5h10"/>',
  trash: '<path d="M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 9h6.6l.7-9"/>',
  download: '<path d="M8 2.5v8M4.5 7 8 10.5 11.5 7M3 13.5h10"/>',
  news: SPARKLES.map((d) => `<path d="${d}"/>`).join(""),  // the sign of What's new, and of nothing else
  tag: '<path d="M2.4 2.8h5.2l6 6-4.9 4.9-6.3-6.2zM5.4 5.8v.01"/>',
  home: '<path d="M2.5 7.5 8 2.5l5.5 5"/><path d="M4 6.5v7h8v-7"/>',
  plus: '<path d="M8 3v10M3 8h10"/>',
  forever: '<path d="M8 8C6.7 6 5.6 5.2 4.4 5.2a2.8 2.8 0 0 0 0 5.6C5.6 10.8 6.7 10 8 8s2.4-2.8 3.6-2.8a2.8 2.8 0 0 1 0 5.6C10.4 10.8 9.3 10 8 8z"/>',
  // the turn rail's five styles, as beside the chat
  "rail-line": '<path d="M8 1.8v12.4" opacity=".45"/><path d="M8 6.2v3.6" stroke-width="3"/>',
  "rail-dots": '<g fill="currentColor" stroke="none"><circle cx="8" cy="2.4" r="1.2"/><circle cx="8" cy="8" r="3"/><circle cx="8" cy="13.6" r="1.2"/></g>',
  "rail-stars": '<path d="M8 0.6 8.38 1.82 9.6 2.2 8.38 2.58 8 3.8 7.62 2.58 6.4 2.2 7.62 1.82zM8 3.9 8.55 5.65 10.3 6.2 8.55 6.75 8 8.5 7.45 6.75 5.7 6.2 7.45 5.65zM8 8.2 8.91 11.09 11.8 12 8.91 12.91 8 15.8 7.09 12.91 4.2 12 7.09 11.09z" fill="currentColor" stroke="none"/>',
  "rail-resonance": '<path d="M5 4h6M5 12h6" stroke-width="1" opacity=".6"/><path d="M2 8h12" stroke-width="2.6"/>',
  "rail-stitch": '<path d="M5.6 5 10.4 1.8M4 9.8 12 4.6M5.6 14.2 10.4 11"/>',
  play: '<path d="M5 3.2v9.6L12.5 8z"/>',
  stop: '<rect x="4" y="4" width="8" height="8" rx="1"/>',
  reset: '<path d="M3 8a5 5 0 1 0 1.5-3.6"/><path d="M3 2.5V5h2.5"/>',
  undo: '<path d="M6.6 3C5.9 4.7 4.8 5.8 3.2 6.3c1.6.5 2.7 1.6 3.4 3.3"/><path d="M3.4 6.3h5.4a3.5 3.5 0 0 1 0 7H6"/>',
  workspace: FOLDER,
  // the positions of a sliding switch
  reject: '<circle cx="8" cy="8" r="5.6"/><path d="M4.2 11.8 11.8 4.2"/>',
  ask: '<path d="M5.3 6a2.75 2.75 0 1 1 4.3 2.25c-1 .7-1.6 1.15-1.6 2.15M8 13v.01"/>',
  allow: '<path d="M3.2 8.6 6.4 11.7 12.8 4.8"/>',
  dark: '<path d="M13.4 9.6A5.7 5.7 0 1 1 6.4 2.6a4.6 4.6 0 0 0 7 7z"/>',
  light: '<circle cx="8" cy="8" r="2.7"/><path d="M8 1.8v1.4M8 12.8v1.4M1.8 8h1.4M12.8 8h1.4M3.6 3.6l1 1M11.4 11.4l1 1M3.6 12.4l1-1M11.4 4.6l1-1"/>',
  computer: '<rect x="2" y="3" width="12" height="8" rx="1"/><path d="M6 13.6h4M8 11v2.6"/>',
};

export const Icon = (p: { name: string }) => <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" innerHTML={P[p.name] || ""} />;
export const XIcon = () => <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg>;
export const Turn = (p: { back: boolean }) => <LineIcon d={p.back ? LEFT : RIGHT} w={1.2} />;
export const ComboArrow = () => <svg viewBox="0 0 12 12" fill="currentColor" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M4.2 5h3.6L6 7.2z" /></svg>;
export const Check = () => <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 8.5 6.5 11.5 12.5 4.5" /></svg>;
