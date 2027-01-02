import { byId } from "../../shared/dom";
import { gilbOn, type Mood } from "../../shared/gilb";
import { ovPending, put, s } from "../store";

/** While a model loads, the logo plays that, so Gilb rests. Else the run says it, and after it how it ended. */
function mood(): Mood {
  if (s.busy && s.stopping) return "rest";
  if (ovPending().length || (s.busy && s.live.needs)) return "needs";
  if (s.busy) return s.live.play ? "rest" : "work";
  const last = s.log.findLast((i) => i.k === "error" || i.k === "foot" || i.k === "user");
  if (last?.k === "error" || (last?.k === "foot" && last.cls === "unfinished")) return "failed";
  return last?.k === "foot" && !last.cls ? "done" : "rest";
}

/** Gilb on the message box. Without room there, the small logo turns as before (LiveLine.tsx). */
export function mountGilb(): void {
  const right = document.querySelector(".status-cluster"), left = document.querySelector(".mode-seg");
  if (right && left) gilbOn(byId("gilb"), { mood, seat: 108, left, right, hides: (m) => m !== "needs" && m !== "failed", fits: (room) => {
    document.body.classList.toggle("gilb-on", room);
    if (s.gilb !== room) put((x) => { x.gilb = room; });
  } });
}
