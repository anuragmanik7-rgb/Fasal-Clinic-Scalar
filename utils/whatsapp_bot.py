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
import time
from collections import OrderedDict
from typing import Any, Callable

from utils.leaf_crops import leaf_crops_line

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


# Words that mark Devanagari text as Marathi or Chhattisgarhi rather than Hindi
MARATHI_WORDS = {"आहे", "आहेत", "माझ्या", "माझा", "माझी", "माझे", "नाही", "पाहिजे", "मध्ये", "आणि", "तुम्ही", "झाले",
                 "झाला", "झाली", "शेतात", "द्या", "सांगा", "उद्या", "कधी", "काय", "कसा", "कशी", "करायचे", "येईल",
                 "पडेल", "पाऊस", "भात", "कापूस", "आमच्या", "आम्हाला", "मला", "किती", "दर", "कोणते", "होईल", "मिळेल"}
CHHATTISGARHI_WORDS = {"मोला", "तोला", "तुंहर", "हमर", "होही", "होगे", "काबर", "कइसे", "कइसन", "हवय", "हावय", "हंव",
                       "रहिस", "गिरही", "बरसही", "जाही", "आही", "दिही", "बतावव", "बताव", "नइ", "मोर", "तोर", "म",
                       "कतका", "कोन", "बर", "गे", "हस", "करंव", "देहू", "लगही", "मिलही", "करय", "हावे", "हवे"}


def devanagari_lang(text: str, hint: str | None = None) -> str:
    """Hindi, Marathi or Chhattisgarhi, from the words of a Devanagari text (all three share the script).
    `hint` is what the speech model heard ("mr" survives; it never says Chhattisgarhi)."""
    words = set(re.findall(r"[\u0900-\u097F]+", text or ""))
    hne, mr = len(words & CHHATTISGARHI_WORDS), len(words & MARATHI_WORDS)
    if hne and hne >= mr:
        return "hne"
    if mr or hint == "mr":
        return "mr"
    return "hi"


def pick_lang(text: str, current: str | None, hint: str | None = None) -> str:
    """The language of THIS message: its script, and for Devanagari its words. No letters -> the last one."""
    code = script_lang(text)
    if code is None:
        return current or "hi"
    if code == "hi":
        return devanagari_lang(text, hint)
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


# language names as farmers say them in other languages ("कन्नड़ में बोलो")
LANG_WORDS = {
    "hi": ["हिंदी", "हिन्दी", "ಹಿಂದಿ", "హిందీ", "இந்தி", "hindi"],
    "kn": ["कन्नड़", "कन्नड", "ಕನ್ನಡ", "కన్నడ", "கன்னட", "kannada"],
    "mr": ["मराठी", "ಮರಾಠಿ", "మరాఠీ", "மராத்தி", "marathi"],
    "te": ["तेलुगु", "तेलगु", "ತೆಲುಗು", "తెలుగు", "தெலுங்கு", "telugu"],
    "ta": ["तमिल", "ತಮಿಳು", "తమిళ", "தமிழ்", "தமிழ", "tamil"],
    "hne": ["छत्तीसगढ़ी", "छत्तीसगढी", "chhattisgarhi", "chattisgarhi"],
    "en": ["अंग्रेज़ी", "अंग्रेजी", "इंग्लिश", "ಇಂಗ್ಲಿಷ್", "ఇంగ్లీష్", "ஆங்கில", "english"],
}
# words that turn a language name into a request: "in", "में", "-ಲ್ಲಿ", "లో", "-இல்", "speak", "बोलो", "reply"...
REPLY_CUES = ["में", "मे ", "मधे", "मध्ये", "mein", "me ", " in ", "ಲ್ಲಿ", "లో", "இல்", "ல்", "बोल", "जवाब", "बात",
              "reply", "speak", "talk", "answer", "jawab", "bolo", "batao", "bataiye", "bolna", "language", "bhasha",
              "भाषा", "बताओ", "बताइए", "समझाओ", "ಮಾತ", "ಹೇಳ", "మాట్లాడ", "చెప్ప", "பேசு", "சொல்", "बोला", "सांगा"]


# "in <language>" endings: ಕನ್ನಡ-ದಲ್ಲಿ, తెలుగు-లో, தமிழ்-இல், मराठी-त
LOC_SUFFIX = ("ದಲ್ಲಿ", "ಲ್ಲಿ", "ದಲ್ಲೇ", "లో", "ில்", "இல்", "ல்", "த்தில்", "त", "ीत", "मध्ये")


def asked_lang(text: str, allowed: set[str]) -> tuple[str, bool] | None:
    """A farmer asking for a reply language anywhere in a message ("कन्नड़ में बोलो", "please reply in Tamil",
    "ಕನ್ನಡದಲ್ಲಿ ಹೇಳಿ", "Kannada mein jawab do ... dhaan ka bhav") -> (code, only_the_request).
    The language word must sit right next to a request word, so "Tamil Nadu weather" is not a request."""
    t = " " + _norm(text) + " "
    words = t.split()
    for code, names in LANG_WORDS.items():
        if code not in allowed:
            continue
        for i, w in enumerate(words):
            hit = next((n for n in names if (w == n if n.isascii() else n in w)), None)
            if not hit:
                continue
            # the word itself carries the request ("ಕನ್ನಡದಲ್ಲಿ", "తెలుగులో", "मराठीत"), or a request word is close by
            suffix = w.replace(hit, "", 1)
            near = words[max(0, i - 3):i] + words[i + 1:i + 4]
            if (not hit.isascii() and any(suffix.startswith(x) for x in LOC_SUFFIX)) or any(c.strip() and any(c.strip() in x for x in near)
                                                                for c in REPLY_CUES):
                rest = [x for x in words if x != w and not any(c.strip() and c.strip() in x for c in REPLY_CUES)
                        and x not in ("please", "only", "now", "से", "अब", "कृपया", "plz", "pls", "me", "to", "do", "dijiye",
                                      "दीजिए", "दो", "करो", "करें")]
                return code, len(rest) <= 1
    return None


def is_greeting(text: str) -> bool:
    return _norm(text) in GREETINGS


# ── Per-farmer memory ──────────────────────────────────────────────────────
MEDIA_RETRY_WAITS_S = (0, 1.5, 3.0)
# WhatsApp cannot attach a voice note to a photo: a photo and the voice note or text sent just before or after it
# are one question about the same leaf
PHOTO_PAIR_S = 30  # seconds: only a photo and a voice note sent together are one question
# a follow-up about these is not about the photo
NOT_PHOTO_INTENTS = {"market", "weather", "water", "loss", "helpline"}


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
    import time

    resp = None
    for wait in MEDIA_RETRY_WAITS_S:  # the file is sometimes not ready the moment the message arrives (HTTP 404)
        if wait:
            time.sleep(wait)
        try:
            resp = requests.get(url, auth=creds, timeout=30, allow_redirects=True)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"WhatsApp media download failed: {type(e).__name__}")
            continue
        if resp.status_code == 200 and resp.content:
            break
        logger.warning(f"WhatsApp media download HTTP {resp.status_code}, {len(resp.content or b'')} bytes")
        if resp.status_code not in (404, 429) and resp.status_code < 500:
            return None
    if resp is None or resp.status_code != 200 or not resp.content or len(resp.content) > MAX_MEDIA_BYTES:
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
    lines = [f"🌾 *Fasal Clinic* · {s.get('welcome_title', '')}", "", "🍃 *" + leaf_crops_line(lang) + "*",
             "", s.get("welcome_list", "")]
    lines += [f"{i}. {s.get(f'welcome_f{i}', '')}" for i in range(1, 6)]
    lines += ["", "🎙️ " + s.get("ask_title", ""),
              "🌐 हिंदी · ಕನ್ನಡ · मराठी · తెలుగు · தமிழ் · छत्तीसगढ़ी · English (+ more soon)"]
    return "\n".join(x for x in lines if x is not None)


# ── Crop-loss claim photos: each photo saved with time and place, the farmer gets an update ──
LOSS_PHOTO_MSG = {
    "en": ("📷 Photo {n} saved for your crop-loss claim *{id}* ({time}{place}). Send {more} more photos of the "
           "damaged field, close up and wide. Report within 72 hours: call *14447*{left}."),
    "hi": ("📷 फोटो {n} आपके फसल नुकसान क्लेम *{id}* में सेव हो गई ({time}{place})। खराब खेत की {more} और फोटो "
           "भेजिए, पास से और दूर से। 72 घंटे के अंदर सूचना दें: *14447* पर कॉल करें{left}।"),
    "hne": ("📷 फोटो {n} तुंहर फसल नुकसान क्लेम *{id}* म सेव होगे ({time}{place})। खराब खेत के {more} अउ फोटो "
            "भेजव, तीर ले अउ दुरिहा ले। 72 घंटा के भीतर बताव: *14447* म फोन करव{left}।"),
    "mr": ("📷 फोटो {n} तुमच्या पीक नुकसान दाव्यात *{id}* जतन झाला ({time}{place}). खराब शेताचे आणखी {more} फोटो "
           "पाठवा, जवळून आणि लांबून. 72 तासांत कळवा: *14447* वर कॉल करा{left}."),
}
LOSS_DONE_MSG = {
    "en": ("✅ {n} photos saved with time and place in claim *{id}*.\nNext: call *14447* and give this claim number. "
           "Keep Aadhaar, bank passbook and land record ready{left}."),
    "hi": ("✅ क्लेम *{id}* में {n} फोटो समय और जगह के साथ सेव हो गईं।\nअगला कदम: *14447* पर कॉल करके यह क्लेम नंबर "
           "बताइए। आधार, बैंक पासबुक और ज़मीन का रिकॉर्ड तैयार रखिए{left}।"),
    "hne": ("✅ क्लेम *{id}* म {n} फोटो समय अउ जगह के संग सेव होगे।\nअगला कदम: *14447* म फोन करके ए क्लेम नंबर "
            "बताव। आधार, बैंक पासबुक अउ जमीन के रिकॉर्ड तियार राखव{left}।"),
    "mr": ("✅ दावा *{id}* मध्ये {n} फोटो वेळ आणि ठिकाणासह जतन झाले.\nपुढे: *14447* वर कॉल करून हा दावा क्रमांक "
           "सांगा. आधार, बँक पासबुक आणि जमिनीचा उतारा तयार ठेवा{left}."),
}
LEFT_WORDS = {"en": " ({h} hours left)", "hi": " ({h} घंटे बाकी)", "hne": " ({h} घंटा बाकी)", "mr": " ({h} तास बाकी)"}
LOSS_PHOTOS_WANTED = 3

WAIT_TEXT = {
    "en": "⏳ Got it! Working on your request. The reply takes 30–50 seconds, please wait.",
    "hi": "⏳ आपका संदेश मिल गया! जवाब तैयार हो रहा है, 30–50 सेकंड लगेंगे, कृपया रुकिए।",
    "hne": "⏳ तुंहर संदेस मिलगे! जवाब बनत हे, 30–50 सेकंड लगही, थोरकुन रुकव।",
    "mr": "⏳ तुमचा संदेश मिळाला! उत्तर तयार होत आहे, 30–50 सेकंद लागतील, कृपया थांबा.",
    "kn": "⏳ ನಿಮ್ಮ ಸಂದೇಶ ಸಿಕ್ಕಿದೆ! ಉತ್ತರ ತಯಾರಾಗುತ್ತಿದೆ, 30–50 ಸೆಕೆಂಡ್ ಬೇಕು, ದಯವಿಟ್ಟು ಕಾಯಿರಿ.",
    "te": "⏳ మీ సందేశం అందింది! సమాధానం సిద్ధమవుతోంది, 30–50 సెకన్లు పడుతుంది, దయచేసి వేచి ఉండండి.",
    "ta": "⏳ உங்கள் செய்தி கிடைத்தது! பதில் தயாராகிறது, 30–50 வினாடிகள் ஆகும், தயவுசெய்து காத்திருங்கள்.",
    "bn": "⏳ আপনার বার্তা পেয়েছি! উত্তর তৈরি হচ্ছে, 30–50 সেকেন্ড লাগবে, অনুগ্রহ করে অপেক্ষা করুন।",
    "gu": "⏳ તમારો સંદેશ મળ્યો! જવાબ તૈયાર થઈ રહ્યો છે, 30–50 સેકન્ડ લાગશે, કૃપા કરીને રાહ જુઓ.",
    "pa": "⏳ ਤੁਹਾਡਾ ਸੁਨੇਹਾ ਮਿਲ ਗਿਆ! ਜਵਾਬ ਤਿਆਰ ਹੋ ਰਿਹਾ ਹੈ, 30–50 ਸਕਿੰਟ ਲੱਗਣਗੇ, ਕਿਰਪਾ ਕਰਕੇ ਉਡੀਕ ਕਰੋ।",
    "or": "⏳ ଆପଣଙ୍କ ବାର୍ତ୍ତା ମିଳିଲା! ଉତ୍ତର ପ୍ରସ୍ତୁତ ହେଉଛି, 30–50 ସେକେଣ୍ଡ ଲାଗିବ, ଦୟାକରି ଅପେକ୍ଷା କରନ୍ତୁ।",
}
# A language asked for on its own: the next answer comes in it
ONCE_TEXT = {
    "en": "👍 OK. Ask your question and the next answer will be in English.",
    "hi": "👍 ठीक है। अपना सवाल पूछिए, अगला जवाब हिंदी में आएगा।",
    "hne": "👍 ठीक हे। अपन सवाल पूछव, अगला जवाब छत्तीसगढ़ी म आही।",
    "mr": "👍 ठीक आहे. तुमचा प्रश्न विचारा, पुढचे उत्तर मराठीत येईल.",
    "kn": "👍 ಸರಿ. ನಿಮ್ಮ ಪ್ರಶ್ನೆ ಕೇಳಿ, ಮುಂದಿನ ಉತ್ತರ ಕನ್ನಡದಲ್ಲಿ ಬರುತ್ತದೆ.",
    "te": "👍 సరే. మీ ప్రశ్న అడగండి, తదుపరి సమాధానం తెలుగులో వస్తుంది.",
    "ta": "👍 சரி. உங்கள் கேள்வியைக் கேளுங்கள், அடுத்த பதில் தமிழில் வரும்.",
    "bn": "👍 ঠিক আছে। আপনার প্রশ্ন করুন, পরের উত্তর বাংলায় আসবে।",
    "gu": "👍 બરાબર. તમારો પ્રશ્ન પૂછો, આગળનો જવાબ ગુજરાતીમાં આવશે.",
    "pa": "👍 ਠੀਕ ਹੈ। ਆਪਣਾ ਸਵਾਲ ਪੁੱਛੋ, ਅਗਲਾ ਜਵਾਬ ਪੰਜਾਬੀ ਵਿੱਚ ਆਵੇਗਾ।",
    "or": "👍 ଠିକ ଅଛି। ଆପଣଙ୍କ ପ୍ରଶ୍ନ ପଚାରନ୍ତୁ, ପରବର୍ତ୍ତୀ ଉତ୍ତର ଓଡ଼ିଆରେ ଆସିବ।",
}

TAP_WORDS = {"en": "Tap to call", "hi": "एक टैप में कॉल करें", "hne": "एक टैप म फोन करव", "mr": "एका टॅपमध्ये कॉल करा",
             "kn": "ಒಂದು ಟ್ಯಾಪ್‌ನಲ್ಲಿ ಕರೆ ಮಾಡಿ", "te": "ఒక్క ట్యాప్‌తో కాల్ చేయండి", "ta": "ஒரே தட்டலில் அழைக்கவும்"}
KCC_WORD = {"en": "Kisan Call Centre", "hi": "किसान कॉल सेंटर", "hne": "किसान कॉल सेंटर", "mr": "किसान कॉल सेंटर",
            "kn": "ಕಿಸಾನ್ ಕಾಲ್ ಸೆಂಟರ್", "te": "కిసాన్ కాల్ సెంటర్", "ta": "கிசான் அழைப்பு மையம்"}
INSURANCE_WORD = {"en": "crop insurance", "hi": "फसल बीमा", "hne": "फसल बीमा", "mr": "पीक विमा",
                  "kn": "ಬೆಳೆ ವಿಮೆ", "te": "పంట బీమా", "ta": "பயிர் காப்பீடு"}


def about_the_photo(text: str) -> bool:
    """A follow-up to a photo is about that leaf unless it asks for a price, weather, water, a loss claim or a
    helpline, or sounds like distress (that always goes to the safety net)."""
    try:
        from utils.distress import rule_distress
        if rule_distress(text):
            return False
        from utils.voice_intent import rule_parse
        return rule_parse(text).get("intent") not in NOT_PHOTO_INTENTS
    except Exception:  # noqa: BLE001 - unsure: answer it as a normal question
        return False


def loss_photo_update(user: dict[str, Any], lang: str, *, now: Any = None, save: Callable[[str, int], None] | None = None,
                      hours_left: int | None = None) -> str:
    """Record one claim photo for this farmer and return the update message."""
    import secrets
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    now = now or datetime.now(ist)
    claim = user.get("claim") or {}
    if not claim.get("id"):
        claim = {"id": f"FC-{now:%y%m%d}-{secrets.randbelow(9000) + 1000}", "photos": 0, "created": now.isoformat()}
    claim["photos"] = int(claim.get("photos") or 0) + 1
    user["claim"] = claim
    if save:
        save(claim["id"], claim["photos"])
    tl = lang if lang in LOSS_PHOTO_MSG else "en"
    place = ((user.get("context") or {}).get("district") or "")
    left = LEFT_WORDS[tl].format(h=hours_left) if hours_left is not None else ""
    if claim["photos"] >= LOSS_PHOTOS_WANTED:
        done = LOSS_DONE_MSG[tl].format(n=claim["photos"], id=claim["id"], left=left)
        # the claim message itself, filled in: the farmer forwards it to the insurer or reads it on 14447
        if claim["photos"] == LOSS_PHOTOS_WANTED:
            try:
                from utils.claim_intimation import build
                ctx = user.get("context") or {}
                m = build(lang=lang, crop=ctx.get("crop"), cause=user.get("claim_cause") or "weather",
                          loss_at=user.get("claim_loss_day"), state=ctx.get("state"), district=ctx.get("district"),
                          record_id=claim["id"], now=now)
                if m:
                    done += "\n\n" + m["text"] + ("\n\n" + m["text_en"] if m["lang"] != "en" else "")
            except Exception:  # noqa: BLE001 - the update itself still goes out
                pass
        return done
    return LOSS_PHOTO_MSG[tl].format(n=claim["photos"], id=claim["id"], time=f"{now:%d %b %H:%M}",
                                     place=f", {place}" if place else "", more=LOSS_PHOTOS_WANTED - claim["photos"],
                                     left=left)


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
    storm: Callable[[dict[str, Any], str], dict[str, Any] | None] | None = None,
    save_loss_photo: Callable[[bytes, str, int], None] | None = None,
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
    allowed = {str(x.get("code")) for x in languages if x.get("code")} or {"hi", "en"}

    def reply_lang(said: str, hint: str | None = None) -> str:
        """The reply language: one asked for (it covers this one reply only), else the language this message
        was spoken or written in."""
        once = user.pop("lang_once", None)
        if once in allowed:
            return str(once)
        code = pick_lang(said, user.get("lang"), hint)
        return code if code in allowed else (user.get("lang") or "hi")

    def please_wait(lang: str) -> None:
        """The farmer sees at once that we are on it; the answer follows in 30-50 seconds."""
        send(who, body=WAIT_TEXT.get(lang, WAIT_TEXT["en"]))

    def reply(body: str, audio: str | None = None, kind: str = "answer") -> dict[str, Any]:
        # A farmer's first message, whatever it is, also says which crops' leaves we can check
        if not user.get("welcomed"):
            user["welcomed"] = True
            if kind not in ("welcome", "language", "distress"):
                body += "\n\n🍃 " + leaf_crops_line(user.get("lang") or "hi")
        ok = send(who, body=body)
        if audio:
            send(who, media_url=base_url.rstrip("/") + audio)
        return {"sent": ok, "kind": kind, "lang": user.get("lang"), "audio": bool(audio)}

    # 1. A photo: run the crop-disease pipeline on it
    if n_media and media_type.startswith("image/"):
        got = download(form.get("MediaUrl0") or "")
        lang = reply_lang(text) if text else (user.get("lang") or "hi")
        if not got:
            return reply(strings.get(lang, strings["en"]).get("transcribe_failed", "Sorry, please try again."),
                         kind="error")
        if (user.get("context") or {}).get("last_intent") == "loss":
            # A photo after a crop-loss turn is claim evidence: save it and tell the farmer where the claim stands
            user["lang"] = lang
            data = got[0]
            msg = loss_photo_update(user, lang, hours_left=(user.get("claim_hours_left")),
                                    save=(lambda cid, n: save_loss_photo(data, cid, n)) if save_loss_photo else None)
            return reply(msg, kind="loss_photo")
        asked = user.get("last_question") or {}
        if not text and asked.get("text") and time.time() - float(asked.get("at") or 0) < PHOTO_PAIR_S:
            text = str(asked["text"])  # the voice note just before this photo is its question
        user["last_photo"] = {"raw": got[0], "at": time.time()}
        please_wait(lang)
        out = diagnose_photo(got[0], text, lang, user)
        if not out:
            return reply(strings.get(lang, strings["en"]).get("error_generic", "Sorry, please try again."),
                         kind="error")
        user["lang"] = lang
        return reply(out["reply"], out.get("audio"), kind="photo")

    # 2. A voice note: transcribe it
    if n_media and media_type.startswith("audio/"):
        got = download(form.get("MediaUrl0") or "")
        heard = None
        if got:
            # a language the farmer asked for is a hint; otherwise let the speech model hear which language it is,
            # so a Kannada voice note is heard (and answered) in Kannada even if the last chat was Hindi
            # no hint: the speech model hears which language it is, so every voice note is answered in the
            # language it was spoken in (Kannada after Chhattisgarhi is fine)
            heard = transcribe(got[0], got[1] or media_type, None)
            if heard and script_lang(heard) not in allowed:
                heard = transcribe(got[0], got[1] or media_type, user.get("lang") or "hi") or heard
            spoken_hint = getattr(heard, "lang", None)
        if not heard:
            lang = user.get("lang") or "hi"
            return reply(strings.get(lang, strings["en"]).get("transcribe_failed",
                                                              "Sorry, I could not hear that. Please send it again."),
                         kind="error")
        text = heard
    else:
        spoken_hint = None

    if not text:
        return reply(welcome_text(user.get("lang") or "hi", strings), kind="welcome")

    # 3. "Marathi" / "मराठी": switch language
    # A language asked for covers ONE reply: this message's answer, or (when the message is only the request)
    # the next answer. After that, replies follow the language spoken again.
    code = language_command(text, languages)
    if code:
        user["lang"], user["lang_once"] = code, code
        logger.info(f"WhatsApp: reply language requested={code} for the next reply")
        return reply(ONCE_TEXT.get(code, ONCE_TEXT["en"]), kind="language")
    if want := asked_lang(text, allowed):
        logger.info(f"WhatsApp: reply language requested={want[0]} only_request={want[1]}")
        user["lang_once"] = want[0]
        if want[1]:
            user["lang"] = want[0]
            return reply(ONCE_TEXT.get(want[0], ONCE_TEXT["en"]), kind="language")

    # 4. "hi" / "नमस्ते": the menu
    if is_greeting(text) and not n_media:
        lang = pick_lang(text, user.get("lang"), spoken_hint)
        lang = lang if lang in allowed else "hi"
        user["lang"] = lang
        body = welcome_text(lang, strings)
        ctx = user.get("context") or {}
        if storm and (ctx.get("district") or ctx.get("state")):
            try:
                found = storm(ctx, lang) or {}
            except Exception:  # noqa: BLE001 - the menu still goes out
                found = {}
            if found.get("notice") and found.get("past"):
                body = f"⚠️ {found['notice']}\n\n{body}"
                user["context"] = {**ctx, "last_intent": "loss"}
                user["claim_hours_left"] = found.get("hours_left")
                top = (found.get("past") or [{}])[0]
                user["claim_cause"], user["claim_loss_day"] = top.get("kind"), top.get("date")
        return reply(body, kind="welcome")

    # 5. A question: the same voice pipeline as the app
    lang = reply_lang(text, spoken_hint)
    user["lang"] = lang
    photo = user.get("last_photo") or {}
    if photo.get("raw") and time.time() - float(photo.get("at") or 0) < PHOTO_PAIR_S and about_the_photo(text):
        # WhatsApp cannot attach a voice note to a photo: this question is about the leaf just sent
        please_wait(lang)
        out_p = diagnose_photo(photo["raw"], text, lang, user)
        if out_p:
            body = (f"🎙️ _{text}_\n\n" if n_media else "") + out_p["reply"]
            return reply(body, out_p.get("audio"), kind="photo_followup")
    user["last_question"] = {"text": text, "at": time.time()}
    logger.info(f"WhatsApp: reply lang={lang} (heard={spoken_hint} script={script_lang(text)})")
    please_wait(lang)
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
        body += "\n\n📷" + ("" if out.get("intent") == "loss" else " " + leaf_crops_line(lang))
    card = out.get("card") if isinstance(out.get("card"), dict) else {}
    call = lambda num: f"{base_url.rstrip('/')}/call/{num}"  # noqa: E731 - opens the dialer, number typed in
    tap = TAP_WORDS.get(lang, TAP_WORDS["en"])
    if out.get("intent") == "distress":
        # A one-tap link straight to the call screen, then the numbers on their own lines (tappable too)
        from utils.distress import call_lines
        body += f"\n\n👉 {tap} Tele-MANAS 14416:\n{call('14416')}\n\n" + call_lines(lang)
    elif out.get("intent") == "helpline":
        body += f"\n\n👉 {tap} {KCC_WORD.get(lang, KCC_WORD['en'])} 1800-180-1551:\n{call('18001801551')}"
    elif out.get("intent") == "loss":
        data = card.get("data") if isinstance(card.get("data"), dict) else {}
        user["claim_hours_left"] = data.get("hours_left")
        top = (data.get("past") or [{}])[0]
        user["claim_cause"], user["claim_loss_day"] = top.get("kind"), top.get("date")
        if not user["claim_cause"]:
            from utils.claim_intimation import cause_from_words
            user["claim_cause"] = cause_from_words(text)
        steps = [f"• {x}" for x in (data.get("steps") or [])]
        if steps:
            body += "\n\n" + "\n".join(steps)
        body += f"\n\n👉 {tap} 14447 ({INSURANCE_WORD.get(lang, INSURANCE_WORD['en'])}):\n{call('14447')}"
        body += "\n\n📷 ⬇️"
    return reply(body, out.get("audio"), kind=str(out.get("intent") or "answer"))
