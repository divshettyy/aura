"""Regression tests for reliability, validation, encoding, and edge-case fixes."""

import datetime as dt
import os
import types

import pytest

from aura import __main__ as cli
from aura import audit, config
from aura.brain import llm
from aura.bus import Bus
from aura.policy import Turn
from aura.tools import Tool


def test_run_tool_rejects_non_dict_args(hub):
    for bad in (["x"], "abc", 123):
        result = hub.run_tool("get_time", bad, Turn("text"))
        assert not result.ok and "arguments must be an object" in result.text


def test_tool_validate_rejects_non_finite_number_and_bad_confirm():
    tool = Tool(
        "measure",
        "Measure.",
        lambda hub, v: str(v),
        {"v": {"type": "number", "minimum": 0, "maximum": 10}},
        ("v",),
        confirm="Measure {v!z}",
    )
    from aura.tools import ToolError

    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ToolError, match="finite"):
            tool.validate({"v": bad})
    assert "measure" in tool.confirmation({"v": 5})


def test_config_merge_keeps_defaults_when_yaml_section_is_null(tmp_path, monkeypatch):
    monkeypatch.setenv("AURA_HOME", str(tmp_path / "home"))
    cfg_path = config.user_config_path()
    cfg_path.write_text("apps:\nroutines:\nrules:\n", encoding="utf-8")
    loaded = config.load()
    assert isinstance(loaded["apps"], dict) and "notepad" in loaded["apps"]
    assert isinstance(loaded["routines"], dict) and "good morning" in loaded["routines"]
    assert isinstance(loaded["rules"], list) and len(loaded["rules"]) >= 1


def test_audit_rejects_negative_anchor_count(tmp_path):
    class NegStore:
        def get(self, key):
            return '{"count": -1, "tip": "abc"}'

        def set(self, key, value):
            pass

    path = tmp_path / "audit.jsonl"
    log = audit.AuditLog(path, store=None)
    log.record("ran", n=1)
    good, msg = audit.verify(path, store=NegStore())
    assert good and "head anchor unavailable" in msg


def test_bus_dispatch_pending_ignores_stop_sentinel_and_start_is_idempotent():
    bus = Bus()
    seen = []
    bus.subscribe("x", lambda t, d: seen.append((t, d)))
    bus.publish("x", a=1)
    bus.stop()
    bus.dispatch_pending()
    assert seen == [("x", {"a": 1})]
    bus.start()
    first = bus._thread
    bus.start()
    assert bus._thread is first
    bus.stop()
    if first is not None:
        first.join(timeout=2)


def test_automation_problems_handles_malformed_steps_days_and_commands(hub):
    hub.cfg["routines"]["broken"] = ["tool"]
    hub.cfg["rules"].append({"name": "bad", "at": "09:00", "days": None, "do": ["say"]})
    hub.cfg["commands"]["bad_cmd"] = "not a list"
    problems = hub.automation.problems()
    assert any("must be a mapping" in p for p in problems)
    assert any("bad_cmd" in p for p in problems)


def test_empty_app_name_does_not_pick_first_start_menu_app(hub):
    for name in ("", "   "):
        assert not hub.run_tool("open_app", {"name": name}, Turn("text")).ok
        assert not hub.run_tool("close_app", {"name": name}, Turn("text")).ok
    assert not hub.platform.calls


def test_files_edge_cases(hub, monkeypatch):
    t = Turn("text")
    # empty path rejected even if cwd is inside roots
    monkeypatch.chdir(hub.docs)
    assert not hub.run_tool("files_open", {"path": ""}, t).ok
    assert not hub.run_tool("files_open", {"path": "   "}, t).ok

    # empty search query rejected
    assert not hub.run_tool("files_search", {"query": "   "}, t).ok

    # broken symlink doesn't crash files_search or files_recent
    good = hub.docs / "report.txt"
    good.write_text("ok", encoding="utf-8")
    broken = hub.docs / "broken_report.txt"
    try:
        os.symlink(hub.docs / "missing_target.txt", broken)
    except (OSError, NotImplementedError):
        pass
    assert "report.txt" in hub.run_tool("files_search", {"query": "report"}, t).text
    assert "report.txt" in hub.run_tool("files_recent", {}, t).text

    # directory ending in .txt is rejected cleanly by files_read
    dir_txt = hub.docs / "folder.txt"
    dir_txt.mkdir()
    res = hub.run_tool("files_read", {"path": str(dir_txt)}, t)
    assert not res.ok and "not a file" in res.text

    # files_move refuses moving root folder or moving a folder into itself
    hub.voice_answer = True
    assert not hub.run_tool(
        "files_move", {"source": str(hub.docs), "destination": str(dir_txt)}, t
    ).ok
    sub = hub.docs / "sub"
    sub.mkdir()
    assert not hub.run_tool(
        "files_move", {"source": str(sub), "destination": str(sub / "in")}, t
    ).ok

    # note_add rejects blank text; notes_read normalizes compact ISO dates
    assert not hub.run_tool("note_add", {"text": "   "}, t).ok
    assert hub.run_tool("note_add", {"text": "hello"}, t).ok
    today_compact = dt.date.today().strftime("%Y%m%d")
    assert "hello" in hub.run_tool("notes_read", {"date": today_compact}, t).text


def test_meta_and_web_edge_cases(hub, monkeypatch):
    t = Turn("text")
    # reminder_set rejects blank text and handles timezone-aware timestamps
    assert not hub.run_tool("reminder_set", {"text": "  ", "minutes": 5}, t).ok
    future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)).isoformat()
    assert hub.run_tool("reminder_set", {"text": "check", "at": future}, t).ok

    # stopwatch handles backwards clock jump cleanly
    from aura.skills import meta

    now = [1000.0]
    monkeypatch.setattr(meta.time, "time", lambda: now[0])
    assert hub.run_tool("stopwatch", {"action": "start"}, t).ok
    now[0] = 995.0
    assert hub.run_tool("stopwatch", {"action": "check"}, t).text == "Stopwatch at 0 seconds"

    # run_command rejects misconfigured non-list command
    hub.voice_answer = True
    hub.cfg["commands"]["bad"] = "echo hi"
    assert "misconfigured" in hub.run_tool("run_command", {"name": "bad"}, t).text

    # open_url rejects control chars; calendar_draft handles aware + naive mix
    assert not hub.run_tool("open_url", {"url": "https://example.com/\x00"}, t).ok
    assert hub.run_tool(
        "calendar_draft",
        {"title": "Sync", "start": future, "end": ""},
        t,
    ).ok


def test_parse_plan_and_empty_claude_command(hub):
    plan = llm.parse_plan('Here is {note}: {"say":"hi","actions":[],"done":true} see {extra}')
    assert plan == {"say": "hi", "actions": [], "done": True}

    hub.cfg["brain"].update(provider="none", claude_command=[])
    brain, _ = llm.choose(hub)
    assert brain is None
    with pytest.raises(RuntimeError, match="empty"):
        llm.ClaudeCliBrain(hub, warm=False).command()


def test_cmd_audit_handles_zero_lines_and_invalid_utf8(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AURA_HOME", str(tmp_path / "home"))
    log_path = config.data_dir() / "audit.jsonl"
    log_path.write_bytes(b'{"kind":"a"}\n{"kind":"\xff"}\n')
    cli.cmd_audit(types.SimpleNamespace(action="tail", lines=0))
    assert capsys.readouterr().out == ""
    cli.cmd_audit(types.SimpleNamespace(action="tail", lines=1))
    out = capsys.readouterr().out
    assert "\ufffd" in out
