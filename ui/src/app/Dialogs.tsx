// Lists to pick from, questions, the folder browser and the notices: what VS Code's own quick pick, dialogs and
// notifications did. One at a time, over the page; Esc and a click beside it close it with null.
export type IconName = string;
export interface Item {
  value: string; label: string; about?: string; icon?: IconName; on?: boolean;
  buttons?: { icon: IconName; tip: string; danger?: boolean; press: () => void | Promise<void> }[];  // the list is drawn again after one
}
export interface Pick { title: string; hint?: string; items: Item[] | (() => Item[]); many?: string; empty?: string }  // many: the button that takes the ticked ones
export async function pick(_o: Pick): Promise<string[] | null> { return null; }
export async function confirm(_text: string, _yes: string, _danger = false): Promise<boolean> { return false; }
export async function askText(_o: { title: string; hint?: string; check?: (v: string) => string }): Promise<string | null> { return null; }
export async function pickFolder(_o: { title: string; yes: string }): Promise<string | null> { return null; }
export interface Notice { notice?: string; text: string; level?: "info" | "warn" | "error"; percent?: number | null; stop?: boolean; gone?: boolean }
export function notice(_n: Notice): void {}
export function mountDialogs(): void {}
