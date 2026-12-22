// Proposal mockup (scripts/mockups/proposals/slim-composer.json): the composer is one row until the text wraps,
// then grows a line at a time with the controls on their own row beneath. Not part of the extension.
(() => {
  const card = document.getElementById("composerCard");
  const ta = document.getElementById("input");
  const imgBar = document.getElementById("imgBar");
  const log = document.getElementById("log");
  if (!card || !ta || !imgBar || !log) return;
  const MAX_LINES = 8, MAX_SHARE = 0.4;
  let seen = "";
  const key = () => [ta.value, ta.placeholder, card.clientWidth, window.innerHeight, imgBar.classList.contains("has"),
    document.getElementById("modelBadge").textContent].join("\u0000");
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
    if (atEnd) log.scrollTop = log.scrollHeight;  // the chat stays at its end as the composer grows
    seen = key();
  }
  ta.addEventListener("input", fit);
  ta.addEventListener("keydown", fit);  // after the panel's own handler: Enter sent it, or Up/Down recalled a prompt
  document.getElementById("sendBtn").addEventListener("click", fit);
  // Anything else that sets the text (starters, edited queue items), a pasted image, a resize, another model.
  setInterval(() => { if (key() !== seen) fit(); }, 100);
  fit();
})();
