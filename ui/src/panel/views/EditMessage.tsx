import { onSettled } from "solid-js";
import { cancelEdit, submitEdit } from "../edit";
import type { UserItem } from "../store";
import { s } from "../store";

/** The bubble while its text is being changed. The images above it go with the edited text. */
export const EditBox = (p: { item: UserItem }) => {
  let ta: HTMLTextAreaElement | undefined, go: HTMLButtonElement | undefined;
  const fit = () => {
    if (!ta || !go) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 220) + "px";
    go.disabled = !ta.value.trim();
  };
  onSettled(() => {
    if (!ta) return;
    ta.value = p.item.text;
    fit();
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
  });
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); cancelEdit(); }
    else if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submitEdit("ask"); }
  };
  return <>
    <textarea ref={(e) => { ta = e; }} class="msg-edit-input" rows={1} aria-label="Edit message" readonly={!!s.editing?.wait} onInput={fit} onKeyDown={onKey} />
    <div class="msg-edit-bar">
      <button class="msg-edit-btn" data-tip="Cancel" aria-label="Cancel" onClick={(e) => { e.stopPropagation(); cancelEdit(); }}>
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg></button>
      <button ref={(e) => { go = e; }} class="msg-edit-btn go" data-tip="Rerun from here" aria-label="Rerun from here" onClick={(e) => { e.stopPropagation(); submitEdit("ask"); }}>
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5 6.2 11.5 13 4.5" /></svg></button>
    </div>
  </>;
};
