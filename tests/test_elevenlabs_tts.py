"""ElevenLabs voice: used only with a key, native voice per language, and every failure falls back."""
import pytest

from utils import elevenlabs_tts as el


class _Resp:
    def __init__(self, code, content=b""):
        self.status_code, self.content = code, content


def test_off_without_key(monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    assert not el.available()


def test_native_voice_and_model_per_language():
    assert el.voice_for("mr") == el.VOICES["mr"] and el.voice_for("xx") == el.FALLBACK_VOICE
    assert el.model_for("en") == "eleven_flash_v2_5" and el.model_for("hi") == "eleven_v3" and el.model_for("kn") == "eleven_v3"


def test_unusable_voice_retries_with_fallback_voice(monkeypatch, tmp_path):
    import requests
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    seen = []
    def post(url, **kw):
        seen.append(url)
        return _Resp(404) if el.VOICES["te"] in url else _Resp(200, b"mp3")
    monkeypatch.setattr(requests, "post", post)
    out = tmp_path / "a.mp3"
    el.save("నమస్కారం", "te", out)
    assert out.read_bytes() == b"mp3" and el.FALLBACK_VOICE in seen[-1] and len(seen) == 2


def test_bad_key_raises_so_the_next_engine_speaks(monkeypatch, tmp_path):
    import requests
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setattr(requests, "post", lambda url, **kw: _Resp(401))
    with pytest.raises(RuntimeError):
        el.save("hello", "en", tmp_path / "a.mp3")


def test_only_hindi_chhattisgarhi_marathi_english(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.delenv("ELEVENLABS_LANGS", raising=False)
    assert all(el.available(x) for x in ("hi", "hne", "mr", "en"))
    assert not any(el.available(x) for x in ("kn", "ta", "te"))
