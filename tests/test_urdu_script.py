"""Spoken Hindi that the speech model writes in Urdu letters is transcribed again in Devanagari."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

import web.server as srv


def test_urdu_script_detection():
    assert srv.urdu_script("کب بجے")
    assert not srv.urdu_script("कब बजे")
    assert not srv.urdu_script("what is the price of paddy")
    assert not srv.urdu_script("")


def _fake_openai(monkeypatch, replies):
    calls = []

    def post(url, data=None, files=None, headers=None, timeout=None):
        calls.append(dict(data or {}))
        text = replies[min(len(calls) - 1, len(replies) - 1)]
        return SimpleNamespace(status_code=200, json=lambda: {"text": text}, text="")

    import requests
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    return calls


def test_auto_language_urdu_is_redone_as_hindi(monkeypatch):
    calls = _fake_openai(monkeypatch, ["کب بجے", "कब बजे"])
    monkeypatch.setattr(srv, "detect_spoken_language", lambda *a, **k: "hi")
    got = srv.transcribe_audio_bytes(b"audio", "audio/webm", None)
    assert str(got) == "कब बजे"
    assert calls[1].get("language") == "hi"


def test_endpoint_urdu_is_redone_as_hindi(monkeypatch):
    _fake_openai(monkeypatch, ["کب بجے", "कब बजे"])
    client = TestClient(srv.create_app())
    r = client.post("/api/transcribe", files={"audio": ("a.webm", b"audio", "audio/webm")}, data={"lang": "en"})
    assert r.json().get("text") == "कब बजे"


def test_farm_words_are_sent_and_short_answers_kept(monkeypatch):
    calls = _fake_openai(monkeypatch, ["धान"])
    got = srv.transcribe_audio_bytes(b"audio", "audio/webm", "hi")
    assert str(got) == "धान"  # a one-word answer that is also in the word list is kept
    assert "मंडी भाव" in calls[0]["prompt"]


def test_word_list_echo_is_nothing_heard(monkeypatch):
    _fake_openai(monkeypatch, [srv.FARM_VOCAB["hi"]])
    assert srv.transcribe_audio_bytes(b"audio", "audio/webm", "hi") is None


def test_word_list_can_be_switched_off(monkeypatch):
    calls = _fake_openai(monkeypatch, ["paddy price"])
    monkeypatch.setenv("FASAL_STT_VOCAB", "0")
    srv.transcribe_audio_bytes(b"audio", "audio/webm", "en")
    assert "prompt" not in calls[0]
