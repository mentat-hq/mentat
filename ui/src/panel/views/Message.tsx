import { createMemo, For, Show } from "solid-js";
import { nodes } from "../../shared/dom";
import { Markdown } from "../../shared/Markdown";
import { ownText, plain } from "../chat";
import type { Job, ReplyItem, UserItem } from "../store";
import { itemEl, s } from "../store";
import { CHART_ICON, nameOf } from "../../shared/charts";
import { LineIcon } from "../../shared/chat/icons";
import { post } from "../host";
import { imgSrc, openLightbox } from "./Attach";
import { EditBox } from "./EditMessage";
import { stepLine } from "../jobs";
import { JobLine } from "./JobLine";
import { MessageBar, stamp } from "./MessageBar";
import { PickQuote } from "./PickQuote";

const { renderMarkdown } = window.mentatMd;

const Images = (p: { images: string[] }) => (
  <Show when={p.images.length}>
    <div class="msg-imgs">
      <For each={p.images} keyed={false}>{(b) => <img class="msg-img" alt="pasted image" src={imgSrc(b())} onClick={() => openLightbox(imgSrc(b()))} />}</For>
    </div>
  </Show>
);

// The conductor's react tool: an emoji pinned to the corner of a person's bubble instead of a reply. Each one has a
// fixed meaning (orchestrator.REACTIONS), shown in a small themed hint on hover or focus.
const REACTION_MEANINGS: Record<string, string> = {
  "👀": "Seen it, looking into it",
  "👍": "Got it, working on it",
  "✅": "Done, nothing more needed",
  "✋": "Stopped, as you asked",
};
const meaning = (emoji: string) => REACTION_MEANINGS[emoji.replace(/\uFE0F/g, "")];

export const User = (p: { item: UserItem }) => {
  const editing = () => s.editing?.id === p.item.id;
  return (
    <div ref={(e) => { itemEl.set(p.item.id, e); }} data-mid={p.item.mid || undefined} data-turn={p.item.quotes ? p.item.said : undefined}
      class={["msg user", { "img-only": !p.item.text && p.item.images.length > 0, editing: editing(), "edit-wait": editing() && !!s.editing?.wait }]}
      onPointerOver={(e) => stamp(e.currentTarget, p.item)} onFocusIn={(e) => stamp(e.currentTarget, p.item)}>
      <Images images={p.item.images} />
      <Show when={!editing()} fallback={<EditBox item={p.item} />}>
        {nodes(p.item.html)}
        <Show when={p.item.text.trim()}><MessageBar id={p.item.id} text={p.item.text.trim()} sent={true} /><PickQuote id={p.item.id} /></Show>
        <Show when={p.item.reaction}>
          <span class="msg-react" role="img" data-tip={meaning(p.item.reaction)} tabindex={meaning(p.item.reaction) ? 0 : undefined}
            aria-label={meaning(p.item.reaction) || "Reaction " + p.item.reaction}>{p.item.reaction}</span>
        </Show>
      </Show>
    </div>
  );
};

const StepLine = (p: { job: Job; ack: string }) => {
  const ack = createMemo(() => plain(renderMarkdown(p.ack, false)).trim());
  const line = createMemo(() => stepLine(p.job, ack()));
  const cut = (e: PointerEvent & { currentTarget: HTMLElement }) => {  // the tip only says what the row cuts off
    const el = e.currentTarget;
    if (el.scrollWidth > el.clientWidth) el.dataset.tip = line(); else delete el.dataset.tip;
  };
  return <div class="ack step" onPointerOver={cut}>{line()}</div>;
};

/** What stands below it came while the person was away (fresh.ts). */
export const NewLine = (p: { is: "new" | "seen" }) => <div class={["new-line", { seen: p.is === "seen" }]} role="separator" aria-label="New">New</div>;

export const Reply = (p: { item: ReplyItem }) => (
  <div class="msg assistant" ref={(e) => { itemEl.set(p.item.id, e); }}
    onPointerOver={(e) => stamp(e.currentTarget, p.item)} onFocusIn={(e) => stamp(e.currentTarget, p.item)}>
    <Show when={p.item.ack}>
      <Show when={s.jobs.findLast((j) => j.home === p.item.id)} fallback={<div class="ack" innerHTML={renderMarkdown(p.item.ack, false)} />}>
        {(j) => <StepLine job={j()} ack={p.item.ack} />}
      </Show>
    </Show>
    <Show when={p.item.chips}>
      <div class="wchips"><For each={s.jobs.filter((j) => j.home === p.item.id && !j.live)} keyed={(j) => j.id}>{(j) => <JobLine job={j()} />}</For></div>
    </Show>
    <Show when={(p.item.chips || !!p.item.ack) && p.item.fresh}>{(f) => <NewLine is={f()} />}</Show>
    {nodes(p.item.html)}
    <Show when={p.item.body !== null}><Markdown html={p.item.body ?? ""} /></Show>
    <Show when={p.item.charts?.length}><div class="ch-chips"><For each={p.item.charts ?? []}>{(c) =>
      <button type="button" class="ch-chip" onClick={() => post({ type: "chart_show", chart: c })}><LineIcon d={CHART_ICON} w={1.4} /><span>{nameOf(c)}</span></button>}</For></div></Show>
    <Show when={p.item.settled && ownText(p.item)}>{(text) => <MessageBar id={p.item.id} text={text()} sent={false} />}</Show>
    <PickQuote id={p.item.id} />
  </div>
);
