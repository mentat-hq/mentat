"use strict";
// Markdown rendering shared by the chat panel and the worker transcript (both compiled from ui/src).
// No dependencies; sets window.mentatMd.
(function () {
  function escHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  const COPY_SVG = '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5A1.5 1.5 0 0 0 9 2H3.5A1.5 1.5 0 0 0 2 3.5V9a1.5 1.5 0 0 0 1.5 1.5h2"/></svg>';
  const CHECK_SVG = '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="var(--m-teal)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5 6.5 11.5 12.5 4.5"/></svg>';

  // A picture in the project: one path, no web address, no other computer's (\\host\share), no pattern such as *.png.
  // A click opens it (extension.js, _openFile).
  const PICTURE = /^(?![a-z][\w+.-]*:\/\/|[\\/]{2})[^\s"'<>&*?|=\x00]+\.(?:png|jpe?g|gif|webp|bmp)$/i;
  const pictureLink = (file, name) => '<a class="file-link" data-path="' + file + '">' + name + "</a>";

  // Splits text into quoted ("> ") and plain stretches, so a quote is drawn on its own: a list or a code block inside
  // it can't reach the text after it. Lines in a plain code block are never quotes.
  function splitQuotes(text) {
    const out = [];
    let fence = false;
    for (const ln of String(text || "").split("\n")) {
      const quote = !fence && /^>(?: |$)/.test(ln);
      if (!quote && ln.startsWith("```")) fence = !fence;
      const last = out[out.length - 1];
      const t = quote ? ln.replace(/^> ?/, "") : ln;
      if (last && last.quote === quote) last.text += "\n" + t; else out.push({ quote, text: t });
    }
    return out;
  }
  const ownWords = (text) => splitQuotes(text).filter((p) => !p.quote).map((p) => p.text).join("\n").trim();

  function renderMarkdown(md, streaming) {
    const stretches = splitQuotes(md);
    if (stretches.some((p) => p.quote)) {
      return stretches.map((p) => p.quote ? '<div class="md-quote">' + renderMarkdown(p.text.trim(), false) + "</div>"
        : renderMarkdown(p.text.replace(/^\n+|\n+$/g, ""), streaming)).join("");
    }
    let text = md.replace(/^\n+/, "");
    if (streaming) {
      // Hold back an incomplete trailing pipe-table header/row until complete
      text = text.replace(/(?:^|\n)\|[^\n]*(?:\n\|[^\n]*)?$/, (m) => {
        // Only hold back if it's an incomplete table start or partial trailing row
        return m.endsWith("\n") && m.split("\n").length > 3 ? m : "";
      });
      // Auto-close an in-progress fenced code block so it renders styled immediately
      const fences = (text.match(/```/g) || []).length;
      if (fences % 2 === 1) text += "\n```";
    }
    const parts = text.split(/(```[\s\S]*?```)/g);
    return parts.map((part) => {
      if (part.startsWith("```") && part.endsWith("```")) {
        const inner = part.slice(3, -3);
        const nl = inner.indexOf("\n");
        const lang = nl >= 0 ? inner.slice(0, nl).trim() : "";
        const code = nl >= 0 ? inner.slice(nl + 1) : inner;
        const isSh = /^(bash|sh|shell|zsh)$/i.test(lang);
        const runBtn = isSh ? '<button class="copy-btn run-code-btn" data-tip="Copy for a terminal" data-code="' + encodeURIComponent(code.trim()) + '">▶</button>' : "";
        return '<div class="code-block"><div class="code-header"><span>' + escHtml(lang || "code")
          + '</span><span style="display:inline-flex;gap:4px;">' + runBtn
          + '<button class="copy-btn" data-tip="Copy code" data-code="' + encodeURIComponent(code) + '">' + COPY_SVG + '</button></span></div><pre>'
          + escHtml(code) + "</pre></div>";
      }
      const codes = [];
      const keep = (h) => "\x00CODE" + (codes.push(h) - 1) + "\x00";
      let s = escHtml(part)
        .replace(/`([^`]+)`|!?\[([^\]\n]*)\]\(([^()\s]+)\)/g, (all, c, name, file) => c
          ? keep("<code>" + (PICTURE.test(c) ? pictureLink(c, c) : c) + "</code>")
          : PICTURE.test(file) ? keep(pictureLink(file, name.replace(/`/g, "") || file)) : all);
      s = s.replace(/(^\|.+\|$\n^\|[\s:|-]+\|$\n(?:^\|.+\|$\n?)+)/gm, (tbl) => {
        const rows = tbl.trim().split("\n").map((r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
        const head = "<tr>" + rows[0].map((c) => "<th>" + c + "</th>").join("") + "</tr>";
        const body = rows.slice(2).map((r) => "<tr>" + r.map((c) => "<td>" + c + "</td>").join("") + "</tr>").join("");
        return '<div class="table-wrap"><table><thead>' + head + "</thead><tbody>" + body + "</tbody></table></div>";
      });
      s = s
        .replace(/^ {0,3}(#{1,6}) +(.+?)[ #]*$/gm, (_, h, t) => "<h" + h.length + ">" + t + "</h" + h.length + ">")
        .replace(/^ {0,3}([-*_])(?: *\1){2,} *$/gm, "\x00HR\x00")
        .replace(/^( *)([-*+]|\d{1,3}[.)]) +(.+)$/gm, (_, ind, mk, t) =>
          '<div class="li" style="margin-left:' + (Math.min(ind.length, 12) * 0.6) + 'em"><span class="li-mk">'
          + (/\d/.test(mk) ? mk : "\u2022") + "</span><span>" + t + "</span></div>")
        .replace(/(<div class="li"[^\n]*<\/div>)\n/g, "$1")
        .replace(/<\/h([1-6])>\n+/g, "</h$1>")
        .replace(/\n*\x00HR\x00\n*/g, "<hr>")
        .replace(/\*\*([^\*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*(?=\S)([^\*\n]*?\S)\*/g, "<em>$1</em>")
        .replace(/\b([\w./-]+\.(?:py|ts|tsx|js|jsx|json|md|yml|yaml|sh|sql|css|html)):(\d+)\b/g,
          '<a class="file-link" data-path="$1" data-line="$2">$1:$2</a>')
        .replace(/\x00CODE(\d+)\x00/g, (_, i) => codes[Number(i)]);
      return s;
    }).join("");
  }

  window.mentatMd = { escHtml, renderMarkdown, ownWords, COPY_SVG, CHECK_SVG };
})();
