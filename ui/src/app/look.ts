// Whether the person is looking at the page: for the panel's "New" line (panel/fresh.ts), and "(1)" before the title in the
// browser's tab when something came meanwhile. mentat itself sends the desktop's notification (page/host.js tells it "seen").
import { hear, tell } from "./host";

const LONG = 30000;  // a shorter run is over before the person is gone
let looking = true, running = false, began = 0;
const away = (): boolean => document.hidden || !document.hasFocus();
function news(): void { if (away() && !document.title.startsWith("(1) ")) document.title = `(1) ${document.title}`; }
function look(): void {
  if (looking === !away()) return;
  looking = !looking;
  tell({ type: "looking", on: looking });
  if (looking) document.title = document.title.replace(/^\(1\) /, "");
}

/** A message went to mentat: from now on it works. */
export function runs(): void { if (!running) began = Date.now(); running = true; }
export function mountLook(): void {
  for (const type of ["steered", "run_start"]) hear(type, runs);
  for (const type of ["approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt", "ssh_job_end"]) hear(type, news);
  for (const type of ["done", "error", "cancelled"]) hear(type, () => { if (running && Date.now() - began >= LONG) news(); running = false; });
  for (const type of ["focus", "blur", "load"]) window.addEventListener(type, look);
}
