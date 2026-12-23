// Allowed commands manager (mentat.allowCommands): the popover over the message box.
import { createSignal, flush, For } from "solid-js";
import { render } from "@solidjs/web";
import { byId } from "../../shared/dom";
import { post } from "../host";
import { closeUsage, fitPop, focusInput } from "../store";

// Looked up when used: the worker's own page loads this file too, and has none of them.
const allowPop = () => byId("allowPop"), allowTags = () => byId("allowTags"), allowStatus = () => byId("allowStatus");
const allowInput = () => byId("allowInput", HTMLInputElement);
const FLASH_MS = 700;

const [items, setItems] = createSignal<string[]>([]);
function show(list: string[]): void { setItems(list); flush(); byId("allowCount").textContent = String(list.length); }

function save(list: string[], note: string): void {
  show(list);
  allowStatus().textContent = note + " · saving…";
  allowStatus().classList.remove("saved");
  post({ type: "set_allow", items: list });
}
function add(): void {
  const have = items(), fresh: string[] = [];
  for (const raw of allowInput().value.split(/[\n,]/)) {
    const c = raw.trim().replace(/\s+/g, " ");
    if (!c) continue;
    const tag = have.includes(c) ? allowTags().children[have.indexOf(c)] : undefined;
    if (tag) { tag.classList.add("flash"); tag.scrollIntoView({ block: "nearest" }); setTimeout(() => tag.classList.remove("flash"), FLASH_MS); }
    else if (!fresh.includes(c)) fresh.push(c);
  }
  allowInput().value = "";
  allowInput().focus();
  if (!fresh.length) return;
  save([...have, ...fresh], "Added " + fresh.join(", "));
  allowTags().scrollTop = allowTags().scrollHeight;
}

/** The list as the settings have it. */
export function onAllowList(ev: { items: string[]; pending?: boolean }): void {
  const wasSaving = /saving…$/.test(allowStatus().textContent || "");
  show(ev.items.slice());
  if (!wasSaving) return;
  allowStatus().textContent = ev.pending ? "Saved · applies next turn" : "Saved";
  allowStatus().classList.add("saved");
}
export function openAllow(): void {
  closeUsage();
  allowStatus().textContent = "";
  allowStatus().classList.remove("saved");
  allowPop().classList.add("open");
  fitPop(allowPop());
  setTimeout(() => allowInput().focus(), 0);
}
const close = (): void => allowPop().classList.remove("open");

export function mountAllowed(): void {
  render(() => <For each={items()} fallback={<span class="al-empty">No extra commands yet.</span>}>{(cmd, i) => <span class="al-tag" data-tip={cmd}>
    <span>{cmd}</span>
    <button data-tip={"Remove " + cmd} aria-label={"Remove " + cmd} onClick={(e) => { e.stopPropagation(); save(items().filter((_, at) => at !== i()), "Removed " + cmd); }}>
      <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8" /></svg></button>
  </span>}</For>, allowTags());
  show([]);
  byId("allowAddBtn").onclick = add;
  allowInput().addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } });
  byId("allowClose").onclick = close;
  byId("allowAll").onclick = () => post({ type: "open_settings" });
  allowPop().addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", close);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && allowPop().classList.contains("open")) { close(); focusInput(); } });
}
