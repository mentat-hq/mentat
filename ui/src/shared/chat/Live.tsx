import type { JSX } from "@solidjs/web";
import { LogoShapes } from "./Logo";

const Sigil = (p: { play?: string | undefined }) => <svg class="work-icon active" data-play={p.play || undefined} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="butt"><LogoShapes /></svg>;

export interface LiveProps {
  on: boolean;
  /** What it is doing. */
  act: string;
  /** What exactly. Undefined: no detail, `quote` is shown instead. */
  detail?: string | undefined;
  quote?: string | undefined;
  time: string;
  /** What the sigil plays: "code" or "still" while a model loads, "turn" or "fade" once it is ready (panel.css). */
  play?: string;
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
    {p.icon ?? <Sigil play={p.play} />}
    <div class="live-lines">
      <span class="live-act" id={p.ids?.act}>{p.act}</span>
      <span class={["live-quote", { detail: p.detail !== undefined }]} id={p.ids?.detail} data-tip={p.detail ?? p.quote}>{p.detail ?? p.quote}</span>
    </div>
    <span class="live-time" id={p.ids?.time}>{p.time}</span>
    <svg class="live-caret" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10l4-4 4 4" /></svg>
  </div>;
