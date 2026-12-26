import type { Job } from "../store";

// A finished run's report shows its first paragraphs in the chat, up to about 450 characters (a dozen lines in a narrow
// sidebar); the rest is one click away under "Full report", in the worker's transcript.
const { renderMarkdown } = window.mentatMd;
const REPORT_SHOW = 450;

const inCode = (text: string) => text.split("```").length % 2 === 0;
/** The paragraphs, a code block with blank lines in it being one. */
function whole(text: string): string[] {
  const out: string[] = [];
  for (const part of text.split(/\n\s*\n/)) {
    const last = out.at(-1);
    if (last !== undefined && inCode(last)) out[out.length - 1] = last + "\n\n" + part;
    else out.push(part);
  }
  return out;
}
/** At a word; in a code block or a table after a whole line, with the block closed and the table's first row kept. */
function cut(text: string, at: number): string {
  const lines = text.split("\n"), row = text.slice(0, at).split("\n").length - 1;
  if (lines[row]?.startsWith("|") && !inCode(text.slice(0, at))) {
    let first = row;
    while (lines[first - 1]?.startsWith("|")) first--;
    return lines.slice(0, Math.max(row, first + 3)).join("\n") + "\n\n…";
  }
  const start = text.slice(0, at).replace(/\s+\S*$/, "");
  if (!inCode(start)) return start + "…";
  const line = start.lastIndexOf("\n");
  return (line > start.lastIndexOf("```") ? start.slice(0, line) : start) + "\n…\n```";
}

export function reportHtml(text: string, job: Job | undefined): string {
  const t = text.trim();
  if (!job || t.length <= REPORT_SHOW) return renderMarkdown(t, false);
  const blocks = whole(t);
  let head = blocks[0] ?? "", i = 1;
  if (head.length > 500) head = cut(head, 400);
  else for (let b = blocks[i]; b !== undefined; b = blocks[++i]) {
    // "... as follows:" says nothing on its own: show what it introduces too, cut if long.
    if (/:\s*$/.test(head)) {
      const long = head.length + b.length > 500;
      head += "\n" + (long ? cut(b, Math.max(400 - head.length, 100)) : b);
      if (long) { i++; break; }
    } else if (/^```/.test(b) || head.length + b.length > REPORT_SHOW) break;
    else head += "\n\n" + b;
  }
  if (i >= blocks.length) return renderMarkdown(t, false);
  return renderMarkdown(head, false) + '<button class="full-report" data-job="' + job.id + '">Full report</button>';
}
