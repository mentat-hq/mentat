// The tabs over the right side, on the Overview and the Context page: Overview (this chat, with what waits on you),
// Context (this folder) and Hosts (only with SSH hosts). Words show from 400 px (panel.css).
import { For, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { byId } from "../../shared/dom";
import { cxOpen } from "./Context";
import { hasHosts } from "./Hosts";
import { Icon } from "./OvParts";
import type { IconName } from "./OvParts";
import { badgeCount, ovOpen, waiting } from "./Overview";

type TabId = "ov" | "cx" | "hosts";
const TABS: readonly { tab: TabId; ico: IconName; name: string; open: () => void }[] = [
  { tab: "ov", ico: "inbox", name: "Overview", open: () => ovOpen() },
  { tab: "cx", ico: "cx", name: "Context", open: () => cxOpen() },
  { tab: "hosts", ico: "terminal", name: "Hosts", open: () => ovOpen("hosts") },
];

function tabKey(e: KeyboardEvent & { currentTarget: HTMLElement }): void {
  const by = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
  if (!by) return;
  const all = [...e.currentTarget.parentElement?.querySelectorAll<HTMLElement>(".tb") ?? []];
  e.preventDefault();
  all[(all.indexOf(e.currentTarget) + by + all.length) % all.length]?.click();
}

export const Tabs = (p: { on: TabId }): JSX.Element =>
  <For each={TABS.filter((t) => t.tab !== "hosts" || hasHosts())}>{(t) =>
    <button class={["tb", { on: p.on === t.tab }]} role="tab" aria-selected={p.on === t.tab ? "true" : "false"} tabindex={p.on === t.tab ? 0 : -1}
      data-tab={t.tab} aria-label={t.tab === "ov" && waiting() ? `${t.name}, ${waiting()} waiting on you` : t.name} data-tip={t.name} onClick={() => { if (p.on !== t.tab) t.open(); }} onKeyDown={tabKey}>
      <span class="ti"><Icon name={t.ico} w={1.4} /><Show when={t.tab === "ov" && waiting()}>{(n) => <span class="n">{badgeCount(n())}</span>}</Show></span>
      <span class="w">{t.name}</span></button>}</For>;

/** The keyboard goes to the tab that opened. */
export const focusTab = (page: "overview" | "cxPage"): void => { byId(page).querySelector<HTMLElement>(".tb.on")?.focus({ preventScroll: true }); };
