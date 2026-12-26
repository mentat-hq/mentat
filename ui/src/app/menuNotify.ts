// The desktop's own notification while the page isn't in view, "(1)" before its title in the browser's tab, and word to the
// panel whether the person is looking (panel/fresh.ts, panel/notify.ts). extension.js did this with VS Code's window state.
import { notice } from "./Dialogs";
import { hear, local, tell } from "./host";
import type { Msg } from "./host";
import { base, isRec, recs, str } from "./menuData";

const LONG = 30000;  // a shorter run is over before the person is gone
let wanted = true;   // the setting "Desktop notification", as far as the page has heard
let running = false, began = 0, project = "", looking = true, missed = false, offered = false;
const away = (): boolean => document.hidden || !document.hasFocus();
const can = (): string => ("Notification" in window ? Notification.permission : "denied");

async function allow(): Promise<void> {  // only ever from a click
  if (can() === "default") await Notification.requestPermission();
  if (can() === "denied") notice({ level: "warn", text: "Your browser blocks mentat's notifications. Allow them in the site settings beside the address." });
}
/** ended: a run is over, which is no news when a queued message goes on with the next one. */
function news(text: string, ended: boolean): void {
  if (!away()) return;
  if (!document.title.startsWith("(1) ")) document.title = `(1) ${document.title}`;
  if (!wanted) return;
  missed = can() === "default";
  // The panel draws the notification. Later than this event, which the panel still has to hear: it asks whether a run goes on.
  queueMicrotask(() => tell({ type: "notify", title: ["mentat", project].filter(Boolean).join(" · "), text, ended }));
}
function look(): void {
  if (looking === !away()) return;
  looking = !looking;
  tell({ type: "looking", on: looking });
  if (!looking) return;
  document.title = document.title.replace(/^\(1\) /, "");
  if (!missed || offered || !wanted) return;
  offered = true;  // once: a no is a no until mentat starts again
  notice({ notice: "desktop", text: "mentat can tell you on the desktop when it needs you.", act: { label: "Turn on", press: () => { void allow(); } } });
}
/** What Settings says or sets about "Desktop notification". Turning it on is the click that asks the browser. */
export function notifySetting(m: Msg): void {
  if (!isRec(m.msg)) return;
  if (m.msg.type === "set" && m.msg.key === "notify") { wanted = m.msg.value === true; if (wanted) void allow(); }
  if (m.msg.type !== "state") return;
  const row = recs(m.msg.sections).flatMap((s) => recs(s.rows)).find((r) => r.key === "notify");
  if (row) wanted = row.value === true;
}

export function mountNotify(): void {
  local("task", (m) => { if (!running && !m.queued) began = Date.now(); running = true; return false; });  // only looked at
  local("show_chat", () => {});  // a click on the notification: the panel brings its window forward itself
  hear("ready", (m) => { project = base(str(m.root)); });
  hear("settings", notifySetting);
  hear("steered", () => { running = true; });
  for (const type of ["approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt"]) hear(type, () => news("mentat is waiting for your answer.", false));
  const over = (text: string, seen = false) => {
    const was = running;
    running = false;
    if (text && !seen && Date.now() - began >= LONG && (was || text === "mentat has finished.")) news(text, true);
  };
  hear("done", () => over("mentat has finished."));
  hear("error", () => over("mentat stopped with an error."));
  hear("cancelled", (m) => over("mentat stopped.", m.by !== "mentat"));  // the person stopped it: they know
  hear("ssh_job_end", (m) => {
    if (!away()) return;  // the Hosts tab shows it
    const ok = m.state === "done" && m.exit === 0, how = ok ? "finished" : m.state === "done" ? `failed (exit ${String(m.exit)})` : "stopped";
    const text = `Job on ${str(m.host)} ${how}: ${str(m.what).slice(0, 60)}`;
    notice({ level: ok ? "info" : "warn", text });
    news(text, false);
  });
  for (const type of ["focus", "blur", "load"]) window.addEventListener(type, look);
  // Not "visibilitychange": it also fires while the page unloads, and host.js then gives up the tab's key, so a reload ends the chat.
}
