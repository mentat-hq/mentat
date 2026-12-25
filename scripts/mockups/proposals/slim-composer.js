// Proposal mockup: the composer is one row until the text wraps, then grows a line at a time with the buttons on
// their own row beneath. The model pill sits outside the box, in one place whatever the box does:
// in the mode strip, or under the box with slim-composer-below.js, as conversation.json draws it. Not part of the extension.
(() => {
  const card = document.getElementById("composerCard");
  const ta = document.getElementById("input");
  const imgBar = document.getElementById("imgBar");
  const log = document.getElementById("log");
  const pill = document.getElementById("serverBtn");
  const cluster = document.querySelector(".mode-strip > .status-cluster");
  if (!card || !ta || !imgBar || !log || !pill || !cluster) return;
  if (document.body.classList.contains("model-below")) {
    const line = document.createElement("div");
    line.className = "model-line";
    line.append(pill);
    card.after(line);
  } else cluster.before(pill);
  // Each menu opens just above its button, kept 8px inside the panel's edges.
  function place(btn, menu) {
    if (!menu.classList.contains("open")) return;
    const wrap = menu.offsetParent.getBoundingClientRect(), b = btn.getBoundingClientRect();
    const left = btn === pill ? b.right - wrap.left - menu.offsetWidth : b.left - wrap.left;
    menu.style.left = Math.max(8, Math.min(left, wrap.width - menu.offsetWidth - 8)) + "px";
    menu.style.bottom = wrap.bottom - b.top + 6 + "px";
    menu.style.maxHeight = b.top - 14 + "px";  // in a short panel the list scrolls instead of leaving it
  }
  const placeMenus = () => {
    place(pill, document.getElementById("modelMenu"));
    place(document.getElementById("addCtxBtn"), document.getElementById("ctxMenu"));
  };
  pill.addEventListener("click", placeMenus);  // after the panel's own handlers, which open the menus
  document.getElementById("addCtxBtn").addEventListener("click", placeMenus);
  const MAX_LINES = 8, MAX_SHARE = 0.4;
  let seen = "";
  const key = () => [ta.value, ta.placeholder, card.clientWidth, window.innerHeight, imgBar.classList.contains("has")].join("\u0000");
  function fit() {
    if (ta.placeholder.startsWith("Ask mentat")) ta.placeholder = "Ask mentat...";
    const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 4;
    const top = ta.scrollTop, line = parseFloat(getComputedStyle(ta).lineHeight);
    // Always measured in the one-row width, so the layout never flips back and forth on the same text.
    card.classList.add("slim");
    ta.classList.remove("capped");
    ta.style.height = "";
    const oneRow = !imgBar.classList.contains("has") && (!ta.value || ta.scrollHeight < ta.clientHeight + line / 2);
    if (!oneRow) {
      card.classList.remove("slim");
      ta.style.height = "0px";
      const cs = getComputedStyle(ta), pad = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
      const cap = Math.floor(Math.min(MAX_LINES * line + pad, window.innerHeight * MAX_SHARE));
      ta.classList.toggle("capped", ta.scrollHeight > cap + 1);
      ta.style.height = Math.min(ta.scrollHeight, cap) + "px";
      ta.scrollTop = top;
    }
    placeMenus();
    if (atEnd) log.scrollTop = log.scrollHeight;  // the chat stays at its end as the composer grows
    seen = key();
  }
  ta.addEventListener("input", fit);
  ta.addEventListener("keydown", fit);  // after the panel's own handler: Enter sent it, or Up/Down recalled a prompt
  document.getElementById("sendBtn").addEventListener("click", fit);
  // Anything else that sets the text (starters, edited queue items), a pasted image, a resize.
  setInterval(() => { if (key() !== seen) fit(); }, 100);
  fit();
})();
