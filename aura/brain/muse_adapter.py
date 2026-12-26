"""Text-only Muse adapter interface (B-A1: interface only, no transport).

Honest route check (26 Dec 2026, against the Muse product docs): there is
no documented public API to a personal Muse agent (its memory, chats, files
or connectors), so Aura must not invent endpoints, tokens or webhooks. The
best official workaround today is Muse Mail: email from an address the owner
has verified with Muse counts as a request from the owner, and Muse replies
asynchronously by mail / in the Muse app. That transport is a later, opt-in
step (B-A2) and is deliberately NOT implemented here.

What ships here is the seam it will plug into:

  * ``MuseAdapter`` protocol + ``MuseResult`` (sent | replied | unreachable)
  * ``NullMuseAdapter`` — the default; reports "not configured", sends nothing
  * ``MuseService`` — the permission gate, audit log and local fallback that
    wrap ANY adapter, so a future transport cannot bypass them
  * ``should_route_to_muse`` — local phrases stay local; only memory /
    connector / background asks are candidates for Muse

Rules the service enforces regardless of transport:
  * text only — bytes (raw audio, files) are rejected, never attached
  * the first send per session needs an explicit spoken confirmation that
    shows exactly what text would leave the laptop
  * one audit entry per request: request id, text hash + length, transport,
    result (full text only if the owner enables ``audit_full_text``)
  * unreachable / failure falls back to the local brain path and says so;
    at most one retry, no silent retry loop
  * Aura cannot pre-approve anything Muse might do — Muse's own approval
    cards still apply on that side
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from typing import Callable, Protocol

SENT, REPLIED, UNREACHABLE = "sent", "replied", "unreachable"
STATUSES = (SENT, REPLIED, UNREACHABLE)

# Only these context keys may accompany a request, as plain strings. Anything
# else (file contents, clipboard, tokens) stays on the laptop.
_CONTEXT_KEYS = frozenset({"now", "source", "assistant_name"})
_MAX_TEXT = 8000


@dataclass(frozen=True)
class MuseResult:
    status: str  # SENT | REPLIED | UNREACHABLE
    reply_text: str = ""
    audit_id: str = ""
    transport: str = "none"
    detail: str = ""  # plain-language reason, safe to speak; never a secret

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"unknown Muse result status: {self.status!r}")


class MuseAdapter(Protocol):
    """One transport. Implementations send TEXT ONLY and never raise for an
    unreachable Muse — they return ``MuseResult(UNREACHABLE, ...)``."""

    transport: str

    def send_text(self, request: str, context: dict) -> MuseResult: ...


class NullMuseAdapter:
    """Default adapter: Muse is not configured, so nothing is sent anywhere."""

    transport = "none"

    def send_text(self, request: str, context: dict) -> MuseResult:
        return MuseResult(
            UNREACHABLE,
            transport=self.transport,
            detail="Muse is not configured in Aura yet",
        )


@dataclass(frozen=True)
class MuseConfig:
    enabled: bool = False
    transport: str = "muse_mail"  # the only planned transport; see module docstring
    to: str = ""  # owner's Muse Mail address, entered locally, never committed
    audit_full_text: bool = False

    @classmethod
    def from_dict(cls, raw: dict | None) -> "MuseConfig":
        raw = raw or {}
        if not isinstance(raw, dict):
            raise ValueError("muse config must be a mapping")
        cfg = cls(
            enabled=bool(raw.get("enabled", False)),
            transport=str(raw.get("transport", "muse_mail")),
            to=str(raw.get("to", "") or "").strip(),
            audit_full_text=bool(raw.get("audit_full_text", False)),
        )
        if cfg.transport != "muse_mail":
            raise ValueError(
                f"unknown muse transport {cfg.transport!r}: only 'muse_mail' is planned, "
                "and no transport is implemented yet"
            )
        if cfg.to and "@" not in cfg.to:
            raise ValueError("muse.to must be an email address entered in your local config")
        return cfg


# Memory / connector / background asks are Muse candidates; everything else
# (volume, apps, timers, files) is handled locally first and never routed.
_ROUTE_PATTERNS = (
    r"\bwhat did i (decide|say|choose|plan)\b",
    r"\bdo you remember\b",
    r"\bcheck (my )?(mail|email|inbox|calendar)\b",
    r"\bremind me (tomorrow|next|later|on)\b",
    r"\bask muse\b",
    r"\b(tell|send (this|it) to) muse\b",
)
_ROUTE_RE = re.compile("|".join(_ROUTE_PATTERNS), re.IGNORECASE)


def should_route_to_muse(text: str) -> bool:
    return bool(_ROUTE_RE.search(text or ""))


def _clean_context(context: dict | None) -> dict:
    clean = {}
    for key, value in (context or {}).items():
        if key in _CONTEXT_KEYS and isinstance(value, str):
            clean[key] = value[:200]
    return clean


@dataclass
class MuseService:
    """Gate + audit + fallback around an adapter. One instance per session."""

    adapter: MuseAdapter = field(default_factory=NullMuseAdapter)
    config: MuseConfig = field(default_factory=MuseConfig)
    audit: object | None = None  # AuditLog-like: record(kind, **data)
    _confirmed_this_session: bool = False

    @property
    def enabled(self) -> bool:
        return self.config.enabled

    def _record(self, **data) -> None:
        if self.audit is not None:
            self.audit.record("muse_request", **data)

    def send_text(
        self,
        request: str,
        context: dict | None = None,
        confirm: Callable[[str], bool] | None = None,
        fallback: Callable[[str], str | None] | None = None,
    ) -> str:
        """Send one text request, or fall back locally. Returns text to speak.

        ``confirm(prompt)`` asks the owner (spoken yes/no). ``fallback(text)``
        is the local/Claude brain path used when Muse is off or unreachable.
        """
        if isinstance(request, (bytes, bytearray)) or not isinstance(request, str):
            raise TypeError("Muse requests are text only: raw audio/files are never sent")
        request = request.strip()
        if not request:
            return ""
        if len(request) > _MAX_TEXT:
            raise ValueError("request is too long to send to Muse")

        request_id = uuid.uuid4().hex[:12]
        digest = hashlib.sha256(request.encode("utf-8")).hexdigest()
        audit_base = {
            "request_id": request_id,
            "text_sha256": digest,
            "text_len": len(request),
            "transport": getattr(self.adapter, "transport", "none"),
        }
        if self.config.audit_full_text:
            audit_base["text"] = request

        def _fallback(reason: str) -> str:
            self._record(**audit_base, result="fallback", reason=reason)
            if fallback is not None:
                reply = fallback(request)
                if reply:
                    return f"Muse unreachable ({reason}); answered locally: {reply}"
            return f"Muse unreachable ({reason}), and I can't answer that locally yet."

        if not self.enabled:
            return _fallback("not enabled")

        if not self._confirmed_this_session:
            prompt = (
                "Send this text to Muse? Nothing else leaves the laptop, "
                f"and no audio is sent. Text: {request!r}. Say yes to confirm."
            )
            approved = bool(confirm(prompt)) if confirm is not None else False
            self._record(**audit_base, result="confirmation", approved=approved)
            if not approved:
                return "Cancelled; nothing was sent to Muse."
            self._confirmed_this_session = True

        clean_context = _clean_context(context)
        result = None
        for _attempt in range(2):  # first try + at most one retry
            try:
                result = self.adapter.send_text(request, clean_context)
            except Exception as exc:  # a broken transport must not crash Aura
                result = MuseResult(
                    UNREACHABLE,
                    transport=audit_base["transport"],
                    detail=f"transport error ({type(exc).__name__})",
                )
            if result.status != UNREACHABLE:
                break

        self._record(**audit_base, result=result.status, detail=result.detail)
        if result.status == REPLIED and result.reply_text:
            return f"Muse: {result.reply_text}"
        if result.status == SENT:
            return (
                "Sent to Muse. The reply will appear in Muse or your email; "
                "Aura cannot read it back yet."
            )
        return _fallback(result.detail or "unreachable")
