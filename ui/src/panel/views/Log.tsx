import { render } from "@solidjs/web";
import { For, Match, Show, Switch } from "solid-js";
import { scroller } from "../../shared/chat";
import { byId, closest } from "../../shared/dom";
import { post } from "../host";
import type { Item } from "../store";
import { is, jobOf, s } from "../store";
import { openSplit } from "../jobs";
import { ApprovalCard, EditConfirm } from "./Cards";
import { JobLine } from "./JobLine";
import { LiveLine } from "./LiveLine";
import { NewLine, Reply, User } from "./Message";
import { hidePop } from "./StepPop";
import { SecretCard } from "./Secret";
import { WelcomeBox } from "./Welcome";
import { Foot, McpNote, ModeNote, ReplyHead, RewindNote, Summary } from "./Notes";
import { firstNew, mountFresh } from "../fresh";

export const log = byId("log");
/** The scroll area: it sticks to the end unless the person scrolls up, and the turn rail beside it. */
export const chat = scroller(log, { rail: byId("turnRail"), keep: () => firstNew() });  // fresh.ts is loaded after this file
export const scroll = chat.scroll;

/** A reply that began with "On it." and its worker's line has the "New" line below those. */
const hasSteps = (i: Item) => is(i, "reply") && (i.chips || !!i.ack);

function pick<K extends Item["k"]>(i: Item, k: K) { return is(i, k) ? i : undefined; }

const Entry = (p: { item: Item }) => (
  <Switch>
    <Match when={pick(p.item, "user")}>{(i) => <User item={i()} />}</Match>
    <Match when={pick(p.item, "reply")}>{(i) => <Reply item={i()} />}</Match>
    <Match when={p.item.k === "live"}><TurnLive /></Match>
    <Match when={pick(p.item, "error")}>{(i) => <div class="msg error">{i().text}</div>}</Match>
    <Match when={pick(p.item, "card")}>{(i) => <ApprovalCard item={i()} />}</Match>
    <Match when={pick(p.item, "confirm")}>{(i) => <EditConfirm item={i()} />}</Match>
    <Match when={pick(p.item, "head")}>{(i) => <ReplyHead item={i()} />}</Match>
    <Match when={pick(p.item, "foot")}>{(i) => <Foot item={i()} />}</Match>
    <Match when={pick(p.item, "mode")}>{(i) => <ModeNote item={i()} />}</Match>
    <Match when={pick(p.item, "secret")}>{(i) => <SecretCard item={i()} />}</Match>
    <Match when={pick(p.item, "mcp")}>{(i) => <McpNote text={i().text} />}</Match>
    <Match when={pick(p.item, "rewound")}>{(i) => <RewindNote text={i().text} />}</Match>
    <Match when={pick(p.item, "summary")}>{(i) => <Summary html={i().html} />}</Match>
  </Switch>
);

// Last in the chat while mentat works (issue 681): the running worker's line, then what it is doing now. It is added
// when the run starts and CSS draws it last (order: 1), so the newest message is still the log's last child.
const TurnLive = () => (
  <div id="turnLive" class={["turn-live", { needs: s.live.needs }]}>
    <For each={s.jobs.filter((j) => j.live)} keyed={(j) => j.id}>{(j) => <JobLine job={j()} />}</For>
    <LiveLine />
  </div>
);

function onClick(e: MouseEvent): void {
  const link = closest(e, ".file-link");
  if (link) {
    e.preventDefault();
    post({ type: "open_file", path: link.dataset.path, line: Number(link.dataset.line || 1) });
    return;
  }
  const full = closest(e, ".full-report"), job = full && jobOf(Number(full.dataset.job));
  if (job) { openSplit(job.id); return; }
  const btn = closest(e, ".copy-btn");
  if (!btn) return;
  const code = decodeURIComponent(btn.dataset.code || "");
  if (btn.matches(".run-code-btn")) { if (code) post({ type: "run_in_terminal", command: code }); return; }
  navigator.clipboard?.writeText(code).then(() => {
    btn.innerHTML = window.mentatMd.CHECK_SVG;
    setTimeout(() => { btn.innerHTML = window.mentatMd.COPY_SVG; }, 1200);
  });
}

export function mountLog(): void {
  render(() => <>
    <Show when={s.welcome}><WelcomeBox /></Show>
    <For each={s.log} keyed={(i) => i.id}>{(i) => <>
      <Show when={!hasSteps(i()) && i().fresh}>{(f) => <NewLine is={f()} />}</Show>
      <Entry item={i()} />
    </>}</For>
  </>, log);
  // The buttons in rendered markdown are plain HTML, so their clicks are read here.
  log.addEventListener("click", onClick);
  mountFresh();
  log.addEventListener("scroll", () => { if (s.pop) hidePop(); });
}
