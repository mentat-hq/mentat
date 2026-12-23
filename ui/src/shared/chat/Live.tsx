import type { JSX } from "@solidjs/web";

const Sigil = () => <svg class="work-icon active" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="butt"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17" /><path d="M2 17 H14 Q17 17 17 14 V7" /></g></svg>;

export interface LiveProps {
  on: boolean;
  /** What it is doing. */
  act: string;
  /** What exactly. Undefined: no detail, `quote` is shown instead. */
  detail?: string | undefined;
  quote?: string | undefined;
  time: string;
  /** Drawn instead of mentat's sigil. */
  icon?: JSX.Element;
  ids?: { box: string; act: string; detail: string; time: string };
  /** Set only while the line leads somewhere: it is a button then. */
  button?: boolean;
  onClick?: () => void;
}

/** The one-line live status: icon, what it is doing, detail, time. A fixed-height line, so nothing reflows. */
export const Live = (p: LiveProps): JSX.Element =>
  <div class={["live-status", { on: p.on }]} id={p.ids?.box} role={p.button ? "button" : undefined} tabindex={p.button ? 0 : undefined}
    onClick={() => p.onClick?.()} onKeyDown={(e) => { if (e.key === "Enter") p.onClick?.(); }}>
    {p.icon ?? <Sigil />}
    <div class="live-lines">
      <span class="live-act" id={p.ids?.act}>{p.act}</span>
      <span class={["live-quote", { detail: p.detail !== undefined }]} id={p.ids?.detail} data-tip={p.detail ?? p.quote}>{p.detail ?? p.quote}</span>
    </div>
    <span class="live-time" id={p.ids?.time}>{p.time}</span>
    <svg class="live-caret" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10l4-4 4 4" /></svg>
  </div>;
