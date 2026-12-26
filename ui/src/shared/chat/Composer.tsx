import { createSignal } from "solid-js";
import type { JSX } from "@solidjs/web";
import { LineIcon } from "./icons";

/** What the owner of a composer can do with it from outside. */
export interface ComposerHandle {
  input: HTMLTextAreaElement;
  /** Puts the text in and sends it, as if the person had typed it. */
  sendText(text: string): void;
}

export interface ComposerProps {
  placeholder: string;
  disabled: boolean;
  /** Extra classes for the card, the text box and the send button. */
  cls: { card: string; input: string; send: string };
  onSend: (text: string) => void;
  handle: (h: ComposerHandle) => void;
  /** The row above the card, as high as the chat's mode switch. */
  top?: JSX.Element;
  /** Under the card. */
  children?: JSX.Element;
}

const MAX_HEIGHT = 140;

/** The composer card in its .composer-wrap. Enter sends, Shift+Enter is a new line; the box grows with its text. */
export function Composer(p: ComposerProps): JSX.Element {
  const [text, setText] = createSignal("");
  let input: HTMLTextAreaElement | undefined;
  function fit() {
    if (!input) return;
    input.style.height = "";
    if (input.value) input.style.height = Math.min(MAX_HEIGHT, input.scrollHeight) + "px";
  }
  function put(value: string) {
    if (input) input.value = value;
    setText(value);
  }
  function submit() {
    const value = input ? input.value.trim() : "";
    if (!value || p.disabled) return;
    p.onSend(value);
    put("");
    fit();
  }
  return <div class="composer-wrap">
    {p.top}
    <div class={["composer-card", p.cls.card]}>
      <textarea class={p.cls.input} rows="1" placeholder={p.placeholder} disabled={p.disabled}
        ref={(el) => { input = el; p.handle({ input: el, sendText: (t) => { put(t); submit(); } }); }}
        onInput={(e) => { setText(e.currentTarget.value); fit(); }}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }} />
      <div class="composer-bar">
        <button class={["icon-btn send-btn", p.cls.send, { ready: !p.disabled && !!text().trim() }]} data-tip="Send (Enter)" aria-label="Send" onClick={submit}>
          <LineIcon d="M3 8h9.5M8.5 4l4 4-4 4" w={2} />
        </button>
      </div>
    </div>
    {p.children}
  </div>;
}
