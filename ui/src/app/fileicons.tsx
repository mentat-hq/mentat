// Line icons of the file view, 16 x 16.
import type { JSX } from "@solidjs/web";
import { CHART_ICON } from "../shared/charts";
import { ENTER, PROMPT, REDO, UNDO } from "../shared/chat/icons";

const PAGE = "M4 1.8h5.5L12 4.3v9.9H4z";
const ICON = {
  table: "M2.5 3h11v10h-11zM2.5 6.3h11M2.5 9.6h11M6.3 3v10", text: "M2.5 4h11M2.5 8h11M2.5 12h6.5",
  whole: PAGE + "M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2",
  change: "M8 2.6v6M5 5.6h6M5 12.6h6",
  large: "M3.6 3h8.8a1.6 1.6 0 0 1 1.6 1.6v6.8a1.6 1.6 0 0 1-1.6 1.6H3.6A1.6 1.6 0 0 1 2 11.4V4.6A1.6 1.6 0 0 1 3.6 3zM6 3v10",
  editor: "M8.5 3H3v10h10V7.5M6.4 9.6l.5-2.2 5.6-5.6 1.7 1.7-5.6 5.6z",
  terminal: PROMPT,
  out: "M9.5 3H13v3.5M13 3 7.8 8.2M7 3.5H4A1 1 0 0 0 3 4.5V12a1 1 0 0 0 1 1h7.5a1 1 0 0 0 1-1V9",
  push: "M8 10.4V2.6M4.8 5.8 8 2.6l3.2 3.2M3 10.6v2.6h10v-2.6",
  again: "M12.8 8A4.8 4.8 0 1 1 11.2 4.4M11.4 2v2.6H8.8",
  find: "M7 2.8a4.2 4.2 0 1 1 0 8.4 4.2 4.2 0 0 1 0-8.4M10.1 10.1 13.4 13.4",
  copy: "M5.8 5.8h7.4v7.4H5.8zM10.2 5.8V2.8H2.8v7.4h3",
  done: "M3 8.4 6.4 11.8 13 4.8",
  undo: UNDO, redo: REDO,
  fold: "M4.5 6.5 8 10l3.5-3.5", folded: "M6.5 4.5 10 8l-3.5 3.5",
  tick: "M4.4 8.3 6.9 10.8 11.6 5.4", some: "M4.5 8h7",
  funnel: "M2.4 3.2h11.2L9.4 8.4v4.4l-2.8-1.6V8.4z", prev: "M9.6 4 5.6 8l4 4", next: "M6.4 4l4 4-4 4", list: "M6.5 4h7M6.5 8h7M6.5 12h7M2.8 4h.01M2.8 8h.01M2.8 12h.01",
  hide: "M4 11.5h8", sort: "M2.5 4h11M2.5 8h7.5M2.5 12h4", grow: "M9.5 3H13v3.5M13 3 9 7M6.5 13H3V9.5M3 13l4-4", grid: "M2.5 2.5h4v4h-4zM9.5 2.5h4v4h-4zM2.5 9.5h4v4h-4zM9.5 9.5h4v4h-4z",
  chart: CHART_ICON, warn: "M8 2.2l6.2 11H1.8zM8 6.6v3.2M8 11.4v.2",
  dots: "M4 11h.01M7 6h.01M11 9h.01M12.5 4h.01M8.5 12.5h.01",
  fit: "M2.5 13.5l11-11M4.6 4.6 8 8M3.9 3.9h.01",
  pen: "M3 13l.7-3L11 2.7l2.3 2.3L6 12.3zM9.5 4.2l2.3 2.3",
  number: "M2.2 13.2h11.6V3z", words: "M2.6 2.6h5.2l5.7 5.7-5.2 5.2-5.7-5.7zM5.6 5.6h.01", time: "M4.1 3.5h7.8a1.6 1.6 0 0 1 1.6 1.6v6.8a1.6 1.6 0 0 1-1.6 1.6H4.1a1.6 1.6 0 0 1-1.6-1.6V5.1a1.6 1.6 0 0 1 1.6-1.6zM2.5 7h11M5.5 2v2.5M10.5 2v2.5",
  trend: "M2 2v12h12M4.5 10l2-3 2 1.5M10.5 5h3v5h-3zM12 3v2M12 10v2", line: "M2 2v12h12M4.5 10.5l2.5-4 2.5 2.5 3.5-5", scatter: "M2 2v12h12M5.5 11h.01M7.5 7.5h.01M10 9h.01M11.5 4.5h.01M8.5 4h.01",
  histogram: "M2 14h12M3.5 14v-3h3V6h3v3h3v5M6.5 14v-3M9.5 14V9", heatmap: "M2.5 2.5h11v11h-11zM2.5 6.2h11M2.5 9.8h11M6.2 2.5v11M9.8 2.5v11", bar: "M2 14h12M3 14V8h2v6M7 14V4h2v10M11 14v-4h2v4", control: "M2 3.5h2M7 3.5h2M12 3.5h2M2 12.5h2M7 12.5h2M12 12.5h2M2.5 9l3-2 2.5 2.5 3-3.5 2.5 2",
  run: "M5 3.2v9.6l7.6-4.8z", stop: "M4.5 4.5h7v7h-7z", into: "M8 2.6v7.8M4.8 7.2 8 10.4l3.2-3.2M3 10.6v2.6h10v-2.6", fresh: "M2.5 12.5v-9h4l1.5 2h5.5v7zM8 7.3v3.4M6.3 9h3.4",
  enter: "M9.5 2.8H13v10.4H9.5M2.5 8h7M6.8 5.2 9.6 8l-2.8 2.8", eye: "M1.8 8S4 3.8 8 3.8 14.2 8 14.2 8 12 12.2 8 12.2 1.8 8 1.8 8M8 6.3a1.7 1.7 0 1 1 0 3.4 1.7 1.7 0 0 1 0-3.4",
  person: "M8 2.5a2.7 2.7 0 1 1 0 5.4 2.7 2.7 0 0 1 0-5.4M2.8 13.5c.5-2.6 2.5-3.8 5.2-3.8s4.7 1.2 5.2 3.8", key: "M5.3 7.2a3 3 0 1 1 0 6 3 3 0 0 1 0-6M7.5 8 13 2.5M10.5 5l2 2",
  typed: ENTER, trash: "M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.7 9h6.6l.7-9",
  offline: "M3 13 13 3M2.5 8a5.5 5.5 0 0 1 9.4-3.9M13.5 8a5.5 5.5 0 0 1-9.4 3.9",
  close: "M4 4l8 8M12 4l-8 8", no: "M8 2.5a5.5 5.5 0 1 1 0 11 5.5 5.5 0 0 1 0-11M4.2 4.2l7.6 7.6",
};
export type FileIconName = keyof typeof ICON;
export const FileIcon = (p: { name: FileIconName }): JSX.Element =>
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={ICON[p.name]} /></svg>;
