// "Starting mentat", in the place of the model's name, until mentat is ready or says that the start failed.
import { hear } from "./host";

export function mountStarting(): void {
  const line = document.createElement("span"), body = document.body.classList;
  line.id = "starting";
  line.role = "status";
  hear("starting", (m) => {
    if (typeof m.text !== "string") return;
    line.textContent = m.text;
    document.querySelector(".model-line")?.append(line);
    body.add("starting");
  });
  const end = () => { line.remove(); body.remove("starting"); };
  hear("ready", end); hear("error", end);
  for (const type of ["info", "cancelled"]) hear(type, (m) => { if (m.gone) end(); });  // it ended before it was ready
}
