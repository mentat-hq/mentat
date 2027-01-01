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
  const pictureLink = (file, name) => '<a class="file-link" role="link" tabindex="0" data-path="' + file + '">' + name + "</a>";

  // A file with a line: a.py:42, a.py:42-50, a.py:42:7. In backticks a path with a folder needs no line, nor does the
  // name of a file that mentat worked with.
  const EXT = "(?:py|ipynb|ts|tsx|mts|cts|js|jsx|mjs|cjs|vue|svelte|json|jsonl|md|yml|yaml|toml|ini|cfg|conf|txt|csv|tsv|xml|sh|ps1|bat|sql|css|scss|html|go|rs|c|h|cc|cpp|hpp|java|kt|rb|php|cs|swift|lua|r|jl|jsl|st)";
  const FILE = "(?:\\.{0,2}\\/)?(?:[\\w.-]+\\/)*(?:[\\w.-]+\\." + EXT + "|Dockerfile|Makefile)";
  const LINE = ":(\\d{1,6})(?::\\d{1,6}|-\\d{1,6})?";
  const FILES = new RegExp("(?<![\\w/\\\\.:~@-])(" + FILE + ")" + LINE + "(?![\\w/]|[:-]\\d)", "g");
  const ONE_FILE = new RegExp("^(" + FILE + ")(?:" + LINE + "|#L(\\d{1,6})(?:-L?\\d{1,6})?)?$");  // models write a.py#L42 too
  const attr = (s) => escHtml(s).replace(/"/g, "&quot;");
  // The project files that mentat worked with in this chat, by name: a name alone leads to the one file that has it.
  let paths = [];
  const byName = new Map();  // "" once two files share the name
  function addFile(path) {
    if (paths.includes(path)) return;
    paths.push(path);
    const name = path.slice(path.lastIndexOf("/") + 1);
    byName.set(name, byName.has(name) ? "" : path);
  }
  function setFiles(all) { paths = []; byName.clear(); all.forEach(addFile); }
  const fileLink = (file, line, name) => {
    const known = byName.get(file) || file;
    return '<a class="file-link" role="link" tabindex="0" data-path="' + attr(known) + '"' + (line ? ' data-line="' + line + '"' : "")
      + (known !== file ? ' data-tip="' + attr(known) + '"' : "") + ">" + name + "</a>";
  };
  function oneFile(text, name) {
    const m = ONE_FILE.exec(text);
    return m && !text.startsWith("//") ? fileLink(m[1], m[2] || m[3], name) : "";
  }

  // A web address, as escHtml left it. "" when it isn't a plain one: a name before an @, another alphabet or a bare number
  // as the site, a quote (it would end the attribute), mentat's own page.
  function web(text) {
    if (/&[lg]t;/.test(text)) return "";
    const url = text.replace(/&amp;/g, "&");
    const m = /^https?:\/\/([a-z0-9.-]+)(:\d+)?(?=[/?#]|$)[!#-;=?-~]*$/i.exec(url);
    if (!m || url.length > 2000 || /["'`\\]/.test(url)) return "";
    const site = m[1].toLowerCase(), own = /^(?:localhost|127\.0\.0\.1)$/.test(site);
    if (/(?:^|\.)xn--/.test(site) || !(own ? m[2] : /\.[a-z]{2,}$/.test(site) && !site.endsWith(".localhost"))) return "";
    try { const u = new URL(url); if (u.hostname !== site || u.username || u.host === globalThis.location?.host) return ""; } catch { return ""; }
    return own ? "own" : site;
  }
  const webLink = (url, shown) => '<a class="web-link" href="' + url + '">' + shown + "</a>";
  /** An address in the text: a link that shows all of it, and what follows it in the sentence. */
  function address(text) {
    const stop = text.search(/&(?:lt|gt);/);
    let to = stop < 0 ? text.length : stop, open = 0;
    for (let i = 0; i < to; i++) open += text[i] === "(" ? 1 : text[i] === ")" ? -1 : 0;
    for (; to; to--) {  // a full stop belongs to the sentence, and so does a bracket that began before the address
      if (text[to - 1] === ")" && open < 0) open++;
      else if (!".,;:!?*_".includes(text[to - 1])) break;
    }
    const end = text.slice(0, to);
    return [web(end) ? webLink(end, end) : end, text.slice(end.length)];
  }
  // PR #12, issue #7: only ever in the project's own repository, never one that some page named (repolinks.py). Its name
  // stands behind the words until it is a trusted site, since a command could have written the remote.
  const NUMBERED = /(?<![\w\/#-])(PR|pull request|issue) #([1-9]\d{0,6})(?![\w-])(?! (?:in|of|from|at|on) (?!(?:this|the|our|your|main|github)\b))/gi;
  // "numpy PR #12" is numpy's. So right before the words stands nothing, a mark, or a word that can't name a project.
  const PLAIN = /(?:^|[^\p{L}\p{N}_\s\x00/@-]|(?<![\p{L}\p{N}_./@-])(?:a|after|also|an|and|as|because|before|by|closed|closes|created|draft|during|fix|fixed|fixes|for|from|in|into|is|merge|merged|my|new|of|on|open|opened|or|our|per|refs|resolved|resolves|see|since|than|that|the|this|to|until|via|was|with|your))\s*$/iu;
  let repo = null;
  function setRepo(r) { repo = r && /^github\.com\/[\w-]+\/(?!\.+$)[\w.-]+$/.test(r.site) ? r : null; }
  function numbered(all, word, n, at, text) {
    const lead = text.slice(Math.max(0, at - 200), at).replace(/<\/?(?:strong|em)>/g, "").replace(/<[^>]*>/g, "\n");
    if (!repo || !PLAIN.test(lead.slice(lead.lastIndexOf("\n") + 1))) return all;
    const link = webLink("https://" + repo.site + (/^issue$/i.test(word) ? "/issues/" : "/pull/") + n,
      all + (repo.sure ? "" : ' <span class="link-site">' + repo.site + "</span>"));
    return repo.sure ? link.replace("<a ", '<a data-tip="' + repo.site + '" ') : link;
  }
  const HIDDEN = /[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/g;  // could turn the site around or split its name
  /** [words](address): the words hide where it goes, so the site stands behind them. "" when they may not: a long
   *  address could carry something out, and words that name a site could name another one. */
  function named(words, url) {
    const site = web(url), same = words.toLowerCase() === site;
    if (!site || site === "own" || site.length > 40 || url.length > 100 || url.includes("?") || !words.trim()) return "";
    const said = words.replace(/\.(?:md|py|js|ts|tsx|jsx|json|html|css|txt|csv|yml|yaml|toml|ipynb)\b(?![.\/:])/gi, "");  // README.md is no site
    if (!same && /:\/\/|\w\.[a-z]{2,}\b/i.test(said)) return "";
    return webLink(url, same ? words : words + ' <span class="link-site">' + site.replace(/^www\./, "") + "</span>");
  }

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
    md = md.replace(/\x00/g, "");  // it marks what is kept below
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
      // Hold back a link until it is whole: its words alone, or half its address, would be drawn as something else
      if (fences % 2 === 0) text = text.replace(/!?\[[^\]\n]{0,120}(?:\](?:\((?:[^()\s]|\([^()\s]*\))*(?:\([^()\s]*)?)?)?$/, "");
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
        .replace(/`([^`]+)`|!?\[([^\]\n]*)\]\(((?:[^()\s]|\([^()\s]*\))+)\)|&lt;(https?:\/\/[^\s"'`|\x00]+?)&gt;|https?:\/\/[^\s"'`|\x00]+/g, (all, c, name, to, angle) => {
          if (c) return keep("<code>" + (PICTURE.test(c) ? pictureLink(c, c) : ONE_FILE.test(c) && (/[/:]/.test(c) || byName.get(c)) ? oneFile(c, c) || c : c) + "</code>");
          if (angle) return web(angle) ? keep(webLink(angle, angle)) : keep(all);
          if (to === undefined) { const [link, rest] = address(all); return keep(link) + rest; }
          const words = name.replace(/`/g, "").replace(HIDDEN, "");
          if (PICTURE.test(to)) return keep(pictureLink(to, words || to));
          const link = oneFile(to, words || to) || named(words, to);
          if (link) return keep(link);
          const [plain, rest] = /^https?:/i.test(to) ? address(to) : ["", ""];
          return plain.startsWith("<a") && !rest ? (words.trim() ? words + " (" + keep(plain) + ")" : keep(plain)) : all;
        });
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
        .replace(/(?<!\w)\*(?=\S)([^\*\n]*?\S)\*/g, "<em>$1</em>")
        .replace(FILES, (all, file, line) => keep(fileLink(file, line, all)))
        .replace(NUMBERED, numbered)
        .replace(/\x00CODE(\d+)\x00/g, (_, i) => codes[Number(i)]);
      return s;
    }).join("");
  }

  window.mentatMd = { escHtml, renderMarkdown, ownWords, addFile, setFiles, setRepo, COPY_SVG, CHECK_SVG };
})();
