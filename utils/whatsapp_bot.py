"""
WhatsApp channel for Fasal Clinic (Twilio WhatsApp; webhook POST /api/whatsapp).

A farmer sends a voice note, a text or a crop photo on WhatsApp. We transcribe the voice note
(OpenAI, same model as the app), answer with the same voice pipeline the app uses (/api/voice),
or run the photo through the crop-disease pipeline, and reply on WhatsApp with the answer as
text plus the same answer as a spoken voice note in the farmer's language.

Secrets come only from the environment (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN); they are never
logged. Every request must carry a valid X-Twilio-Signature. Per-farmer memory (language, crop,
place, last turns) lives in this process only, keyed by the WhatsApp number.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import threading
from collections import OrderedDict
from typing import Any, Callable

logger = logging.getLogger(__name__)

TWILIO_API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
DEFAULT_FROM = "whatsapp:+14155238886"   # Twilio's WhatsApp Sandbox number
MAX_BODY = 1500                          # WhatsApp/Twilio limit is 1600
MAX_MEDIA_BYTES = 16 * 1024 * 1024
MEMORY_SIZE = 2000
HISTORY_TURNS = 6
EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'

GREETINGS = {"hi", "hii", "hello", "hey", "namaste", "namaskar", "start", "menu", "help", "नमस्ते",
             "नमस्कार", "हेलो", "हाय", "राम राम", "जय जोहार", "ram ram", "johar"}

# Unicode block of each script -> language (Devanagari is resolved with the farmer's choice).
SCRIPTS = [
    ("ऀ", "ॿ", "hi"), ("ঀ", "৿", "bn"), ("਀", "੿", "pa"),
    ("઀", "૿", "gu"), ("଀", "୿", "or"), ("஀", "௿", "ta"),
    ("ఀ", "౿", "te"), ("ಀ", "೿", "kn"),
]
DEVANAGARI_LANGS = {"hi", "mr", "hne"}


# ── Twilio request signature ───────────────────────────────────────────────
def signature_for(url: str, params: dict[str, str], token: str) -> str:
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    digest = hmac.new(token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def valid_signature(url: str, params: dict[str, str], signature: str, token: str) -> bool:
    if not (signature and token):
        return False
    return hmac.compare_digest(signature_for(url, params, token), signature)


# ── Language ───────────────────────────────────────────────────────────────
def script_lang(text: str) -> str | None:
    """The language a text's letters point to; None for no letters at all."""
    counts: dict[str, int] = {}
    latin = 0
    for ch in text or "":
        if "a" <= ch.lower() <= "z":
            latin += 1
            continue
        for lo, hi, code in SCRIPTS:
            if lo <= ch <= hi:
                counts[code] = counts.get(code, 0) + 1
                break
    if counts:
        return max(counts, key=counts.get)
    return "en" if latin else None


def pick_lang(text: str, current: str | None) -> str:
    code = script_lang(text)
    if code is None:
        return current or "hi"
    if code == "hi" and current in DEVANAGARI_LANGS:
        return current  # Marathi and Chhattisgarhi are written in Devanagari too
    return code


def _norm(s: str) -> str:
    return re.sub(r"[\s\.\!\?।,;:'\"-]+", " ", (s or "").strip().lower()).strip()


def language_command(text: str, languages: list[dict[str, Any]]) -> str | None:
    """A message that is just a language name ("Marathi", "मराठी", "language kannada") -> its code."""
    t = _norm(text)
    t = re.sub(r"^(language|lang|bhasha|भाषा)\s+", "", t)
    if not t or len(t) > 30:
        return None
    for lang in languages:
        # names only: bare codes clash with words ("hi" = hello, "or")
        names = {_norm(str(lang.get("name") or "")), _norm(str(lang.get("native") or ""))}
        if t in names:
            return str(lang["code"])
    aliases = {"chattisgarhi": "hne", "chhatisgarhi": "hne", "cg": "hne", "oriya": "or", "bangla": "bn",
               "hindi": "hi", "tamizh": "ta", "kannad": "kn"}
    return aliases.get(t)


def is_greeting(text: str) -> bool:
    return _norm(text) in GREETINGS


# ── Per-farmer memory ──────────────────────────────────────────────────────
class Memory:
    def __init__(self, size: int = MEMORY_SIZE) -> None:
        self._d: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._lock = threading.Lock()
        self._size = size

    def get(self, who: str) -> dict[str, Any]:
        with self._lock:
            user = self._d.pop(who, None) or {"lang": None, "context": {}, "history": []}
            self._d[who] = user
            while len(self._d) > self._size:
                self._d.popitem(last=False)
            return user

    def first_time(self, message_sid: str | None) -> bool:
        """False for a Twilio message we already handled (a retry)."""
        if not message_sid:
            return True
        with self._lock:
            if message_sid in self._seen:
                return False
            self._seen[message_sid] = None
            while len(self._seen) > self._size:
                self._seen.popitem(last=False)
            return True


MEMORY = Memory()


# ── Twilio I/O (secrets from the environment only) ────────────────────────
def credentials() -> tuple[str, str] | None:
    sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    return (sid, token) if sid and token else None


def download_media(url: str) -> tuple[bytes, str] | None:
    import requests

    creds = credentials()
    if not creds or not url.startswith("https://"):
        return None
    try:
        resp = requests.get(url, auth=creds, timeout=30, allow_redirects=True)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"WhatsApp media download failed: {type(e).__name__}")
        return None
    if resp.status_code != 200 or not resp.content or len(resp.content) > MAX_MEDIA_BYTES:
        logger.warning(f"WhatsApp media download HTTP {resp.status_code}, {len(resp.content or b'')} bytes")
        return None
    return resp.content, (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()


def send_message(to: str, body: str | None = None, media_url: str | None = None) -> bool:
    import requests

    creds = credentials()
    if not creds:
        return False
    data: dict[str, str] = {"From": os.getenv("TWILIO_WHATSAPP_FROM", "").strip() or DEFAULT_FROM, "To": to}
    if body:
        data["Body"] = body[:MAX_BODY]
    if media_url:
        data["MediaUrl"] = media_url
    try:
        resp = requests.post(TWILIO_API.format(sid=creds[0]), data=data, auth=creds, timeout=20)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"WhatsApp send failed: {type(e).__name__}")
        return False
    if resp.status_code >= 300:
        logger.warning(f"WhatsApp send HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    return True


# ── One incoming message ───────────────────────────────────────────────────
def welcome_text(lang: str, strings: dict[str, dict[str, str]]) -> str:
    s = {**strings.get("en", {}), **strings.get(lang, {})}
    lines = [f"🌾 *Fasal Clinic* · {s.get('welcome_title', '')}", "", s.get("welcome_list", "")]
    lines += [f"{i}. {s.get(f'welcome_f{i}', '')}" for i in range(1, 6)]
    lines += ["", "🎙️ " + s.get("ask_title", ""),
              "🌐 हिंदी · छत्तीसगढ़ी · मराठी · ಕನ್ನಡ · தமிழ் · తెలుగు · বাংলা · ଓଡ଼ିଆ · ਪੰਜਾਬੀ · ગુજરાતી · English"]
    return "\n".join(x for x in lines if x is not None)


def handle_message(
    form: dict[str, str],
    *,
    base_url: str,
    transcribe: Callable[[bytes, str, str | None], str | None],
    answer: Callable[[dict[str, Any]], dict[str, Any]],
    diagnose_photo: Callable[[bytes, str, str, dict[str, Any]], dict[str, Any] | None],
    languages: list[dict[str, Any]],
    strings: dict[str, dict[str, str]],
    send: Callable[..., bool] = send_message,
    download: Callable[[str], tuple[bytes, str] | None] = download_media,
    memory: Memory = MEMORY,
) -> dict[str, Any]:
    """Handle one Twilio WhatsApp message end to end; returns what was sent (for logs and tests)."""
    who = (form.get("From") or "").strip()
    if not who:
        return {"sent": False, "why": "no_sender"}
    if not memory.first_time(form.get("MessageSid")):
        return {"sent": False, "why": "duplicate"}
    user = memory.get(who)
    text = (form.get("Body") or "").strip()
    try:
        n_media = int(form.get("NumMedia") or 0)
    except ValueError:
        n_media = 0
    media_type = (form.get("MediaContentType0") or "").lower()

    def reply(body: str, audio: str | None = None, kind: str = "answer") -> dict[str, Any]:
        ok = send(who, body=body)
        if audio:
            send(who, media_url=base_url.rstrip("/") + audio)
        return {"sent": ok, "kind": kind, "lang": user.get("lang"), "audio": bool(audio)}

    # 1. A photo: run the crop-disease pipeline on it
    if n_media and media_type.startswith("image/"):
        got = download(form.get("MediaUrl0") or "")
        lang = pick_lang(text, user.get("lang")) if text else (user.get("lang") or "hi")
        if not got:
            return reply(strings.get(lang, strings["en"]).get("transcribe_failed", "Sorry, please try again."),
                         kind="error")
        out = diagnose_photo(got[0], text, lang, user)
        if not out:
            return reply(strings.get(lang, strings["en"]).get("error_generic", "Sorry, please try again."),
                         kind="error")
        user["lang"] = lang
        return reply(out["reply"], out.get("audio"), kind="photo")

    # 2. A voice note: transcribe it
    if n_media and media_type.startswith("audio/"):
        got = download(form.get("MediaUrl0") or "")
        heard = transcribe(got[0], got[1] or media_type, user.get("lang")) if got else None
        if not heard:
            lang = user.get("lang") or "hi"
            return reply(strings.get(lang, strings["en"]).get("transcribe_failed",
                                                              "Sorry, I could not hear that. Please send it again."),
                         kind="error")
        text = heard

    if not text:
        return reply(welcome_text(user.get("lang") or "hi", strings), kind="welcome")

    # 3. "Marathi" / "मराठी": switch language
    code = language_command(text, languages)
    if code:
        user["lang"] = code
        return reply(welcome_text(code, strings), kind="language")

    # 4. "hi" / "नमस्ते": the menu
    if is_greeting(text) and not n_media:
        lang = user.get("lang") or ("en" if script_lang(text) == "en" else "hi")
        return reply(welcome_text(lang, strings), kind="welcome")

    # 5. A question: the same voice pipeline as the app
    lang = pick_lang(text, user.get("lang"))
    user["lang"] = lang
    out = answer({"text": text, "lang": lang, "context": user.get("context") or {},
                  "history": user.get("history") or []})
    user["context"] = out.get("context") or user.get("context") or {}
    hist = (user.get("history") or []) + [{"role": "farmer", "content": text},
                                          {"role": "assistant", "content": out.get("reply") or ""}]
    user["history"] = hist[-HISTORY_TURNS:]
    body = out.get("reply") or ""
    if heard_prefix := (f"🎙️ _{text}_\n\n" if n_media else ""):
        body = heard_prefix + body
    if out.get("need") == "photo":
        body += "\n\n📷"
    return reply(body, out.get("audio"), kind=str(out.get("intent") or "answer"))
