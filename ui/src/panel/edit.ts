import type { Ev } from "./events";
import { post } from "./host";
import { add, all, drop, itemEl, put, s } from "./store";

// Edit a sent message (Claude-app style, without version branches). The pencil turns the bubble into a small editor;
// sending it stops any running work, and the agent rewinds the chat (and its own memory) to before this message and
// rolls the worker's files back to how they were then (rewind.py). Then the edited text goes out as a new message. If
// files changed outside mentat since, the agent asks first (editConfirm).
export type EditCode = "ask" | "rollback" | "keep";

export const editBox = (): HTMLTextAreaElement | null =>
  (s.editing && itemEl.get(s.editing.id)?.querySelector<HTMLTextAreaElement>(".msg-edit-input")) || null;
function dropConfirm(): void { for (const c of all("confirm")) drop(c.id); }

export function startEdit(id: number): void {
  if (s.editing) cancelEdit();
  put((x) => { x.editing = { id, wait: false }; });
}
export function cancelEdit(): void {
  if (!s.editing) return;
  put((x) => { x.editing = null; });
  dropConfirm();
}
export function submitEdit(code: EditCode): void {
  const id = s.editing?.id, text = editBox()?.value.trim();
  if (!id || !text) return;
  const users = all("user"), index = users.findIndex((u) => u.id === id);
  put((x) => { if (x.editing) x.editing.wait = true; });
  post({ type: "edit_message", mid: users[index]?.mid || null, index, text, code });
}
export function editConfirm(ev: Ev<"edit_confirm">): void {
  dropConfirm();
  if (!s.editing) return;
  put((x) => { if (x.editing) x.editing.wait = false; });
  const id = add({ k: "confirm", ev, cancelled: false }, s.editing.id);
  itemEl.get(id)?.scrollIntoView({ block: "nearest" });
}
