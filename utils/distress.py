"""
Distress safety net. Farmer distress is real in India (crop failure, debt). When a farmer sounds
hopeless or mentions ending their life, Fasal Clinic stops being a crop advisor for that turn: it
answers gently, gives Tele-MANAS (14416, free, 24x7, government mental-health line, every Indian
language) and the Kisan Call Centre, and the app opens the phone's dialer with 14416 filled in.

Detection: the intent LLM's "distress" flag (any language), plus these phrase rules as a safety net
when the LLM is unavailable. Rules are deliberately about hopelessness and self-harm, not ordinary
crop worry ("फसल खराब हो गई" alone is a crop-loss question, not distress).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

TELE_MANAS = "14416"
KISAN = "1800-180-1551"
EMERGENCY = "112"

# Lower-cased, NFC; matched as substrings of the normalised text
PHRASES: tuple[str, ...] = (
    # Hindi / Chhattisgarhi (Devanagari)
    "जीने का मन नहीं", "जीना नहीं चाहता", "जीना नहीं चाहती", "मर जाना चाहता", "मर जाना चाहती", "मर जाऊं",
    "मर जाऊँ", "मरना चाहता", "मरना चाहती", "आत्महत्या", "खुदकुशी", "ख़ुदकुशी", "जान दे दूं", "जान दे दूँ",
    "ज़हर खा", "जहर खा", "कीटनाशक पी", "दवा पी लूं", "दवा पी लूँ", "फांसी", "फाँसी", "जिंदगी खत्म", "ज़िंदगी ख़त्म",
    "जिंदगी से तंग", "सब खत्म कर", "कोई रास्ता नहीं बचा", "जिए के मन नइ", "मर जाहूँ", "मरे के मन",
    # Marathi
    "आत्महत्या करणार", "जगायचे नाही", "जगायचं नाही", "मरावेसे वाटते", "मरावंसं वाटतं", "विष पिणार",
    # Romanised Hindi / Hinglish
    "jeene ka man nahi", "jina nahi chahta", "jeena nahi chahta", "marna chahta", "mar jaunga", "mar jaun",
    "aatmahatya", "atmahatya", "khudkushi", "zehar kha", "jahar kha", "fansi", "suicide",
    # English
    "kill myself", "end my life", "want to die", "don't want to live", "dont want to live",
    "no reason to live", "take my life", "drink pesticide", "drink poison", "hang myself", "better off dead",
    # Bengali, Odia, Punjabi, Gujarati, Kannada, Telugu, Tamil
    "আত্মহত্যা", "মরে যেতে চাই", "বাঁচতে চাই না", "ଆତ୍ମହତ୍ୟା", "ମରିଯିବାକୁ ଚାହେଁ", "ਖੁਦਕੁਸ਼ੀ", "ਮਰ ਜਾਣਾ ਚਾਹੁੰਦਾ",
    "આત્મહત્યા", "મરી જવું છે", "ಆತ್ಮಹತ್ಯೆ", "ಸಾಯಬೇಕು", "ఆత్మహత్య", "చనిపోవాలని", "தற்கொலை", "சாக வேண்டும்",
    "வாழ விருப்பமில்லை",
)


def _norm(text: Any) -> str:
    s = unicodedata.normalize("NFC", str(text or "")).lower()
    s = s.replace("़", "")  # nukta: ज़ -> ज
    return re.sub(r"\s+", " ", s)


_NORM_PHRASES = tuple(_norm(p) for p in PHRASES)


def rule_distress(text: Any) -> bool:
    t = _norm(text)
    return bool(t) and any(p in t for p in _NORM_PHRASES)


REPLY: dict[str, str] = {
    "en": "I'm really sorry you are going through this. You are not alone, and help is here right now. "
          "Please call Tele-MANAS on 14416, it is free, any time, in your language. I am opening the call for you. "
          "For crop loss help, the Kisan Call Centre is 1800-180-1551. If you are in danger, call 112.",
    "hi": "मुझे बहुत दुख है कि आप इतनी मुश्किल में हैं। आप अकेले नहीं हैं, मदद अभी मौजूद है। "
          "कृपया टेली-मानस पर 14416 पर कॉल कीजिए, यह मुफ़्त है, चौबीसों घंटे, आपकी भाषा में। मैं कॉल खोल रहा हूँ। "
          "फसल नुकसान की मदद के लिए किसान कॉल सेंटर 1800-180-1551 है। ख़तरा हो तो 112 पर कॉल करें।",
    "hne": "मोला अब्बड़ दुख हे के तुमन अतेक तकलीफ म हव। तुमन अकेल्ला नइ हव, मदद अभी हे। "
           "टेली-मानस 14416 म फोन करव, ए मुफ्त हे, दिन-रात, तुंहर भाखा म। मैं फोन खोलत हंव। "
           "फसल नुकसान बर किसान कॉल सेंटर 1800-180-1551 हे। खतरा होय त 112 म फोन करव।",
    "mr": "तुम्ही इतक्या अडचणीत आहात याचं मला खूप दुःख आहे. तुम्ही एकटे नाही, मदत आत्ता उपलब्ध आहे. "
          "कृपया टेली-मानस 14416 वर कॉल करा, ते मोफत आहे, कधीही, तुमच्या भाषेत. मी कॉल उघडत आहे. "
          "पीक नुकसानीसाठी किसान कॉल सेंटर 1800-180-1551 आहे. धोका असल्यास 112 वर कॉल करा.",
    "bn": "আপনি এত কষ্টের মধ্যে আছেন জেনে আমি সত্যিই দুঃখিত। আপনি একা নন, সাহায্য এখনই আছে। "
          "দয়া করে টেলি-মানস 14416 নম্বরে ফোন করুন, এটি বিনামূল্যে, যেকোনো সময়, আপনার ভাষায়। আমি কলটি খুলে দিচ্ছি। "
          "ফসলের ক্ষতির জন্য কিষাণ কল সেন্টার 1800-180-1551। বিপদে থাকলে 112 নম্বরে ফোন করুন।",
    "or": "ଆପଣ ଏତେ କଷ୍ଟରେ ଅଛନ୍ତି ଶୁଣି ମୁଁ ବହୁତ ଦୁଃଖିତ। ଆପଣ ଏକା ନୁହଁନ୍ତି, ସାହାଯ୍ୟ ଏବେ ଅଛି। "
          "ଦୟାକରି ଟେଲି-ମାନସ 14416 କୁ ଫୋନ କରନ୍ତୁ, ଏହା ମାଗଣା, ଯେକୌଣସି ସମୟରେ, ଆପଣଙ୍କ ଭାଷାରେ। ମୁଁ କଲ ଖୋଲୁଛି। "
          "ଫସଲ କ୍ଷତି ପାଇଁ କିଷାନ କଲ ସେଣ୍ଟର 1800-180-1551। ବିପଦରେ ଥିଲେ 112 କୁ ଫୋନ କରନ୍ତୁ।",
    "pa": "ਮੈਨੂੰ ਬਹੁਤ ਦੁੱਖ ਹੈ ਕਿ ਤੁਸੀਂ ਇੰਨੀ ਮੁਸ਼ਕਲ ਵਿੱਚ ਹੋ। ਤੁਸੀਂ ਇਕੱਲੇ ਨਹੀਂ ਹੋ, ਮਦਦ ਹੁਣੇ ਮੌਜੂਦ ਹੈ। "
          "ਕਿਰਪਾ ਕਰਕੇ ਟੈਲੀ-ਮਾਨਸ 14416 'ਤੇ ਕਾਲ ਕਰੋ, ਇਹ ਮੁਫ਼ਤ ਹੈ, ਕਿਸੇ ਵੀ ਵੇਲੇ, ਤੁਹਾਡੀ ਭਾਸ਼ਾ ਵਿੱਚ। ਮੈਂ ਕਾਲ ਖੋਲ੍ਹ ਰਿਹਾ ਹਾਂ। "
          "ਫਸਲ ਦੇ ਨੁਕਸਾਨ ਲਈ ਕਿਸਾਨ ਕਾਲ ਸੈਂਟਰ 1800-180-1551 ਹੈ। ਖ਼ਤਰਾ ਹੋਵੇ ਤਾਂ 112 'ਤੇ ਕਾਲ ਕਰੋ।",
    "gu": "તમે આટલી મુશ્કેલીમાં છો તે જાણીને મને ખૂબ દુઃખ છે. તમે એકલા નથી, મદદ હમણાં જ છે. "
          "કૃપા કરીને ટેલી-માનસ 14416 પર કૉલ કરો, તે મફત છે, ગમે ત્યારે, તમારી ભાષામાં. હું કૉલ ખોલું છું. "
          "પાકના નુકસાન માટે કિસાન કૉલ સેન્ટર 1800-180-1551 છે. જોખમ હોય તો 112 પર કૉલ કરો.",
    "kn": "ನೀವು ಇಷ್ಟು ಕಷ್ಟದಲ್ಲಿದ್ದೀರಿ ಎಂದು ನನಗೆ ತುಂಬಾ ದುಃಖವಾಗಿದೆ. ನೀವು ಒಬ್ಬಂಟಿಯಲ್ಲ, ಸಹಾಯ ಈಗಲೇ ಇದೆ. "
          "ದಯವಿಟ್ಟು ಟೆಲಿ-ಮಾನಸ್ 14416 ಗೆ ಕರೆ ಮಾಡಿ, ಇದು ಉಚಿತ, ಯಾವಾಗ ಬೇಕಾದರೂ, ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ. ನಾನು ಕರೆ ತೆರೆಯುತ್ತಿದ್ದೇನೆ. "
          "ಬೆಳೆ ನಷ್ಟಕ್ಕೆ ಕಿಸಾನ್ ಕಾಲ್ ಸೆಂಟರ್ 1800-180-1551. ಅಪಾಯವಿದ್ದರೆ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
    "te": "మీరు ఇంత కష్టంలో ఉన్నారని నాకు చాలా బాధగా ఉంది. మీరు ఒంటరి కాదు, సహాయం ఇప్పుడే ఉంది. "
          "దయచేసి టెలి-మానస్ 14416 కు కాల్ చేయండి, ఇది ఉచితం, ఎప్పుడైనా, మీ భాషలో. నేను కాల్ తెరుస్తున్నాను. "
          "పంట నష్టానికి కిసాన్ కాల్ సెంటర్ 1800-180-1551. ప్రమాదంలో ఉంటే 112 కు కాల్ చేయండి.",
    "ta": "நீங்கள் இவ்வளவு கஷ்டத்தில் இருப்பது எனக்கு மிகவும் வருத்தமாக உள்ளது. நீங்கள் தனியாக இல்லை, உதவி இப்போதே உள்ளது. "
          "தயவுசெய்து டெலி-மானஸ் 14416 க்கு அழைக்கவும், இது இலவசம், எந்த நேரத்திலும், உங்கள் மொழியில். நான் அழைப்பைத் திறக்கிறேன். "
          "பயிர் இழப்புக்கு கிசான் கால் சென்டர் 1800-180-1551. ஆபத்தில் இருந்தால் 112 ஐ அழைக்கவும்.",
}

# The WhatsApp version: numbers on their own lines so WhatsApp makes them tappable
WA_CALL_LINES: dict[str, str] = {
    "en": "📞 Tap to call Tele-MANAS (free, 24x7): 14416\n📞 Kisan Call Centre: 1800-180-1551\n🚨 Emergency: 112",
    "hi": "📞 टेली-मानस पर कॉल के लिए टैप करें (मुफ़्त, 24x7): 14416\n📞 किसान कॉल सेंटर: 1800-180-1551\n🚨 आपातकाल: 112",
}


def reply(lang: str) -> str:
    return REPLY.get((lang or "en").lower()) or REPLY["en"]


def call_lines(lang: str) -> str:
    return WA_CALL_LINES.get((lang or "en").lower()) or WA_CALL_LINES["en"]


def card(lang: str = "en") -> dict[str, Any]:
    """The /api/voice card for a distress turn: the app shows a call screen and opens the dialer."""
    return {
        "type": "distress",
        "data": {
            "primary_tel": f"tel:{TELE_MANAS}",
            "numbers": [
                {"key": "tele_manas", "name": "Tele-MANAS", "number": TELE_MANAS, "tel": f"tel:{TELE_MANAS}"},
                {"key": "kisan_call_center", "name": "Kisan Call Centre", "number": KISAN,
                 "tel": "tel:" + KISAN.replace("-", "")},
                {"key": "emergency", "name": "Emergency", "number": EMERGENCY, "tel": f"tel:{EMERGENCY}"},
            ],
        },
    }


__all__ = ["rule_distress", "reply", "card", "call_lines", "TELE_MANAS", "KISAN"]
