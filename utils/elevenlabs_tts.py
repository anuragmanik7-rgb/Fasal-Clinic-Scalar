"""ElevenLabs voices for spoken replies: one native voice per language.

Used only when ELEVENLABS_API_KEY is set (a Secret Manager secret on Cloud Run). Any failure raises,
so the caller falls back to the next voice (gTTS, then OpenAI speech) and the farmer is never left
without an answer. Voices and model can be changed with ELEVENLABS_VOICE_<LANG> / ELEVENLABS_MODEL.
"""
from __future__ import annotations

import os
from pathlib import Path

API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}"
TIMEOUT_S = 20
MAX_CHARS = 1200

# Native voices (ElevenLabs voice library): calm, clear speakers of each language
VOICES = {
    "hi": "z2K7IKTGiFuuLmVXQWKl",   # Hindi, male, calm (Bhojpuri accent)
    "hne": "z2K7IKTGiFuuLmVXQWKl",  # Chhattisgarhi reads with the Hindi voice
    "en": "z2K7IKTGiFuuLmVXQWKl",
    "mr": "4NtaBkMcY0K6pBoHSUAe",   # Marathi, female, warm
    "kn": "HlXm5hJn7mVHdj28wQ3s",   # Kannada, older male
    "ta": "5klqvwuBHYwcS99jLmDR",   # Tamil, male, friendly
    "te": "13CE42hneSDXPR6CHYTa",   # Telugu, female
}
FALLBACK_VOICE = "z2K7IKTGiFuuLmVXQWKl"
# v3 reads prices right in Indian languages (Flash v2.5 garbled "2300" in Hindi and Tamil); Flash only for English
FLASH_LANGS = {"en"}


# Languages spoken with ElevenLabs for now; the others keep the gTTS / OpenAI voice (ELEVENLABS_LANGS to change)
LANGS = {"hi", "hne", "mr", "en"}


def available(lang: str | None = None) -> bool:
    if not os.getenv("ELEVENLABS_API_KEY", "").strip():
        return False
    if lang is None:
        return True
    langs = {x.strip() for x in os.getenv("ELEVENLABS_LANGS", "").split(",") if x.strip()} or LANGS
    return lang in langs


def voice_for(lang: str) -> str:
    return os.getenv(f"ELEVENLABS_VOICE_{(lang or 'en').upper()}", "").strip() or VOICES.get(lang, FALLBACK_VOICE)


def model_for(lang: str) -> str:
    return os.getenv("ELEVENLABS_MODEL", "").strip() or ("eleven_flash_v2_5" if lang in FLASH_LANGS else "eleven_v3")


def save(text: str, lang: str, path: Path, slow: bool = False) -> None:
    """Writes the spoken `text` as mp3 to `path`; raises on any failure."""
    import requests

    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("no ElevenLabs key")
    body = {"text": text[:MAX_CHARS], "model_id": model_for(lang),
            "voice_settings": {"stability": 0.6, "similarity_boost": 0.8, "speed": 0.9 if slow else 1.0}}
    last = ""
    for voice in dict.fromkeys([voice_for(lang), FALLBACK_VOICE]):  # a voice not usable on the account -> the fallback voice
        resp = requests.post(API_URL.format(voice=voice), params={"output_format": "mp3_44100_64"}, json=body,
                             headers={"xi-api-key": key, "Accept": "audio/mpeg"}, timeout=TIMEOUT_S)
        if resp.status_code == 200 and resp.content:
            Path(path).write_bytes(resp.content)
            return
        last = f"HTTP {resp.status_code}"
        if resp.status_code in (401, 429) or resp.status_code >= 500:
            break  # bad key, out of credits or service down: the next engine, not the next voice
    raise RuntimeError(f"ElevenLabs speech {last}")
