"""Persistent scheduler: one-shot and recurring jobs beyond reminders.

Jobs live in Aura's existing SQLite state (kv key ``scheduler_jobs``) so
they survive restarts. A job is a named list of the same steps routines
use (``say`` / ``tool`` / ``routine``); execution still goes through
Automation.run_steps with an ``automation`` turn, so the policy gate
applies exactly as for clock rules -- critical actions and locked-laptop
confirm actions are denied unattended, never silently approved.

Honest limits: jobs fire only while Aura is running (the 15s automation
tick); this is not Windows Task Scheduler and does not wake the laptop.
Missed jobs: fire once if within the grace window, otherwise skip and
record ``last_result='skipped-missed'`` -- no catch-up storm after a
week away. Disabled by default (``scheduler.enabled`` in config).
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid

log = logging.getLogger("aura.scheduler")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
KEY = "scheduler_jobs"
GRACE = dt.timedelta(hours=2)


def _parse_at(value: str) -> dt.time:
    return dt.time.fromisoformat(str(value))


def next_run(job: dict, after: dt.datetime) -> dt.datetime | None:
    """Next fire time strictly after ``after``; None for a spent one-shot."""
    kind = job.get("kind")
    if kind == "once":
        when = dt.datetime.fromisoformat(job["when"])
        return when if when > after else None
    at = _parse_at(job["at"])
    days = job.get("days") or DAYS
    for offset in range(8):
        day = after.date() + dt.timedelta(days=offset)
        if DAYS[day.weekday()] not in days:
            continue
        candidate = dt.datetime.combine(day, at)
        if candidate > after:
            return candidate
    return None


def validate_job(job: dict) -> list[str]:
    problems = []
    if not str(job.get("name") or "").strip():
        problems.append("job needs a name")
    kind = job.get("kind")
    if kind == "once":
        try:
            dt.datetime.fromisoformat(str(job.get("when")))
        except (TypeError, ValueError):
            problems.append("once job needs ISO 'when', e.g. 2027-01-01T09:00")
    elif kind in ("daily", "weekly"):
        try:
            _parse_at(job.get("at"))
        except (TypeError, ValueError):
            problems.append("recurring job needs 'at' like \"09:00\"")
        bad = [d for d in (job.get("days") or []) if d not in DAYS]
        if bad:
            problems.append(f"unknown day(s) {bad}")
        if kind == "weekly" and not job.get("days"):
            problems.append("weekly job needs 'days'")
    else:
        problems.append("kind must be once, daily or weekly")
    steps = job.get("do")
    if not isinstance(steps, list) or not steps:
        problems.append("job needs a non-empty 'do' step list")
    else:
        for step in steps:
            if not isinstance(step, dict) or not (
                "say" in step or "tool" in step or "routine" in step
            ):
                problems.append("each step needs 'say', 'tool' or 'routine'")
    return problems


class Scheduler:
    """Job store + due-job selection. ``runner(job) -> str`` executes steps."""

    def __init__(self, state, enabled: bool = False) -> None:
        self.state = state
        self.enabled = enabled

    def jobs(self) -> list[dict]:
        return list(self.state.get(KEY, []) or [])

    def _save(self, jobs: list[dict]) -> None:
        self.state.set(KEY, jobs)

    def add(self, job: dict, now: dt.datetime | None = None) -> dict:
        problems = validate_job(job)
        if problems:
            raise ValueError("; ".join(problems))
        now = now or dt.datetime.now()
        job = dict(job)
        job.setdefault("id", uuid.uuid4().hex[:12])
        job.setdefault("enabled", True)
        nxt = next_run(job, now)
        job["next_run"] = nxt.isoformat() if nxt else None
        jobs = [j for j in self.jobs() if j.get("id") != job["id"]] + [job]
        self._save(jobs)
        return job

    def remove(self, job_id: str) -> bool:
        jobs = self.jobs()
        kept = [j for j in jobs if j.get("id") != job_id]
        if len(kept) == len(jobs):
            return False
        self._save(kept)
        return True

    def tick(self, now: dt.datetime, runner) -> list[dict]:
        """Fire due jobs once; advance recurring, retire one-shots."""
        if not self.enabled:
            return []
        fired, jobs = [], []
        for job in self.jobs():
            if not job.get("enabled", True):
                jobs.append(job)
                continue
            due = job.get("next_run")
            due_dt = dt.datetime.fromisoformat(due) if due else next_run(job, now)
            if due_dt is None or due_dt > now:
                if due_dt:
                    job["next_run"] = due_dt.isoformat()
                jobs.append(job)
                continue
            if now - due_dt <= GRACE:
                try:
                    job["last_result"] = runner(job) or "done"
                except Exception as exc:  # one bad job must not kill the tick
                    log.exception("scheduled job %s failed", job.get("name"))
                    job["last_result"] = f"error: {exc}"
                fired.append(job)
            else:
                job["last_result"] = "skipped-missed"
            job["last_run"] = now.isoformat()
            nxt = next_run(job, now)
            job["next_run"] = nxt.isoformat() if nxt else None
            if job.get("kind") == "once" and nxt is None:
                job["enabled"] = False
            jobs.append(job)
        self._save(jobs)
        return fired
