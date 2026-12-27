// Line icons of the file view, 16 x 16.
import type { JSX } from "@solidjs/web";

const PAGE = "M4 1.8h5.5L12 4.3v9.9H4z";
const ICON = {
  list: "M6.5 4h7M6.5 8h7M6.5 12h7M2.5 4h1.4M2.5 8h1.4M2.5 12h1.4",
  whole: PAGE + "M6.2 7h3.6M6.2 9.4h3.6M6.2 11.8h2.2",
  change: "M8 2.6v6M5 5.6h6M5 12.6h6",
  large: "M3.6 3h8.8a1.6 1.6 0 0 1 1.6 1.6v6.8a1.6 1.6 0 0 1-1.6 1.6H3.6A1.6 1.6 0 0 1 2 11.4V4.6A1.6 1.6 0 0 1 3.6 3zM6 3v10",
  editor: "M8.5 3H3v10h10V7.5M6.4 9.6l.5-2.2 5.6-5.6 1.7 1.7-5.6 5.6z",
  close: "M4 4l8 8M12 4l-8 8",
};
export type FileIconName = keyof typeof ICON;
export const FileIcon = (p: { name: FileIconName }): JSX.Element =>
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={ICON[p.name]} /></svg>;
