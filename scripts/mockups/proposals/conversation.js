// Proposal mockup (conversation.json): redraws the running turn as a conversation. Text here is example data.
window.__conversation = () => {
  const log = document.getElementById("log");
  const ask = log.querySelector(".msg.user");
  log.querySelector(".wchips").closest(".msg").remove();
  const r = document.createElement("span");
  r.className = "msg-react"; r.textContent = "👍";
  ask.classList.add("reacted"); ask.appendChild(r);
  const add = (cls, html) => {
    const d = document.createElement("div");
    d.className = "msg " + cls; d.innerHTML = html;
    log.appendChild(d);
  };
  add("assistant", "I'll find out why those rows break, fix it, then add a test.");
  add("assistant", "Found it: values with a comma aren't quoted, so one value turns into two. I'm fixing that now.");
  add("user", "what have you changed so far?");
  add("assistant", "Only <code>export.py</code>. Values with commas are quoted now, and the test comes next.");
  add("assistant", "The new test failed twice, so I'm starting that step again.");
  add("assistant", "Some values also contain line breaks. Should I handle those too? If I don't hear back, I'll leave them out and say so." +
    '<div class="cv-opts"><button>Yes</button><button>Not now</button></div>');
  // The real bar refreshes itself every second, so the mockup draws a copy of it.
  const bar = document.querySelector(".live-status");
  const copy = bar.cloneNode(true);
  copy.querySelectorAll("[id]").forEach((e) => e.removeAttribute("id"));
  copy.removeAttribute("id");
  copy.querySelector(".live-act").textContent = "Fix CSV rows with commas";
  copy.querySelector(".live-act").classList.add("cv");
  const q = copy.querySelector(".live-quote");
  q.textContent = "2/4 · Needs you"; q.className = "live-quote cv-needs";
  copy.querySelector(".live-time").textContent = "44m";
  bar.style.display = "none";
  bar.after(copy);
  log.scrollTop = log.scrollHeight;
};
