"""The automatic notes mentat adds to the chat when the model stops early or answers in the wrong place.
Each says it comes from mentat, not the person, so the model does not take it as a new request."""
from __future__ import annotations

import re

CONTINUE_CUT = "(Automatic note from mentat, not the person.) Your reply was cut off. Continue exactly where you stopped."
NUDGE = ("(Automatic note from mentat, not the person.) You said what you'd do next but made no tool call, so nothing happened. Do it now with the "
         "right tool call. If you need information from the person first, call ask_user. If the task "
         "is actually finished, reply with a short summary.")


UNFINISHED_NUDGE = ("(Automatic note from mentat, not the person.) Your edit to {paths} failed and you haven't "
                    "made it succeed since, so the task is not done. Read the file again and retry the edit with "
                    "replace_in_file, copying the old text exactly, or with replace_lines. If you can't make it work, say plainly at the "
                    "start of your reply that the task is NOT finished and what is left.")


PLAN_NUDGE = ("(Automatic note from mentat, not the person.) Your plan lists {files}, but you haven't changed "
              "it. The plan:\n{plan}\nFinish the missing steps now. If a step isn't needed or you can't do it, "
              "say so plainly at the start of your reply.")


# #380: small models sometimes put the whole answer in their thinking and reply with nothing.
EMPTY_REPLY_NOTE = ("(Automatic note from mentat, not the person.) Your reply was empty: your answer stayed in your "
                    "thinking, which the person does not see. Write your final answer now as the reply itself.")
EMPTY_REPLY_LEAD = "(mentat: the model wrote no reply, only thinking. The end of its thinking:)"


# #807: gemma4:12b adds up wrong in its head, read_file's line numbers included. Qwen doesn't, so its prompt has no such lines.
# awk alone prints 6 digits (12345.67 + 23456.78 = 35802.4), hence OFMT.
SUMS = """To total, average or otherwise calculate with numbers, run a command and use what it prints; never work it out yourself.
From a file: awk -v OFMT=%.12g '{s+=$1} END {print s}' FILE (CSV, third column: awk -v OFMT=%.12g -F, '{s+=$3} END {print s}' FILE).
"""


def sums_note(model: str) -> str:
    return SUMS if "gemma" in model.lower() else ""


# mentat has no MCP (docs/decisions/2026-12-24-no-mcp.md). Without this line Qwen wrote MCP settings and called the server ready.
NO_MCP = ("About MCP: you have no MCP tools and mentat can't load MCP servers. If the person asks mentat to add, list or use one, say so in one "
          "sentence and change no file to set it up for mentat. If they wanted it for a task, do that task with the command line tool instead "
          "(gh for GitHub). Files like .mcp.json and MCP server code in this project belong to other tools: edit them like any other file when asked.")
_MCP = re.compile(r"\bmcps?\b|\bmcp[_ -]?(?:server|tool|config)|model context protocol", re.I)


def with_mcp_line(messages: list[dict]) -> list[dict]:
    """The messages, with NO_MCP in the system prompt once a user message names MCP. A copy: the stored chat stays as it is.
    mentat's own notes and a worker's brief are user messages too, so a path such as mcp_server.py in one also brings the line."""
    if not messages or messages[0].get("role") != "system" or not any(
            m.get("role") == "user" and _MCP.search(str(m.get("content") or "")) for m in messages):
        return messages
    return [{**messages[0], "content": f"{messages[0].get('content') or ''}\n\n{NO_MCP}"}, *messages[1:]]


def thinking_tail(thinking: str, limit: int = 1500) -> str:
    """The last paragraphs of the thinking, up to `limit` characters: where a model that forgot to reply
    usually wrote its answer."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", thinking.strip()) if p.strip()]
    out: list[str] = []
    for p in reversed(paras):
        if out and len(p) + sum(map(len, out)) > limit:
            break
        out.insert(0, p)
    return "\n\n".join(out)[-limit:]


def empty_answer(reply: dict, asked: bool) -> str | None:
    """None when the reply has text (or there is no thinking either). Otherwise "ask" the first time, so the
    agent asks the model once for its answer, and after that the end of the thinking, shown instead of a blank."""
    if str(reply.get("content") or "").strip() or not reply.get("thinking"):
        return None
    return "ask" if not asked else EMPTY_REPLY_LEAD + "\n\n" + thinking_tail(reply["thinking"])


BAD_CALL_NOTE = ("Your last tool call could not be read: it was not well formed ({err}). Nothing ran. "
                 "Make the call again, complete and with valid arguments; for a big change, use smaller edits.")

OPEN_THOUGHT_NOTE = ("Your last reply started a tool call in the middle of your thinking, so nothing ran. Go on with the "
                     "task: finish thinking, then make the call you mean. Never write a sample call in your thinking.")

REPEAT_NOTE = ("Your last reply got stuck repeating the same text, so Ollama stopped it ({err}). Nothing ran. "
               "Go on with your next tool call, and keep replies short.")


STEER_FROM = {"person": "(From the person, typed while you work:) ", "conductor": "(From mentat, your conductor:) "}

SENT_BEFORE = ("(Automatic note from mentat, not the person.) What stands between the task and this note was sent while you "
               "worked. You have seen it before: don't answer it again, but keep to it. Continue the task with your next tool call.")

STEER_CONTINUE = ("(Automatic note from mentat, not the person.) That answers the person's message; they have "
                  "seen it. The task is not finished: continue it now with your next tool call, and only stop "
                  "when the original request is done.")


LOOP_NUDGE = ("(Automatic note from mentat, not the person.) You have called {what} several times with the "
              "same arguments and got the same result, and nothing changed in between. Repeating it won't help. "
              "Try a different approach, or call ask_user if you're stuck.")
