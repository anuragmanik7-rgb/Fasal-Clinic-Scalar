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


def answers(box):
    """What was sent, without the instant "please wait" message."""
    return [m for m in box.sent if not (m.get("body") or "").startswith("⏳")]


def test_voice_note_is_transcribed_answered_and_voiced():
    box = Box()
    out = run(form(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/1"), box)
    assert out["kind"] == "weather" and out["audio"]
    assert box.asked[0]["lang"] == "hi" and "बारिश" in box.asked[0]["text"]
    assert box.sent[0]["body"].startswith("⏳") and "30–50" in box.sent[0]["body"]  # the farmer knows we are on it
    sent = answers(box)
    assert sent[0]["body"].startswith("🎙️") and "answer in hi" in sent[0]["body"]
    assert sent[1]["media"] == "https://example.run.app/files/voice_x.mp3"


def test_memory_keeps_language_context_and_history():
    box, mem = Box(), wa.Memory()
    run(form(Body="मराठी", sid="SM1"), box, mem)
    assert box.sent[-1]["body"].startswith("👍")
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
    sent = answers(box)
    assert out["kind"] == "photo" and sent[0]["body"].startswith("leaf blast")
    assert sent[1]["media"].endswith("/files/voice_p.mp3") and not box.asked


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


def test_voice_reply_follows_the_language_spoken():
    """Last chat in Hindi, then a Kannada voice note: heard without a Hindi hint, answered (and voiced) in Kannada."""
    box, mem, hints = Box(), wa.Memory(), []

    def hear(data, ctype, lang):
        hints.append(lang)
        return "ನಾಳೆ ಮಳೆ ಬರುತ್ತಾ?"

    run(form(Body="कल बारिश होगी?", sid="L1"), box, mem)
    assert box.asked[-1]["lang"] == "hi"
    run(form(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/2", sid="L2"),
        box, mem, transcribe=hear)
    assert hints == [None] and box.asked[-1]["lang"] == "kn"


def test_a_language_asked_for_covers_one_reply_only():
    """'Reply in Tamil' covers the next answer only; after that replies follow the language spoken again."""
    box, mem, hints = Box(), wa.Memory(), []

    def hear(data, ctype, lang):
        hints.append(lang)
        return "कल बारिश होगी?"

    out = run(form(Body="तमिल में बोलो", sid="T1"), box, mem)
    assert out["kind"] == "language" and out["lang"] == "ta" and box.sent[-1]["body"].startswith("👍")
    voice = dict(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/3")
    run(form(sid="T2", **voice), box, mem, transcribe=hear)
    assert hints == [None] and box.asked[-1]["lang"] == "ta"  # the one reply asked for
    run(form(sid="T3", **voice), box, mem, transcribe=hear)
    assert box.asked[-1]["lang"] == "hi"  # back to the language spoken
    # a request inside a question answers that question in it, and only that one
    run(form(Body="कन्नड़ में बताओ धान का भाव क्या है", sid="T4"), box, mem)
    assert box.asked[-1]["lang"] == "kn"
    run(form(Body="धान का भाव क्या है", sid="T5"), box, mem)
    assert box.asked[-1]["lang"] == "hi"


def test_each_voice_note_is_answered_in_the_language_it_was_spoken_in():
    """Kannada, then Chhattisgarhi, then Tamil: each reply follows that voice note, nothing sticks."""
    from web.server import Heard
    box, mem = Box(), wa.Memory()
    said = iter([("ನಾಳೆ ಮಳೆ ಬರುತ್ತಾ?", "kn"), ("काली पानी गिरही का? मोर धान बर बता", "hi"),
                 ("நாளை மழை வருமா?", "ta")])

    def hear(data, ctype, lang):
        text, code = next(said)
        h = Heard(text)
        h.lang = code
        return h

    voice = dict(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/5")
    got = []
    for sid in ("C1", "C2", "C3"):
        run(form(sid=sid, **voice), box, mem, transcribe=hear)
        got.append(box.asked[-1]["lang"])
    assert got == ["kn", "hne", "ta"]
    waits = [m["body"] for m in box.sent if (m.get("body") or "").startswith("⏳")]
    assert len(waits) == 3 and "ಸೆಕೆಂಡ್" in waits[0] and "लगही" in waits[1]


def test_voice_reply_uses_the_detected_spoken_language():
    """Marathi heard (Devanagari, like Hindi): the speech model's language decides, not the letters."""
    from web.server import Heard
    box, mem = Box(), wa.Memory()

    def hear(data, ctype, lang):
        h = Heard("उद्या पाऊस पडेल का?")
        h.lang = "mr"
        return h

    run(form(Body="कल बारिश होगी?", sid="M1"), box, mem)
    run(form(NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/4", sid="M2"),
        box, mem, transcribe=hear)
    assert box.asked[-1]["lang"] == "mr"


def test_website_reply_follows_the_language_spoken_or_asked_for():
    from web.server import reply_language
    assert reply_language({"text": "ನಾಳೆ ಮಳೆ ಬರುತ್ತಾ?", "lang": "hi"})["lang"] == "kn"  # typed in Kannada
    assert reply_language({"text": "will it rain", "lang": "hi", "heard_lang": "ta"})["lang"] == "ta"  # spoken
    assert reply_language({"text": "dhaan ka bhav", "lang": "hi"})["lang"] == "hi"  # Hinglish typed
    assert reply_language({"text": "धान का भाव", "lang": "hne"})["lang"] == "hne"  # page dialect stands
    assert reply_language({"text": "उद्या पाऊस पडेल का?", "lang": "hi"})["lang"] == "mr"
    assert reply_language({"text": "काली पानी गिरही का?", "lang": "hi"})["lang"] == "hne"
    asked = reply_language({"text": "कन्नड़ में बताओ धान का भाव", "lang": "hi"})
    assert asked["lang"] == "kn" and not asked["_once_only"]
    assert reply_language({"text": "reply in Tamil", "lang": "hi"})["_once_only"]


def _photo(sid, cap=""):
    return form(sid=sid, NumMedia="1", MediaContentType0="image/jpeg", MediaUrl0="https://api.twilio.com/m/9", Body=cap)


def _voice(sid):
    return form(sid=sid, NumMedia="1", MediaContentType0="audio/ogg", MediaUrl0="https://api.twilio.com/m/8")


def _dl(url):
    return (b"\xff\xd8fake", "image/jpeg") if url.endswith("/9") else (b"OggS-fake", "audio/ogg")


def test_voice_note_after_a_photo_is_about_that_photo():
    box, mem, seen = Box(), wa.Memory(), []
    diag = lambda raw, cap, lang, user: seen.append((raw, cap)) or {"reply": f"leaf: {cap}", "audio": None}  # noqa: E731
    run(_photo("SMp"), box, mem, download=_dl, diagnose_photo=diag)
    out = run(_voice("SMv"), box, mem, download=_dl, diagnose_photo=diag,
              transcribe=lambda d, c, l: "इस पत्ते में क्या रोग है?")
    assert out["kind"] == "photo_followup" and not box.asked
    assert seen[-1] == (b"\xff\xd8fake", "इस पत्ते में क्या रोग है?")


def test_photo_after_a_voice_note_uses_that_question():
    box, mem, seen = Box(), wa.Memory(), []
    diag = lambda raw, cap, lang, user: seen.append(cap) or {"reply": "leaf", "audio": None}  # noqa: E731
    run(_voice("SMv2"), box, mem, download=_dl, transcribe=lambda d, c, l: "मेरे धान के पत्ते पीले हो गए")
    out = run(_photo("SMp2"), box, mem, download=_dl, diagnose_photo=diag)
    assert out["kind"] == "photo" and seen == ["मेरे धान के पत्ते पीले हो गए"]


def test_price_question_after_a_photo_is_a_normal_question():
    box, mem = Box(), wa.Memory()
    run(_photo("SMp3"), box, mem, download=_dl)
    out = run(_voice("SMv3"), box, mem, download=_dl, transcribe=lambda d, c, l: "रायपुर मंडी में धान का भाव क्या है?")
    assert out["kind"] != "photo_followup" and box.asked


def test_media_download_retries_when_not_ready(monkeypatch):
    calls = []

    class R:
        def __init__(self, code, body):
            self.status_code, self.content, self.headers = code, body, {"Content-Type": "image/jpeg"}

    def fake_get(url, **kw):
        calls.append(url)
        return R(404, b"nf") if len(calls) == 1 else R(200, b"\xff\xd8ok")

    import requests
    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.setattr(wa, "credentials", lambda: ("AC" + "0" * 32, "t"))
    monkeypatch.setattr(wa, "MEDIA_RETRY_WAITS_S", (0, 0, 0))
    assert wa.download_media("https://api.twilio.com/m/1") == (b"\xff\xd8ok", "image/jpeg") and len(calls) == 2


def test_voice_note_long_after_a_photo_is_its_own_question(monkeypatch):
    box, mem = Box(), wa.Memory()
    run(_photo("SMp4"), box, mem, download=_dl)
    later = wa.time.time() + wa.PHOTO_PAIR_S + 5
    monkeypatch.setattr(wa.time, "time", lambda: later)
    out = run(_voice("SMv4"), box, mem, download=_dl, transcribe=lambda d, c, l: "इस पत्ते में क्या रोग है?")
    assert out["kind"] != "photo_followup" and box.asked
