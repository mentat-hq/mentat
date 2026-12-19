import json

from mentat import agent, schemacall


def test_schema_is_a_union_of_offered_tools_plus_finish():
    tools = agent.READ_TOOLS + agent.WRITE_TOOLS + [agent.CHECKLIST_TOOL]
    names = [o["properties"]["tool"]["const"] for o in schemacall.schema(tools)["anyOf"]]
    assert names == list(schemacall.TOOLS) + ["finish"]
    read = schemacall.schema(tools)["anyOf"][2]["properties"]["args"]
    assert read["required"] == ["path"] and read["properties"]["start"] == {"type": "integer"}
    assert read["additionalProperties"] is False


def test_plan_mode_offers_no_write_tools():
    names = [o["properties"]["tool"]["const"] for o in schemacall.schema(agent.READ_TOOLS)["anyOf"]]
    assert names == ["list_files", "search", "read_file", "finish"]


def test_view_is_short_and_keeps_task_steps_and_last_result():
    big = "\n".join(f"line {i}" for i in range(5000))
    msgs = [{"role": "system", "content": "x" * 30000}, {"role": "user", "content": "Fix the tooltip."},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "search", "arguments": {"pattern": "Retry"}}}]},
            {"role": "tool", "tool_name": "search", "content": "a.js:3: title='Retry step'\na.js:9: x"},
            {"role": "user", "content": "(Automatic note from mentat) keep going"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "read_file", "arguments": json.dumps({"path": "a.js"})}}]},
            {"role": "tool", "tool_name": "read_file", "content": big}]
    out = schemacall.view(msgs, 1)
    assert [m["role"] for m in out] == ["system", "user"]
    text = out[1]["content"]
    assert text.startswith("Task:\nFix the tooltip.")
    assert "1. search(pattern='Retry') -> a.js:3: title='Retry step' (+1 more lines)" in text
    assert "2. read_file(path='a.js')" in text
    assert "keep going" not in text   # a note older than the last result is stale
    assert 'Last action: {"tool": "read_file", "args": {"path": "a.js"}}\nIts result:\nline 0' in text
    assert "[... cut]" in text
    assert len(out[0]["content"]) + len(text) < 4000 * 3   # well under 4k tokens


def test_reply_turns_json_into_a_call_or_the_final_answer():
    calls, text = schemacall.reply('{"tool": "search", "args": {"pattern": "x"}}')
    assert schemacall.reply('{"tool": "read_file", "args": {"path": " \\na.js "}}')[0][0]["function"]["arguments"] == {"path": "a.js"}
    assert calls == [{"function": {"name": "search", "arguments": {"pattern": "x"}}}] and text == ""
    assert schemacall.reply('{"tool": "finish", "args": {"summary": "Changed a.js."}}') == ([], "Changed a.js.")
    assert schemacall.reply('{"tool": "write_file", "args": {"path": "a", "cont') == (
        [{"function": {"name": schemacall.BAD, "arguments": {}}}], "")


def test_new_notes_and_a_rejected_finish_show():
    msgs = [{"role": "user", "content": "Fix it."},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "replace_in_file", "arguments": {"path": "a.py", "old": "x", "new": "y"}}}]},
            {"role": "tool", "tool_name": "replace_in_file", "content": "ok: replaced 1 line"},
            {"role": "assistant", "content": "Done, changed a.py."},
            {"role": "user", "content": "checks FAILED:\n" + "E assert 1 == 2\n" * 10}]
    text = schemacall.view(msgs, 0)[1]["content"]
    assert "2. finish(summary='Done, changed a.py.') -> not accepted yet" in text
    assert "Notes from mentat since then:\nchecks FAILED:\nE assert 1 == 2" in text


def test_a_repeated_action_is_called_out_and_sampled_wider():
    call = {"function": {"name": "search", "arguments": {"pattern": "x", "path": "tests/"}}}
    msgs = [{"role": "user", "content": "Fix it."}]
    for _ in range(3):
        msgs += [{"role": "assistant", "content": "", "tool_calls": [call]},
                 {"role": "tool", "tool_name": "search", "content": "(no matches)"}]
    assert schemacall.repeats(msgs, 0) == 2
    assert "sent that exact action 3 times" in schemacall.view(msgs, 0)[1]["content"]
    assert schemacall.options(msgs, 0) == {"temperature": schemacall.REPEAT_TEMPERATURE}
    assert schemacall.options(msgs[:3], 0) == {}
