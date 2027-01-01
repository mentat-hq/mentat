import { createSignal } from "solid-js";
import type { ChatRow, ChatRows } from "../shared/chats";
import type { Msg } from "./host";

/** A card in the chat waits for the person. */
export const [waiting, setWaiting] = createSignal(false);
/** The panel's "chats" message (panel/views/Side.ts), checked field by field: it comes in untyped. */
export function asRows(m: Msg): ChatRows {
  const rows: ChatRow[] = [];
  for (const r of Array.isArray(m.rows) ? m.rows : [])
    rows.push({ id: String(r.id), title: String(r.title), on: r.on === true, head: String(r.head) });
  return { rows, waiting: m.waiting === true, busy: m.busy === true, ghost: m.ghost === true, faded: m.faded === true };
}
