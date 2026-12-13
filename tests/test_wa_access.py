"""The WhatsApp "paid members only" gate: number handling, the switch, the list and the admin route."""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

from utils import wa_access
from utils import whatsapp_bot as wa
from web import server

FAKE_SID, FAKE_TOKEN = "AC" + "0" * 32, "t" * 32


def test_normalize_and_mask():
    assert wa_access.normalize("98765 43210") == "+919876543210"
    assert wa_access.normalize("09876543210") == "+919876543210"
    assert wa_access.normalize("whatsapp:+919876543210") == "+919876543210"
    assert wa_access.normalize("+1 415 523 8886") == "+14155238886"
    assert wa_access.normalize("123") is None and wa_access.normalize("") is None
    assert wa_access.masked("+919876543210").endswith("3210") and "98765" not in wa_access.masked("+919876543210")


def test_gate_off_allows_all_on_allows_only_listed():
    g = wa_access.Access()
    assert g.allows("whatsapp:+919999999999")
    g.set_enabled(True)
    assert not g.allows("whatsapp:+919999999999")
    g.add("99999 99999")
    assert g.allows("whatsapp:+919999999999") and not g.allows("whatsapp:+918888888888")
    assert g.remove(wa_access.number_id("+919999999999")) and not g.allows("whatsapp:+919999999999")


def test_blocked_number_is_told_at_most_every_6_hours():
    g = wa_access.Access()
    for i in range(wa_access.NOTIFY_LIMIT):  # told on each of the first 10 messages in an hour
        assert g.should_notify("whatsapp:+91888", now=1000 + i)
    assert not g.should_notify("whatsapp:+91888", now=2000)  # the 11th in that hour gets no reply
    assert g.should_notify("whatsapp:+91888", now=1000 + wa_access.NOTIFY_WINDOW_S + 1)


def test_wrong_pins_lock_the_panel():
    g = wa_access.Access()
    for _ in range(wa_access.FAIL_LIMIT):
        assert g.check_pin("0000", "4321", now=1) == "wrong"
    assert g.check_pin("4321", "4321", now=2) == "locked"
    assert g.check_pin("4321", "4321", now=2 + wa_access.FAIL_WINDOW_S) == "ok"


def test_saved_state_survives_a_restart(tmp_path):
    p = tmp_path / "wa.json"
    g = wa_access.Access(p)
    g.set_enabled(True)
    g.add("9876543210")
    g2 = wa_access.Access(p)
    assert g2.enabled and g2.allows("whatsapp:+919876543210")


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(wa_access, "ACCESS", wa_access.Access())
    monkeypatch.setattr(wa_access, "FAIL_LIMIT", 100)

    def stream_fn(**kw):
        yield "output", {}
    return TestClient(server.create_app(stream_fn=stream_fn, mount_classic=False, warmup=False))


def test_admin_needs_a_configured_pin(client, monkeypatch):
    monkeypatch.delenv("FASAL_ADMIN_PIN", raising=False)
    assert client.post("/api/wa-access/admin", json={"pin": "x"}).status_code == 503


def test_admin_flow(client, monkeypatch):
    monkeypatch.setenv("FASAL_ADMIN_PIN", "4321")
    assert client.get("/api/wa-access").json() == {"enabled": False, "count": 0}
    assert client.post("/api/wa-access/admin", json={"pin": "1111"}).status_code == 403
    r = client.post("/api/wa-access/admin", json={"pin": "4321", "action": "add", "number": "98765 43210"}).json()
    assert r["count"] == 1 and r["numbers"][0]["masked"].endswith("3210") and "9876543210" not in str(r)
    assert client.post("/api/wa-access/admin", json={"pin": "4321", "action": "add", "number": "12"}).status_code == 400
    r = client.post("/api/wa-access/admin", json={"pin": "4321", "action": "toggle", "enabled": True}).json()
    assert r["enabled"] and client.get("/api/wa-access").json() == {"enabled": True, "count": 1}
    r = client.post("/api/wa-access/admin", json={"pin": "4321", "action": "remove", "id": r["numbers"][0]["id"]})
    assert r.json()["count"] == 0


def test_webhook_blocks_unlisted_numbers_when_on(client, monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", FAKE_SID)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.run.app")
    handled, sent = [], []
    monkeypatch.setattr(wa, "handle_message", lambda f, **kw: handled.append(f) or {"kind": "welcome", "sent": True})
    monkeypatch.setattr(wa, "send_message", lambda to, body=None, media_url=None: sent.append((to, body)) or True)

    def post(frm, sid):
        data = {"From": frm, "Body": "hi", "MessageSid": sid}
        sig = wa.signature_for("https://example.run.app/api/whatsapp", data, FAKE_TOKEN)
        return client.post("/api/whatsapp", data=data, headers={"X-Twilio-Signature": sig})

    assert post("whatsapp:+919000000001", "S1").status_code == 200 and len(handled) == 1  # gate off
    wa_access.ACCESS.set_enabled(True)
    wa_access.ACCESS.add("9000000002")
    assert post("whatsapp:+919000000001", "S2").status_code == 200 and len(handled) == 1  # blocked
    assert sent and "registered members" in sent[0][1] and "14416" in sent[0][1]
    for i in range(wa_access.NOTIFY_LIMIT + 2):
        post("whatsapp:+919000000001", f"S{3 + i}")
    assert len(sent) == wa_access.NOTIFY_LIMIT  # told on up to 10 messages an hour, then silence
    post("whatsapp:+919000000002", "S4")
    assert len(handled) == 2  # a listed number gets through
