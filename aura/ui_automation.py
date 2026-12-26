"""UI-automation scaffold: interface + safety rules, no real clicking yet.

Honest limit: Aura still cannot click inside apps. This module defines
the seam a future Windows UI Automation (UIA) backend would implement,
plus the rules that backend must obey, so the dangerous parts are
decided and tested before any mouse moves:

- Disabled by default (``ui_automation.enabled``); the shipped backend
  is NullUIAutomation, which refuses plainly instead of pretending.
- App allowlist: actions only target apps the owner listed.
- Never type into password fields, never read password fields.
- Every action is confirm-level or higher; a plan is shown (dry-run)
  before anything runs, and each executed action is audit-logged by
  the caller via the ``audit`` callback.
- No coordinates-only clicking in the interface: targets are named
  controls (name/role), so a moved window cannot click the wrong thing
  silently. A backend that cannot find the named control must fail.

Windows proof (real UIA tree on the owner's laptop, per-app quirks) is
required before any backend ships enabled.
"""

from __future__ import annotations

from dataclasses import dataclass, field

ACTIONS = ("focus_window", "click", "type_text", "read_text")
BLOCKED_FIELD_TYPES = ("password",)


@dataclass
class UIAction:
    action: str
    app: str
    control: str = ""  # named control, e.g. "Send" button -- not coordinates
    text: str = ""
    field_type: str = "text"

    def problems(self, allowlist: list[str]) -> list[str]:
        found = []
        if self.action not in ACTIONS:
            found.append(f"unknown UI action {self.action!r}")
        if self.app not in allowlist:
            found.append(f"app {self.app!r} is not in the UI-automation allowlist")
        if self.action in ("click", "type_text", "read_text") and not self.control:
            found.append(f"{self.action} needs a named control, not coordinates")
        if self.field_type in BLOCKED_FIELD_TYPES:
            found.append("password fields are never typed into or read")
        return found

    def describe(self) -> str:
        bits = [self.action, f"in {self.app}"]
        if self.control:
            bits.append(f"control {self.control!r}")
        if self.action == "type_text":
            bits.append(f"text {self.text!r}")
        return " ".join(bits)


@dataclass
class UIPlan:
    actions: list[UIAction] = field(default_factory=list)

    def problems(self, allowlist: list[str]) -> list[str]:
        return [p for a in self.actions for p in a.problems(allowlist)]

    def describe(self) -> str:
        return "; ".join(a.describe() for a in self.actions) or "(empty plan)"


class NullUIAutomation:
    """Default backend: honest refusal, zero side effects."""

    enabled = False

    def __init__(self, allowlist: list[str] | None = None, audit=None) -> None:
        self.allowlist = list(allowlist or [])
        self.audit = audit

    def plan(self, actions: list[UIAction]) -> UIPlan:
        return UIPlan(actions=list(actions))

    def execute(self, plan: UIPlan, confirmed: bool = False) -> str:
        problems = plan.problems(self.allowlist)
        if problems:
            raise ValueError("; ".join(problems))
        if not confirmed:
            return f"Not run. Confirm this plan first: {plan.describe()}"
        # Even confirmed, the null backend cannot click -- say so plainly.
        if self.audit:
            self.audit.record("ui_automation_refused", plan=plan.describe())
        return (
            "UI automation is not implemented yet (scaffold only); "
            f"nothing was clicked. Plan was: {plan.describe()}"
        )


def from_config(cfg: dict | None, audit=None) -> NullUIAutomation:
    cfg = cfg or {}
    # A future real backend is selected here only after Windows proof;
    # enabled=true today still returns the null backend, loudly in README.
    return NullUIAutomation(allowlist=cfg.get("allowlist") or [], audit=audit)
