"""WhatsApp channel (utils/whatsapp_bot.py and POST /api/whatsapp). No network: Twilio, OpenAI and the
pipeline are faked."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import i18n  # noqa: E402
from utils import whatsapp_bot as wa  # noqa: E402
import web.server as server  # noqa: E402

FAKE_SID, FAKE_TOKEN = "AC" + "0" * 32, "test-token-not-real"
FROM = "whatsapp:+919800000000"


def form(**kw):
    base = {"From": FROM, "To": "whatsapp:+14155238886", "MessageSid": kw.pop("sid", "SM1"), "NumMedia": "0", "Body": ""}
    base.update(kw)
    return base


class Box:
    def __init__(self):
        self.sent, self.asked = [], []

    def send(self, to, body=None, media_url=None):
        self.sent.append({"to": to, "body": body, "media": media_url})
        return True

    def answer(self, body):
        self.asked.append(body)
        return {"intent": "weather", "reply": f"answer in {body['lang']}", "audio": "/files/voice_x.mp3",
                "need": None, "context": {"district": "Raipur"}}


def run(f, box, memory=None, **kw):
    kw.setdefault("transcribe", lambda data, ctype, lang: "रायपुर में कल बारिश होगी?")
    kw.setdefault("download", lambda url: (b"OggS-fake", "audio/ogg"))
    kw.setdefault("diagnose_photo", lambda raw, cap, lang, user: {"reply": "leaf blast", "audio": "/files/voice_p.mp3"})
    return wa.handle_message(f, base_url="https://example.run.app", answer=box.answer, send=box.send,
                             languages=i18n.LANGUAGES, strings=i18n.WEB_STRINGS, memory=memory or wa.Memory(), **kw)


def test_signature_roundtrip_and_tamper():
    url, params = "https://example.run.app/api/whatsapp", {"Body": "hi", "From": FROM}
    sig = wa.signature_for(url, params, FAKE_TOKEN)
    assert wa.valid_signature(url, params, sig, FAKE_TOKEN)
    assert not wa.valid_signature(url, {**params, "Body": "hello"}, sig, FAKE_TOKEN)
    assert not wa.valid_signature(url, params, sig, "other-token")
    assert not wa.valid_signature(url, params, "", FAKE_TOKEN)


@pytest.mark.parametrize("text,current,expected", [
    ("ನಾಳೆ ಮಳೆ ಬರುತ್ತಾ?", None, "kn"), ("நாளை மழை வருமா?", None, "ta"), ("Will it rain?", None, "en"),
    ("कल बारिश होगी?", None, "hi"), ("उद्या पाऊस पडेल का?", "mr", "mr"), ("काली पानी गिरही का?", "hne", "hne"),
    ("12345", "ta", "ta"),
])
def test_pick_lang(text, current, expected):
    assert wa.pick_lang(text, current) == expected


def test_language_command_and_greeting():
    assert wa.language_command("Marathi", i18n.LANGUAGES) == "mr"
    assert wa.language_command("मराठी", i18n.LANGUAGES) == "mr"
    assert wa.language_command("language kannada", i18n.LANGUAGES) == "kn"
    assert wa.language_command("chattisgarhi", i18n.LANGUAGES) == "hne"
    assert wa.language_command("will it rain tomorrow", i18n.LANGUAGES) is None
    assert wa.is_greeting("Hi!") and wa.is_greeting("नमस्ते") and not wa.is_greeting("hi will it rain")


def test_voice_note_is_transcribed_answered_and_voiced():
    box = Box()
    out = run(form(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/1"), box)
    assert out["kind"] == "weather" and out["audio"]
    assert box.asked[0]["lang"] == "hi" and "बारिश" in box.asked[0]["text"]
    assert box.sent[0]["body"].startswith("🎙️") and "answer in hi" in box.sent[0]["body"]
    assert box.sent[1]["media"] == "https://example.run.app/files/voice_x.mp3"


def test_memory_keeps_language_context_and_history():
    box, mem = Box(), wa.Memory()
    run(form(Body="मराठी", sid="SM1"), box, mem)
    assert box.sent[-1]["body"].startswith("🌾")
    run(form(Body="उद्या पाऊस पडेल का?", sid="SM2"), box, mem)
    assert box.asked[-1]["lang"] == "mr"
    run(form(Body="आणि पाणी कधी द्यायचे?", sid="SM3"), box, mem)
    assert box.asked[-1]["context"] == {"district": "Raipur"} and len(box.asked[-1]["history"]) == 2


def test_duplicate_message_is_ignored():
    box, mem = Box(), wa.Memory()
    run(form(Body="Will it rain?", sid="SMX"), box, mem)
    out = run(form(Body="Will it rain?", sid="SMX"), box, mem)
    assert out["why"] == "duplicate" and len(box.asked) == 1


def test_photo_goes_to_the_diagnosis_pipeline():
    box = Box()
    out = run(form(NumMedia="1", MediaContentType0="image/jpeg", MediaUrl0="https://api.twilio.com/m/2"), box,
              download=lambda url: (b"\xff\xd8fake", "image/jpeg"))
    assert out["kind"] == "photo" and box.sent[0]["body"] == "leaf blast"
    assert box.sent[1]["media"].endswith("/files/voice_p.mp3") and not box.asked


def test_unheard_voice_note_asks_again():
    box = Box()
    out = run(form(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://x"), box,
              transcribe=lambda data, ctype, lang: None)
    assert out["kind"] == "error" and box.sent and not box.asked


def test_greeting_sends_the_five_features():
    box = Box()
    run(form(Body="hi"), box)
    body = box.sent[0]["body"]
    assert "Fasal Clinic" in body and "5." in body and i18n.WEB_STRINGS["en"]["welcome_f1"] in body


# ── the route ──────────────────────────────────────────────────────────────
def make_client():
    def stream_fn(**kw):
        yield "output", {}
    return TestClient(server.create_app(stream_fn=stream_fn, mount_classic=False, warmup=False))


def test_route_not_configured_without_secrets(monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    assert make_client().post("/api/whatsapp", data={"Body": "hi"}).status_code == 503


def test_route_rejects_bad_signature_and_accepts_good(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", FAKE_SID)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.run.app")
    calls = []
    monkeypatch.setattr(wa, "handle_message", lambda f, **kw: calls.append(f) or {"kind": "welcome", "sent": True})
    client = make_client()
    data = form(Body="hi")
    assert client.post("/api/whatsapp", data=data, headers={"X-Twilio-Signature": "bad"}).status_code == 403
    sig = wa.signature_for("https://example.run.app/api/whatsapp", data, FAKE_TOKEN)
    r = client.post("/api/whatsapp", data=data, headers={"X-Twilio-Signature": sig})
    assert r.status_code == 200 and "<Response>" in r.text and calls and calls[0]["Body"] == "hi"
