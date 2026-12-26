"""Scheduler + UI-automation scaffold: pure logic, no Windows, no clicking."""

import datetime as dt

import pytest
from aura.state import State

from aura.scheduler import Scheduler, next_run, validate_job
from aura.ui_automation import NullUIAutomation, UIAction


@pytest.fixture()
def state(tmp_path):
    return State(tmp_path / "state.db")


def test_daily_next_run_and_weekly_days():
    job = {"kind": "daily", "at": "09:00"}
    assert next_run(job, dt.datetime(2027, 1, 1, 8, 0)) == dt.datetime(2027, 1, 1, 9, 0)
    assert next_run(job, dt.datetime(2027, 1, 1, 10, 0)) == dt.datetime(2027, 1, 2, 9, 0)
    weekly = {"kind": "weekly", "at": "09:00", "days": ["mon"]}
    nxt = next_run(weekly, dt.datetime(2027, 1, 1, 10, 0))  # a Friday
    assert nxt.weekday() == 0 and nxt.hour == 9


def test_validate_job_rejects_bad_shapes():
    assert validate_job({"name": "x", "kind": "daily", "at": "9am", "do": []})
    assert validate_job(
        {"name": "x", "kind": "weekly", "at": "09:00", "do": [{"say": "hi"}]}
    )  # weekly needs days
    assert not validate_job(
        {"name": "x", "kind": "once", "when": "2027-01-01T09:00", "do": [{"say": "hi"}]}
    )


def test_scheduler_disabled_fires_nothing(state):
    sched = Scheduler(state, enabled=False)
    sched.add(
        {
            "name": "hi",
            "kind": "once",
            "when": "2027-01-01T09:00",
            "do": [{"say": "hi"}],
        },
        now=dt.datetime(2027, 1, 1, 8, 0),
    )
    fired = sched.tick(dt.datetime(2027, 1, 1, 9, 1), lambda job: "ran")
    assert fired == []


def test_scheduler_fires_once_then_retires_and_persists(state):
    sched = Scheduler(state, enabled=True)
    sched.add(
        {
            "name": "hi",
            "kind": "once",
            "when": "2027-01-01T09:00",
            "do": [{"say": "hi"}],
        },
        now=dt.datetime(2027, 1, 1, 8, 0),
    )
    # A fresh Scheduler over the same state sees the job (restart-proof).
    sched2 = Scheduler(state, enabled=True)
    fired = sched2.tick(dt.datetime(2027, 1, 1, 9, 1), lambda job: "ran")
    assert [j["name"] for j in fired] == ["hi"]
    assert sched2.tick(dt.datetime(2027, 1, 1, 9, 2), lambda job: "ran") == []
    assert sched2.jobs()[0]["enabled"] is False


def test_missed_job_beyond_grace_is_skipped_not_replayed(state):
    sched = Scheduler(state, enabled=True)
    sched.add(
        {"name": "daily", "kind": "daily", "at": "09:00", "do": [{"say": "hi"}]},
        now=dt.datetime(2027, 1, 1, 8, 0),
    )
    fired = sched.tick(dt.datetime(2027, 1, 5, 12, 0), lambda job: "ran")
    assert fired == []
    assert sched.jobs()[0]["last_result"] == "skipped-missed"


def test_ui_scaffold_refuses_and_blocks_password_and_unlisted():
    ui = NullUIAutomation(allowlist=["notepad"])
    plan = ui.plan([UIAction("click", "notepad", control="Save")])
    assert "Confirm" in ui.execute(plan, confirmed=False)
    assert "not implemented" in ui.execute(plan, confirmed=True)
    with pytest.raises(ValueError, match="allowlist"):
        ui.execute(ui.plan([UIAction("click", "bank", control="Pay")]), confirmed=True)
    with pytest.raises(ValueError, match="password"):
        ui.execute(
            ui.plan(
                [
                    UIAction(
                        "type_text",
                        "notepad",
                        control="pw",
                        text="x",
                        field_type="password",
                    )
                ]
            ),
            confirmed=True,
        )
    with pytest.raises(ValueError, match="named control"):
        ui.execute(ui.plan([UIAction("click", "notepad")]), confirmed=True)
