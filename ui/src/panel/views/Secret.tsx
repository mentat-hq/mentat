import { For, Show } from "solid-js";
import type { Ev } from "../events";
import type { Item, Secret } from "../store";
import { add, s } from "../store";
import { scroll } from "./Log";

// A commit or push that mentat did not run, because a line in it looks like a secret (issue 373). Nothing to answer.

/** Trying the same again adds no second card to the same turn. */
export function onSecret(ev: Ev<"secret_found">): void {
  const turn = s.log.slice(s.log.findLastIndex((i) => i.k === "user") + 1);
  const last = turn.findLast((i) => i.k === "secret");
  if (last && JSON.stringify(last.found) === JSON.stringify(ev.found)) return;
  add({ k: "secret", found: ev.found, more: ev.more });
  scroll();
}

const Row = (p: { at: Secret }) => {
  const cut = () => p.at.file.lastIndexOf("/") + 1;
  return (
    <div class="secret-row">
      <a class="file-link" role="link" tabindex="0" data-path={p.at.file} data-line={p.at.line} data-tip={p.at.commit ? "commit " + p.at.commit : undefined}>
        <Show when={cut()}><span class="secret-dir">{p.at.file.slice(0, cut())}</span></Show><span class="secret-name">{p.at.file.slice(cut())}</span><span class="secret-line">{":" + p.at.line}</span></a>
      <span class="secret-rule" data-tip={p.at.rule}>{p.at.rule.replace(/-/g, " ")}</span>
    </div>
  );
};

export const SecretCard = (p: { item: Extract<Item, { k: "secret" }> }) => (
  <div class="card secret-card">
    <div class="secret-title">
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="5" cy="11" r="2.8" /><path d="M7 9 13.2 2.8M9.4 6.6l1.8 1.8M11.6 4.4l1.6 1.6" /></svg>
      {p.item.found.some((f) => f.commit) ? "Secret in a commit, not pushed" : "Secret found, not committed"}</div>
    <For each={p.item.found} keyed={false}>{(f) => <Row at={f()} />}</For>
    <Show when={p.item.more}><div class="secret-rule">{"+" + p.item.more + " more"}</div></Show>
  </div>
);
