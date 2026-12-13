"""Best-guess intent from keywords when the speech-to-text half-heard the farmer (no AI)."""
import pytest

from utils.voice_intent import fuzzy_crop, fuzzy_intent, understand


@pytest.mark.parametrize("text,intent", [
    ("prise of padi in raipur", "market"),
    ("wheather tomorow raipur", "weather"),
    ("barsh hogi kya", "weather"),
    ("paddy", "market"),
    ("raipur", "weather"),
])
def test_garbled_speech_gets_a_best_guess(monkeypatch, text, intent):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    r = understand(text, "en")
    assert r["intent"] == intent and r["guessed"] is True


@pytest.mark.parametrize("text", ["hello", "hi", "namaste", "thank you", "who won the cricket match", "um"])
def test_greetings_and_off_topic_are_not_guessed(monkeypatch, text):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    r = understand(text, "en")
    assert r["guessed"] is False and r["intent"] in ("unclear", "chat")


def test_clear_questions_are_unchanged(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    for text, intent in [("what is the price of paddy", "market"), ("धान का भाव", "market"),
                         ("पत्ते पीले हो गए", "diagnose")]:
        r = understand(text, "en")
        assert r["intent"] == intent and r["guessed"] is False


def test_misheard_crop_and_keyword():
    assert fuzzy_crop("prise of padi") == "rice"
    assert fuzzy_intent("prise") == "market"
    assert fuzzy_intent("cricket match") is None
