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
/** At a word, or in a code block after a whole line, with the block closed. */
function cut(text: string): string {
  const start = text.slice(0, 400).replace(/\s+\S*$/, "");
  if (!inCode(start)) return start + "…";
  const line = start.lastIndexOf("\n");
  return (line > start.lastIndexOf("```") ? start.slice(0, line) : start) + "\n…\n```";
}

export function reportHtml(text: string, job: Job | undefined): string {
  const t = text.trim();
  if (!job || t.length <= REPORT_SHOW) return renderMarkdown(t, false);
  const blocks = whole(t);
  let head = blocks[0] ?? "", i = 1;
  // "... as follows:" says nothing on its own: show the list it introduces too (cut below if long).
  if (/:\s*$/.test(head) && blocks[1]) head += "\n" + blocks[i++];
  for (let b = blocks[i]; b !== undefined && !/^```/.test(b) && head.length + b.length <= REPORT_SHOW; b = blocks[++i]) head += "\n\n" + b;
  if (i >= blocks.length) return renderMarkdown(t, false);
  if (head.length > 500) head = cut(head);
  return renderMarkdown(head, false) + '<button class="full-report" data-job="' + job.id + '">Full report</button>';
}
