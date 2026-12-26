"""Muse adapter (B-A1): interface, gate, audit, fallback. No network, ever."""

import hashlib
import json
import re
from pathlib import Path

import pytest

from aura.brain.muse_adapter import (
    REPLIED,
    SENT,
    UNREACHABLE,
    MuseConfig,
    MuseResult,
    MuseService,
    NullMuseAdapter,
    should_route_to_muse,
)

ROOT = Path(__file__).resolve().parent.parent


class FakeAudit:
    def __init__(self):
        self.entries = []

    def record(self, kind, **data):
        self.entries.append((kind, data))


class FakeAdapter:
    transport = "fake"

    def __init__(self, *results):
        self.results = list(results)
        self.sent = []

    def send_text(self, request, context):
        self.sent.append((request, context))
        return self.results.pop(0) if self.results else MuseResult(SENT, transport="fake")


def service(adapter=None, audit=None, **cfg):
    return MuseService(
        adapter=adapter or NullMuseAdapter(),
        config=MuseConfig(enabled=True, **cfg),
        audit=audit,
    )


def test_null_adapter_sends_nothing_and_reports_unreachable():
    result = NullMuseAdapter().send_text("check my mail", {})
    assert result.status == UNREACHABLE
    assert "not configured" in result.detail


def test_disabled_by_default_falls_back_without_asking():
    asked = []
    svc = MuseService()  # defaults: disabled, Null adapter
    reply = svc.send_text(
        "check my mail",
        confirm=lambda p: asked.append(p) or True,
        fallback=lambda t: "local answer",
    )
    assert asked == []
    assert "answered locally: local answer" in reply


def test_gate_blocks_send_without_confirmation_and_shows_exact_text():
    adapter, prompts = FakeAdapter(), []
    svc = service(adapter)
    reply = svc.send_text(
        "check my mail", confirm=lambda p: prompts.append(p) or False
    )
    assert adapter.sent == []
    assert "nothing was sent" in reply
    assert "'check my mail'" in prompts[0]  # exact text shown before it leaves
    assert "no audio" in prompts[0]


def test_confirmation_is_once_per_session():
    adapter, prompts = FakeAdapter(), []
    svc = service(adapter)
    confirm = lambda p: prompts.append(p) or True  # noqa: E731
    assert "Sent to Muse" in svc.send_text("check my mail", confirm=confirm)
    assert "Sent to Muse" in svc.send_text("remind me tomorrow", confirm=confirm)
    assert len(prompts) == 1
    assert len(adapter.sent) == 2


def test_no_confirm_callback_means_no_send():
    adapter = FakeAdapter()
    reply = service(adapter).send_text("check my mail")
    assert adapter.sent == []
    assert "nothing was sent" in reply


def test_bytes_audio_and_files_are_rejected():
    with pytest.raises(TypeError):
        service().send_text(b"\x00\x01raw audio", confirm=lambda p: True)


def test_context_is_allowlisted_to_plain_strings():
    adapter = FakeAdapter(MuseResult(REPLIED, reply_text="done", transport="fake"))
    svc = service(adapter)
    reply = svc.send_text(
        "ask muse about friday",
        context={"now": "2026-12-26", "clipboard": "secret", "token": "x", "source": 3},
        confirm=lambda p: True,
    )
    assert reply == "Muse: done"
    assert adapter.sent[0][1] == {"now": "2026-12-26"}


def test_unreachable_retries_once_then_falls_back_and_says_so():
    adapter = FakeAdapter(
        MuseResult(UNREACHABLE, transport="fake", detail="mail failed"),
        MuseResult(UNREACHABLE, transport="fake", detail="mail failed"),
        MuseResult(SENT, transport="fake"),  # must never be reached
    )
    svc = service(adapter)
    reply = svc.send_text(
        "check my mail", confirm=lambda p: True, fallback=lambda t: "local answer"
    )
    assert len(adapter.sent) == 2  # first try + one retry, no loop
    assert "answered locally: local answer" in reply


def test_broken_transport_falls_back_instead_of_crashing():
    class Boom:
        transport = "boom"

        def send_text(self, request, context):
            raise RuntimeError("smtp exploded")

    reply = service(Boom()).send_text(
        "check my mail", confirm=lambda p: True, fallback=lambda t: "local"
    )
    assert "transport error (RuntimeError)" in reply
    assert "answered locally: local" in reply


def test_audit_records_hash_and_length_not_full_text_by_default():
    audit = FakeAudit()
    svc = service(FakeAdapter(), audit=audit)
    svc.send_text("check my mail please", confirm=lambda p: True)
    kinds = [data for kind, data in audit.entries if kind == "muse_request"]
    final = kinds[-1]
    assert final["result"] == SENT
    assert final["text_len"] == len("check my mail please")
    assert final["text_sha256"] == hashlib.sha256(b"check my mail please").hexdigest()
    assert "text" not in final
    assert final["request_id"]


def test_audit_full_text_only_when_owner_enables_it():
    audit = FakeAudit()
    svc = service(FakeAdapter(), audit=audit, audit_full_text=True)
    svc.send_text("check my mail", confirm=lambda p: True)
    assert audit.entries[-1][1]["text"] == "check my mail"


def test_routing_local_commands_stay_local():
    assert should_route_to_muse("check my mail")
    assert should_route_to_muse("what did I decide about the loan")
    assert should_route_to_muse("remind me tomorrow to call")
    assert not should_route_to_muse("volume up")
    assert not should_route_to_muse("open notepad")
    assert not should_route_to_muse("set a timer for five minutes")


def test_config_rejects_invented_transports_and_bad_addresses():
    with pytest.raises(ValueError):
        MuseConfig.from_dict({"transport": "muse_api"})  # no such API; do not invent one
    with pytest.raises(ValueError):
        MuseConfig.from_dict({"to": "not-an-address"})
    assert MuseConfig.from_dict(None).enabled is False
    assert MuseConfig.from_dict({"enabled": True}).transport == "muse_mail"


def test_no_committed_muse_mail_address_or_credentials():
    """Secret scan: defaults ship empty; no muse.ai address in the repo."""
    default_cfg = (ROOT / "aura" / "default_config.yaml").read_text(encoding="utf-8")
    assert 'to: ""' in default_cfg
    pattern = re.compile(r"[\w.+-]+@muse\.ai")
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".yaml", ".md", ".toml"}:
            assert not pattern.search(path.read_text(encoding="utf-8", errors="ignore")), path


def test_hub_routes_only_when_enabled_and_local_first(hub):
    # Default config: Muse disabled, hub answers exactly as before.
    assert hub.muse.enabled is False
    assert "Muse" not in hub.handle("what time is it", source="text")

    # Enabled + routed phrase + owner says no: gate holds, nothing sent.
    hub.muse.config = MuseConfig(enabled=True)
    hub.voice_answer = False
    reply = hub.handle("check my mail", source="text")
    assert "nothing was sent to Muse" in reply
    assert any("check my mail" in prompt for prompt in hub.asked)

    # Enabled + confirmed + Null transport: honest fallback, audit written.
    hub.voice_answer = True
    reply = hub.handle("check my mail", source="text")
    assert "Muse unreachable" in reply and "not configured" in reply
    audit_lines = [
        json.loads(line)
        for line in (Path(hub.audit.path)).read_text(encoding="utf-8").splitlines()
    ]
    assert any(e["kind"] == "muse_request" for e in audit_lines)
