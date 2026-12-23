// Proposal mockup (full-screen.json): the left pane. Only things mentat has: new chat, ghost chat, search and list of
// past chats, Overview, Settings. The chat titles are example data.
(() => {
  const S = (d) => '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
  const row = (icon, text, end, cls) => '<button class="fs-row' + (cls || "") + '">' + (icon ? S(icon) : "") + "<span>" + text + "</span>" + (end || "") + "</button>";
  const pane = document.createElement("nav");
  pane.className = "fs-pane";
  const SIDE = '<rect x="2" y="2.8" width="12" height="10.4" rx="1.8"/>';
  pane.innerHTML = '<div class="fs-top"></div>'
    + row('<path d="M8 3v10M3 8h10"/>', "New chat")
    + row('<circle cx="7" cy="7" r="4.4"/><path d="m10.3 10.3 3.2 3.2"/>', "Search chats")
    + row('<path d="M3 13.5V7.8a5 5 0 0 1 10 0v5.7c-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0-.8.8-1.7.8-2.5 0z"/><path d="M6.3 7.6v.6M9.7 7.6v.6" stroke-width="1.8"/>', "Ghost chat")
    + row('<path d="M2.5 9.5 4.2 3.5h7.6l1.7 6"/><path d="M2.5 9.5h3.2l.9 1.6h2.8l.9-1.6h3.2v3.5h-11z"/>', "Overview", '<span class="n"></span>')
    + '<div class="fs-list"><div class="fs-h">Today</div>' + row("", "Fix calc.py and add median", "", " on") + row("", "Explain calc.py") + row("", "Why does average fail on []?")
    + '<div class="fs-h">Yesterday</div>' + row("", "Write tests for the shop cart") + row("", "Rename prices to price_list") + row("", "Review my last commit")
    + '<div class="fs-h">Earlier</div>' + row("", "Summarize this project") + row("", "Set up the pre-commit hook") + "</div>"
    + '<div class="fs-foot">' + row('<circle cx="8" cy="8" r="2"/><path d="M8 1.8v1.7M8 12.5v1.7M1.8 8h1.7M12.5 8h1.7M3.6 3.6l1.2 1.2M11.2 11.2l1.2 1.2M3.6 12.4l1.2-1.2M11.2 4.8l1.2-1.2"/>', "Settings") + "</div>";
  document.body.appendChild(pane);
  // The three hide/show buttons never move: left pane top left, right pane and its full width top right.
  const corner = (cls, html) => { const d = document.createElement("div"); d.className = "fs-corner " + cls; d.innerHTML = html; document.body.appendChild(d); };
  corner("l", "<button>" + S(SIDE + '<path d="M6.2 2.8v10.4"/>') + "</button>");
  corner("r", '<button class="fs-wide">' + S('<path d="M9.5 3H13v3.5M13 3 9 7M6.5 13H3V9.5M3 13l4-4"/>') + "</button><button>" + S(SIDE + '<path d="M9.8 2.8v10.4"/>') + "</button>");
  document.body.classList.add("fs");
})();
