import type { Job } from "../store";

// A finished run's report shows its first paragraphs in the chat, up to about 450 characters (a dozen lines in a narrow
// sidebar); the rest is one click away under "Full report", in the worker's transcript.
const { renderMarkdown } = window.mentatMd;
const REPORT_SHOW = 450;

export function reportHtml(text: string, job: Job | undefined): string {
  const t = text.trim();
  if (!job || t.length <= REPORT_SHOW) return renderMarkdown(t, false);
  const blocks = t.split(/\n\s*\n/);
  let head = blocks[0] ?? "", i = 1;
  // "... as follows:" says nothing on its own: show the list it introduces too (cut below if long).
  if (/:\s*$/.test(head) && blocks[1]) head += "\n" + blocks[i++];
  for (let b = blocks[i]; b !== undefined && !/^```/.test(b) && head.length + b.length <= REPORT_SHOW; b = blocks[++i]) head += "\n\n" + b;
  if (i >= blocks.length) return renderMarkdown(t, false);
  if (head.length > 500 || /^```/.test(head)) head = head.slice(0, 400).replace(/\s+\S*$/, "") + "…";
  return renderMarkdown(head, false) + '<button class="full-report" data-job="' + job.id + '">Full report</button>';
}
