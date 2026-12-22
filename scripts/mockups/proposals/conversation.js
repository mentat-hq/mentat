// Proposal mockup (conversation.json): redraws the running turn as a conversation. Text here is example data.
window.__conversation = () => {
  const log = document.getElementById("log");
  const ask = log.querySelector(".msg.user");
  const chips = log.querySelector(".wchips");
  chips.closest(".msg").remove();
  document.body.classList.add("cv-on");
  log.classList.add("cv");
  const r = document.createElement("span");
  r.className = "msg-react"; r.textContent = "👍";
  ask.classList.add("reacted"); ask.appendChild(r);
  const add = (cls, html) => {
    const d = document.createElement("div");
    d.className = cls; d.innerHTML = html;
    log.appendChild(d);
    return d;
  };
  const svg = (d) => '<button><svg viewBox="0 0 16 16">' + d + "</svg></button>";
  const bar = '<div class="cv-bar"><span>18m</span>' +
    svg('<circle cx="8" cy="8" r="5.7"/><path d="M5.8 9.6a2.8 2.8 0 0 0 4.4 0M6.2 6.4v.1M9.8 6.4v.1"/>') +
    svg('<path d="M6.5 3.5 2.8 7.2l3.7 3.7M3 7.2h6.2a4 4 0 0 1 4 4v1"/>') +
    svg('<rect x="5.6" y="5.6" width="7.6" height="7.6" rx="1.6"/><path d="M10.4 3.4v-.1A1.4 1.4 0 0 0 9 2.8H4.3a1.5 1.5 0 0 0-1.5 1.5V9a1.4 1.4 0 0 0 .6 1.4"/>') +
    svg('<path d="m3 13 .6-2.8 7-7a1.5 1.5 0 0 1 2.2 2.2l-7 7Z"/>') +
    svg('<path d="M3.5 8h.1M8 8h.1M12.5 8h.1" stroke-width="2"/>') + "</div>";
  add("msg assistant", "I'll find out why those rows break, fix it, then add a test.");
  add("msg assistant", "Found it: values with a comma aren't quoted, so one value turns into two. I'm fixing that now.");
  add("msg user", "what have you changed so far?" + bar);
  add("msg assistant", "Only <code>export.py</code>. Values with commas are quoted now, and the test comes next.");
  add("msg assistant", "The new test failed twice, so I'm starting that step again.");
  add("msg assistant", "Some values also contain line breaks. Should I handle those too? If I don't hear back, I'll leave them out and say so." +
    '<div class="cv-opts"><button>Yes</button><button>No</button></div>');
  // Stands for a worker that waits: the line keeps its place, the dots stop.
  const chip = chips.querySelector(".wchip").cloneNode(true);
  chip.querySelector(".wc-meta").textContent = "2/4 · 44m";
  chip.querySelector(".wc-ind").remove();
  const card = add("cv-card", '<div class="wchips"></div><div class="n">Needs you</div>');
  card.firstChild.appendChild(chip);
  // Issue 660: drop the registry and owner, then shorten the middle, so the tag stays readable.
  const badge = document.getElementById("modelBadge");
  badge.textContent = badge.textContent.replace(/^.*\//, "").replace(/-Instruct-GGUF(?=:)/, "…");
  log.scrollTop = log.scrollHeight;
};
