"""
Voice front door, step 1: what did the farmer ask? (docs/VOICE_API.md, POST /api/voice)

understand() turns one transcript into an intent and slots (crop, state, district, problem):
- With an LLM: one call (gpt-4o-mini first, via utils.genai_handler.generate_text) for strict
  JSON, validated against the app's crop keys and utils/locations.py, repaired from the rules
  where it left a slot out. Any failure falls back to the rules.
- Without: keyword rules for Hindi (Devanagari and romanised Hinglish), Marathi, Chhattisgarhi
  and English, plus the commonest words in the other app languages. Words are matched per token
  after normalisation (no nukta, chandrabindu -> anusvara, simple Latin spelling folds), so
  "फ़ोटो"/"फोटो" and "dhaan"/"dhan" match alike.

Slots are merged with the place the farmer picked in the app and the previous turn's context;
if a slot the intent needs is still missing, `need` says which ("crop" | "place" | "photo").
"""
from __future__ import annotations

import importlib
import json
import logging
import re
import unicodedata
from typing import Any

logger = logging.getLogger(__name__)

INTENTS = ("diagnose", "photo", "market", "weather", "water", "loss", "helpline", "chat", "unclear")
# On a tie in keyword hits, the first listed wins ("पत्ते की फोटो" is a photo check, "कीड़े से नुकसान" a diagnosis)
TIE_ORDER = ("photo", "helpline", "market", "water", "diagnose", "loss", "weather")
# Intents a bare crop or place answer ("धान", "रायपुर") can continue from the previous turn
CONTINUABLE = frozenset({"market", "weather", "water", "diagnose", "helpline"})
# Slots each intent needs before it can be answered, asked in this order
NEEDS: dict[str, tuple[str, ...]] = {"market": ("crop", "place"), "water": ("crop", "place"), "weather": ("place",)}

# Crops the market and weather advisors both accept (utils/market_data.py CROP_COMMODITIES)
CROP_KEYS = ("rice", "wheat", "maize", "tomato", "potato", "onion", "cotton", "soybean", "groundnut", "ragi",
             "sugarcane")

# ── Lexicons ─────────────────────────────────────────────────────────────────
# A word ending in "*" matches any token it starts (stems: बेच* -> बेचूं, बेचना); otherwise the
# whole token. Several words are a phrase over consecutive tokens. Spelled as people write them;
# normalize() is applied to both sides.
INTENT_WORDS: dict[str, list[str]] = {
    "photo": [
        "फोटो*", "तस्वीर*", "छायाचित्र*", "कैमरा*", "कॅमेरा*",
        "photo*", "foto*", "picture*", "pic", "pics", "camera*", "image*", "tasvir*",
    ],
    "loss": [
        "बीमा*", "नुकसान*", "मुआवज*", "क्लेम*", "बर्बाद*", "तबाह*", "विमा*", "भरपाई*", "पीएमएफबीवाई",
        "insurance*", "insure*", "loss", "losses", "damage*", "claim*", "compensation*", "bima*", "nuksan*",
        "barbad*", "pmfby", "ओलावृष्टि*", "ओले", "ओला", "ओलों", "गारपीट*", "गारपिट*", "ಆಲಿಕಲ್ಲು*", "వడగళ్ల*", "வடகள*", "ஆலங்கட்டி*", "hail*", "olavrishti*", "ole",
    ],
    "helpline": [
        "हेल्पलाइन*", "हेल्पलाईन*", "केवीके", "कृषि विज्ञान*", "कृषी विज्ञान*", "नंबर*", "क्रमांक*", "फोन*",
        "कॉल*", "संपर्क*", "अधिकारी*", "विशेषज्ञ*", "मदद", "मदत", "सहायता",
        "helpline*", "help", "kvk", "number*", "phone*", "call*", "contact*", "officer*", "expert*", "1551",
    ],
    "market": [
        "बेच*", "बिक्री*", "बिकेगा", "भाव*", "मंडी*", "मण्डी*", "बाजार*", "दाम*", "दर", "दराने", "कीमत*",
        "किंमत*", "रेट*", "खरीदी*", "खरीद*", "एमएसपी", "समर्थन मूल्य*", "हमीभाव*", "विकू*", "विकाव*",
        "विकाय*", "विकण*", "बेचव*",
        "sell*", "price*", "market*", "mandi*", "rate*", "bech*", "bhav*", "bhao", "kimat*", "msp", "kharid*",
        "procure*", "bazar*", "viku*", "vikav*", "vikay*", "vikan*",
    ],
    "water": [
        "पानी*", "पाणी*", "सिंचाई*", "सिंच*", "सींच*", "सिचाई*", "सिंचन*", "पलो*", "भिजव*",
        "irrigat*", "water*", "pani*", "sinchai*", "sichai*", "sinchan*", "drip*", "sprinkler*",
    ],
    "weather": [
        "बारिश*", "बरसात*", "बरस*", "वर्षा*", "मौसम*", "बादल*", "बादर*", "ओले", "ओलावृष्टि*", "पाला", "ठंड*",
        "गर्मी*", "लू", "तापमान*", "पूर्वानुमान*", "आंधी*", "तूफान*", "पानी गिर*", "पानी बरस*", "पानी पड*",
        "पाऊस*", "पावस*", "हवामान*", "वादळ*", "गारपीट*", "थंडी*",
        "rain*", "weather*", "forecast*", "storm*", "barish*", "barsat*", "mausam*", "mosam*", "paus*",
        "havaman*", "frost*", "hail*", "temperatur*", "heat*", "cold", "monsoon*", "cloud*",
    ],
    "diagnose": [
        "पत्त*", "पत्ती*", "पील*", "रोग*", "बीमारी*", "कीड*", "कीट*", "कीरा*", "इल्ली*", "सूंडी*", "सुंडी*",
        "धब्ब*", "दाग*", "सडन*", "सडने*", "सड", "सडा", "सडी", "सडे", "मुरझा*", "सूख*", "झुलस*", "फफूंद*",
        "माहू*", "दवा*", "दवई*", "इलाज*", "उपचार*", "छिडक*", "स्प्रे*", "छेद*", "लक्षण*", "संक्रमण*", "खराब*",
        "पान", "पाने", "पानं", "पानां*", "पानाव*", "पाना", "पिवळ*", "पिंवर*", "पिवर*", "किड*", "अळी*", "करपा*",
        "बुरशी*", "सुकत*", "सुकल*", "कुज*", "औषध*", "फवारणी*",
        "leaf*", "leaves", "yellow*", "disease*", "pest*", "insect*", "worm*", "spot*", "blight*", "rot*",
        "wilt*", "fung*", "spray*", "kida*", "kira*", "rog*", "bimari*", "patte*", "pattiya*", "peele",
        "dawa*", "ilaj*", "symptom*", "curl*", "aphid*", "caterpillar*", "mildew*", "rust", "sick", "infect*",
        "treat*", "medicine*", "pivla*", "pivli*",
    ],
    # Only when nothing above matched: a farming question for the LLM
    "chat": [
        "खाद*", "उर्वरक*", "यूरिया*", "डीएपी", "बीज*", "बुवाई*", "बोवाई*", "रोपाई*", "कटाई*", "किस्म*", "खेती*",
        "फसल*", "पीक*", "शेती*", "खत*", "बियाणे*", "पेरणी*", "लागवड*", "मिट्टी*", "माटी*", "उपज*", "उत्पादन*",
        "योजना*",
        "fertili*", "urea", "dap", "seed*", "sow*", "harvest*", "variety", "varieties", "crop*", "farm*",
        "soil*", "khad*", "beej*", "kheti*", "fasal*", "yield*", "scheme*", "yojana*",
    ],
}

# A few everyday words in the other app languages (Bengali, Odia, Punjabi, Gujarati, Kannada,
# Telugu, Tamil), so the commonest questions work there without a key too.
OTHER_INTENT_WORDS: dict[str, list[str]] = {
    "photo": ["ফটো*", "ছবি*", "ଫଟୋ*", "ਫੋਟੋ*", "ફોટો*", "ಫೋಟೋ*", "ఫోటో*", "புகைப்பட*", "போட்டோ*"],
    "loss": ["বীমা*", "ক্ষতি*", "ବୀମା*", "କ୍ଷତି*", "ਬੀਮਾ*", "ਨੁਕਸਾਨ*", "વીમ*", "નુકસાન*", "ವಿಮೆ*", "ನಷ್ಟ*", "బీమా*",
             "నష్టం*", "காப்பீடு*", "இழப்பு*"],
    "helpline": ["হেল্পলাইন*", "ਹੈਲਪਲਾਈਨ*", "હેલ્પલાઇન*", "ಸಹಾಯವಾಣಿ*", "హెల్ప్లైన్*"],
    "market": ["দাম*", "বিক্রি*", "ବିକ୍ରି*", "ଦର", "ਭਾਅ*", "ਵੇਚ*", "ਮੰਡੀ*", "ભાવ*", "વેચ*", "બજાર*", "ಬೆಲೆ*", "ದರ*",
               "ಮಾರ*", "ధర*", "అమ్మాల*", "అమ్మక*", "మార్కెట్*", "விலை*", "விற்*", "சந்தை*"],
    "water": ["জল*", "সেচ*", "ପାଣି*", "ଜଳସେଚନ*", "ਪਾਣੀ*", "ਸਿੰਚਾਈ*", "પાણી*", "પિયત*", "ನೀರು*", "ನೀರಾವರಿ*", "నీరు*",
              "నీళ్ళు*", "నీటి*", "தண்ணீர்*", "நீர்*", "பாசன*"],
    "weather": ["বৃষ্টি*", "আবহাওয়া*", "ବର୍ଷା*", "ପାଣିପାଗ*", "ਮੀਂਹ*", "ਮੌਸਮ*", "ਬਾਰਿਸ਼*", "વરસાદ*", "હવામાન*",
                "ಮಳೆ*", "ಹವಾಮಾನ*", "వర్ష*", "వాన*", "వాతావరణ*", "மழை*", "வானிலை*"],
    "diagnose": ["পাতা*", "রোগ*", "পোকা*", "ପତ୍ର*", "ରୋଗ*", "ପୋକ*", "ਪੱਤ*", "ਬਿਮਾਰੀ*", "ਕੀੜ*", "ਰੋਗ*", "પાન",
                 "પાંદડ*", "રોગ*", "જીવાત*", "ಎಲೆ*", "ರೋಗ*", "ಕೀಟ*", "ఆకు*", "తెగులు*", "పురుగు*", "இலை*", "நோய்*",
                 "பூச்சி*"],
}
for _label, _words in OTHER_INTENT_WORDS.items():
    INTENT_WORDS[_label] = INTENT_WORDS[_label] + _words

CROP_WORDS: dict[str, list[str]] = {
    "rice": ["धान*", "चावल*", "भात*", "तांदूळ*", "तांदुळ*", "rice", "paddy", "dhan", "dhaan", "chawal*", "bhaat"],
    "wheat": ["गेहूं*", "गेहू*", "गेंहू*", "गहू*", "गहूं*", "गव्हा*", "wheat", "gehun", "gehu", "gahu", "genhu"],
    "maize": ["मक्का*", "मक्के*", "मका", "मकई*", "भुट्टा*", "maize", "corn", "makka", "makai", "bhutta"],
    "tomato": ["टमाटर*", "टोमॅटो*", "टोमाटो*", "पताल*", "tomato*", "tamatar*"],
    "potato": ["आलू*", "बटाटा*", "बटाटे*", "बटाट्या*", "potato*", "aloo", "aalu", "alu", "batata"],
    "onion": ["प्याज*", "कांदा*", "कांदे*", "कांद्या*", "गोंदली*", "onion*", "pyaz*", "pyaaz*", "kanda*"],
    "cotton": ["कपास*", "कापूस*", "कापस*", "cotton*", "kapas*", "kapus*", "kapoos*"],
    "soybean": ["सोयाबीन*", "सोया*", "soybean*", "soyabean*", "soya*"],
    "groundnut": ["मूंगफली*", "मुंगफली*", "भुईमूग*", "शेंगदाणा*", "groundnut*", "peanut*", "moongphali*",
                  "mungfali*"],
    "ragi": ["रागी*", "नाचणी*", "नाचनी*", "मडुआ*", "मंडुआ*", "ragi", "nachni", "finger millet", "mandua"],
    "sugarcane": ["गन्ना*", "गन्ने*", "ऊस", "उसा*", "कुसियार*", "sugarcane*", "sugar cane", "ganna"],
}
# The same crops in the other scripts (the words the web app's crop detector uses)
OTHER_CROP_WORDS: dict[str, list[str]] = {
    "rice": ["ধান*", "চাল*", "ଧାନ*", "ਝੋਨਾ*", "ਚੌਲ*", "ડાંગર*", "ચોખા*", "ಭತ್ತ*", "ಅಕ್ಕಿ*", "వరి*", "బియ్యం*", "நெல்*",
             "அரிசி*"],
    "wheat": ["গম*", "ଗହମ*", "ਕਣਕ*", "ઘઉં*", "ಗೋಧಿ*", "గోధుమ*", "கோதுமை*"],
    "maize": ["ভুট্টা*", "ମକା*", "ਮੱਕੀ*", "મકાઈ*", "ಮೆಕ್ಕೆಜೋಳ*", "మొక్కజొన్న*", "மக்காச்சோள*"],
    "tomato": ["টমেটো*", "ଟମାଟୋ*", "ਟਮਾਟਰ*", "ટામેટા*", "ಟೊಮೇಟೊ*", "ಟೊಮ್ಯಾಟೊ*", "టమాట*", "టమోటా*", "தக்காளி*"],
    "potato": ["আলু*", "ଆଳୁ*", "ਆਲੂ*", "બટાકા*", "ಆಲೂಗಡ್ಡೆ*", "బంగాళాదుంప*", "உருளைக்கிழங்கு*"],
    "onion": ["পেঁয়াজ*", "ପିଆଜ*", "ਪਿਆਜ਼*", "ડુંગળી*", "ಈರುಳ್ಳಿ*", "ఉల్లి*", "வெங்காய*"],
    "cotton": ["তুলা*", "କପା*", "ਕਪਾਹ*", "કપાસ*", "ಹತ್ತಿ*", "పత్తి*", "பருத்தி*"],
    "soybean": ["সয়াবিন*", "ସୋୟାବିନ*", "ਸੋਇਆਬੀਨ*", "સોયાબીન*", "ಸೋಯಾಬೀನ್*", "సోయాబీన్*", "சோயா*"],
    "groundnut": ["চিনাবাদাম*", "ଚିନାବାଦାମ*", "ਮੂੰਗਫਲੀ*", "મગફળી*", "ಕಡಲೆಕಾಯಿ*", "ಶೇಂಗಾ*", "వేరుశనగ*",
                  "நிலக்கடலை*", "வேர்க்கடலை*"],
    "ragi": ["রাগি*", "ମାଣ୍ଡିଆ*", "ਰਾਗੀ*", "નાગલી*", "ರಾಗಿ*", "రాగి*", "கேழ்வரகு*", "ராகி*"],
    "sugarcane": ["আখ*", "ଆଖୁ*", "ਗੰਨਾ*", "શેરડી*", "ಕಬ್ಬು*", "చెరకు*", "கரும்பு*"],
}
for _crop, _words in OTHER_CROP_WORDS.items():
    CROP_WORDS[_crop] = CROP_WORDS[_crop] + _words

# utils/locations.py names in Devanagari (Hindi and Marathi spellings) and common other spellings.
# "Gaya" is left out on purpose: "गया" / "gaya" is the everyday verb "went".
PLACE_WORDS: dict[str, list[str]] = {
    # States
    "Karnataka": ["कर्नाटक*"], "Andhra Pradesh": ["आंध्र प्रदेश", "आंध्र*", "andhra*"],
    "Tamil Nadu": ["तमिलनाडु*", "तमिल नाडु", "tamilnadu"], "Telangana": ["तेलंगाना*"],
    "Maharashtra": ["महाराष्ट्र*"], "Gujarat": ["गुजरात*"], "Punjab": ["पंजाब*"], "Rajasthan": ["राजस्थान*"],
    "Madhya Pradesh": ["मध्य प्रदेश", "मध्यप्रदेश*"], "Chhattisgarh": ["छत्तीसगढ*", "छत्तिसगढ*", "chhatisgarh*"],
    "Uttar Pradesh": ["उत्तर प्रदेश", "उत्तरप्रदेश*"], "Bihar": ["बिहार*"],
    "West Bengal": ["पश्चिम बंगाल", "बंगाल*", "bengal*"], "Odisha": ["ओडिशा*", "उडीसा*", "orissa*"],
    "Kerala": ["केरल*", "केरळ*"],
    # Karnataka
    "Bengaluru": ["बेंगलुरु*", "बेंगलूरु*", "बंगलौर*", "बैंगलोर*", "bangalore*"],
    "Mysuru": ["मैसूर*", "म्हैसूर*", "mysore*"], "Davangere": ["दावणगेरे*", "दावनगेरे*", "davanagere*"],
    "Belgaum": ["बेलगाम*", "बेळगाव*", "बेलगावी*", "belagavi*"], "Hubli": ["हुबली*", "हुबळी*", "hubballi*"],
    "Mangaluru": ["मंगलुरु*", "मंगलौर*", "मंगळूर*", "mangalore*"], "Tumkur": ["तुमकुर*", "तुमकूर*", "tumakuru*"],
    "Shimoga": ["शिमोगा*", "शिवमोग्गा*", "shivamogga*"],
    # Andhra Pradesh
    "Vijayawada": ["विजयवाडा*"], "Guntur": ["गुंटूर*"],
    "Visakhapatnam": ["विशाखापत्तनम*", "विशाखापट्टनम*", "vizag*"], "Tirupati": ["तिरुपति*"],
    "Kurnool": ["कुरनूल*"], "Nellore": ["नेल्लोर*"],
    # Tamil Nadu
    "Chennai": ["चेन्नई*", "madras*"], "Coimbatore": ["कोयंबटूर*", "कोइम्बतूर*"], "Madurai": ["मदुरै*"],
    "Tiruchirappalli": ["तिरुचिरापल्ली*", "त्रिची*", "trichy*"], "Salem": ["सेलम*"],
    "Thanjavur": ["तंजावुर*", "तंजौर*", "tanjore*"],
    # Telangana
    "Hyderabad": ["हैदराबाद*"], "Warangal": ["वारंगल*"], "Nizamabad": ["निजामाबाद*"],
    "Karimnagar": ["करीमनगर*"], "Khammam": ["खम्मम*"],
    # Maharashtra
    "Mumbai": ["मुंबई*", "बंबई*", "bombay*"], "Pune": ["पुणे*", "पूना*", "poona*"],
    "Nagpur": ["नागपुर*", "नागपूर*"], "Nashik": ["नासिक*", "नाशिक*", "nasik*"],
    "Aurangabad": ["औरंगाबाद*", "संभाजीनगर*", "sambhajinagar*"], "Kolhapur": ["कोल्हापुर*", "कोल्हापूर*"],
    # Gujarat
    "Ahmedabad": ["अहमदाबाद*"], "Surat": ["सूरत*"], "Vadodara": ["वडोदरा*", "बडौदा*", "baroda*"],
    "Rajkot": ["राजकोट*"], "Bhavnagar": ["भावनगर*"],
    # Punjab
    "Ludhiana": ["लुधियाना*"], "Amritsar": ["अमृतसर*"], "Jalandhar": ["जालंधर*"], "Patiala": ["पटियाला*"],
    "Bathinda": ["बठिंडा*", "भटिंडा*", "bhatinda*"],
    # Rajasthan
    "Jaipur": ["जयपुर*", "जयपूर*"], "Jodhpur": ["जोधपुर*"], "Udaipur": ["उदयपुर*"], "Kota": ["कोटा"],
    "Bikaner": ["बीकानेर*"],
    # Madhya Pradesh
    "Bhopal": ["भोपाल*"], "Indore": ["इंदौर*", "इंदूर*"], "Gwalior": ["ग्वालियर*"], "Jabalpur": ["जबलपुर*"],
    "Ujjain": ["उज्जैन*"],
    # Chhattisgarh
    "Raipur": ["रायपुर*", "रायपूर*"], "Bilaspur": ["बिलासपुर*"], "Durg": ["दुर्ग*"],
    "Rajnandgaon": ["राजनांदगांव*", "राजनादगांव*", "राजनांदगाव*"], "Korba": ["कोरबा*"], "Raigarh": ["रायगढ*"],
    "Jagdalpur": ["जगदलपुर*", "बस्तर*", "bastar*"], "Ambikapur": ["अंबिकापुर*", "अम्बिकापुर*", "सरगुजा*", "surguja*"],
    "Dhamtari": ["धमतरी*"], "Mahasamund": ["महासमुंद*"],
    "Janjgir-Champa": ["जांजगीर*", "चांपा*", "janjgir*", "champa*"], "Kanker": ["कांकेर*"],
    # Uttar Pradesh
    "Lucknow": ["लखनऊ*"], "Kanpur": ["कानपुर*"], "Varanasi": ["वाराणसी*", "बनारस*", "banaras*", "benares*"],
    "Agra": ["आगरा*"], "Allahabad": ["इलाहाबाद*", "प्रयागराज*", "prayagraj*"],
    # Bihar
    "Patna": ["पटना*"], "Bhagalpur": ["भागलपुर*"], "Muzaffarpur": ["मुजफ्फरपुर*"],
    # West Bengal
    "Kolkata": ["कोलकाता*", "कलकत्ता*", "calcutta*"], "Howrah": ["हावडा*"], "Durgapur": ["दुर्गापुर*"],
    "Siliguri": ["सिलीगुडी*"],
    # Odisha
    "Bhubaneswar": ["भुवनेश्वर*"], "Cuttack": ["कटक*"], "Rourkela": ["राउरकेला*"],
    "Berhampur": ["बरहमपुर*", "ब्रह्मपुर*"],
    # Kerala
    "Thiruvananthapuram": ["तिरुवनंतपुरम*", "trivandrum*"], "Kochi": ["कोच्चि*", "cochin*"],
    "Kozhikode": ["कोझिकोड*", "calicut*"], "Thrissur": ["त्रिशूर*"],
}


# ── Normalisation and matching ───────────────────────────────────────────────
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_LATIN_FOLDS = (("chh", "ch"), ("aa", "a"), ("ee", "i"), ("oo", "u"), ("ph", "f"), ("sh", "s"), ("w", "v"),
                ("z", "j"))


def _fold_latin(token: str) -> str:
    """Romanised spellings vary ("dhaan"/"dhan", "paani"/"pani", "kapoos"/"kapus"): fold them."""
    for a, b in _LATIN_FOLDS:
        token = token.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", token)  # doubled letters: "makka" -> "maka"


def normalize(text: Any) -> str:
    """Lower case, Devanagari digits -> ASCII, no nukta/ZWJ, chandrabindu -> anusvara."""
    s = unicodedata.normalize("NFC", str(text or "")).lower().translate(_DEVANAGARI_DIGITS)
    s = unicodedata.normalize("NFD", s)  # split precomposed nukta letters (ड़ -> ड + ़)
    s = s.replace("़", "").replace("ँ", "ं").replace("‌", "").replace("‍", "")
    return unicodedata.normalize("NFC", s)


def tokens(text: Any) -> list[str]:
    """Words of any script (letters, vowel signs, digits); punctuation, danda and ₹ split them."""
    s = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in normalize(text))
    return [_fold_latin(t) if t.isascii() else t for t in s.split()]


def _compile(words: dict[str, list[str]]) -> list[tuple[str, tuple[tuple[str, bool], ...], int]]:
    """[(label, ((token, is_prefix), ...), length)] for every lexicon word."""
    out = []
    for label, items in words.items():
        for word in items:
            parts = []
            for raw in word.split():
                prefix = raw.endswith("*")
                for tok in tokens(raw.rstrip("*")):
                    parts.append((tok, prefix))
            if parts:
                out.append((label, tuple(parts), sum(len(t) for t, _ in parts)))
    return out


_INTENT_LEX = _compile(INTENT_WORDS)
_CROP_LEX = _compile(CROP_WORDS)
_PLACE_LEX_BASE = _compile(PLACE_WORDS)


def _matches(toks: list[str], lexicon: list, skip: set[int] | None = None) -> list[tuple[int, int, str]]:
    """Non-overlapping lexicon hits as (start, end, label): longest phrase first, then longest word."""
    skip = skip or set()
    found = []
    for label, parts, length in lexicon:
        n = len(parts)
        for i in range(len(toks) - n + 1):
            if any(j in skip for j in range(i, i + n)):
                continue
            if all(toks[i + j] == t or (p and toks[i + j].startswith(t)) for j, (t, p) in enumerate(parts)):
                found.append((n, length, i, label))
    taken: set[int] = set()
    hits = []
    for n, _length, i, label in sorted(found, key=lambda f: (-f[0], -f[1], f[2])):
        span = set(range(i, i + n))
        if span & taken:
            continue
        taken |= span
        hits.append((i, i + n, label))
    return sorted(hits)


def _locations() -> dict[str, list[str]]:
    try:
        return dict(importlib.import_module("utils.locations").INDIAN_LOCATIONS)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"utils.locations unavailable: {e}")
        return {}


AMBIGUOUS_PLACES = frozenset({"Gaya"})  # "ho gaya" is not Bihar
_place_lex_cache: dict[tuple, list] = {}


def _place_lexicon(locations: dict[str, list[str]]) -> list:
    """The Devanagari/alias table plus every state and district name as written in utils/locations.py."""
    key = tuple((s, tuple(ds)) for s, ds in locations.items())
    if key not in _place_lex_cache:
        names = {s: [f"{s}*"] for s in locations}
        for ds in locations.values():
            names.update({d: [f"{d.replace('-', ' ')}*"] for d in ds if d not in AMBIGUOUS_PLACES})
        _place_lex_cache.clear()
        _place_lex_cache[key] = _PLACE_LEX_BASE + _compile(names)
    return _place_lex_cache[key]


def _state_of(district: str | None, locations: dict[str, list[str]]) -> str | None:
    return next((s for s, ds in locations.items() if district in ds), None) if district else None


def _resolve_places(names: list[str], locations: dict[str, list[str]]) -> tuple[str | None, str | None]:
    """First state and first district among matched names; a district outside the named state is dropped."""
    state = next((n for n in names if n in locations), None)
    district = next((n for n in names if n not in locations and _state_of(n, locations)), None)
    if district:
        owner = _state_of(district, locations)
        if state and state != owner:
            district = None  # "Raipur, Punjab": trust the state
        else:
            state = owner
    return state, district


def match_crop(value: Any) -> str | None:
    """A crop key for a key, alias or name in any script ("Paddy", "धान", "kapoos"), else None."""
    if not value:
        return None
    key = str(value).strip().lower()
    if key in CROP_KEYS:
        return key
    hits = _matches(tokens(value), _CROP_LEX)
    return hits[0][2] if hits else None


def match_place(value: Any, locations: dict[str, list[str]] | None = None) -> tuple[str | None, str | None]:
    """(state, district) named in `value` (a name from utils/locations.py or a known spelling)."""
    locations = _locations() if locations is None else locations
    hits = _matches(tokens(value), _place_lexicon(locations))
    return _resolve_places([name for _i, _j, name in hits], locations)


# ── Rules ────────────────────────────────────────────────────────────────────
def _edit_distance(a: str, b: str, cap: int = 3) -> int:
    """Levenshtein distance, stopping early once every path is past `cap`."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


# Single-word keywords long enough to compare loosely (short ones like "help", "दर" would match noise)
_FUZZY_LEX = [(label, parts[0][0], parts[0][1]) for label, parts, _n in _INTENT_LEX
              if label != "chat" and len(parts) == 1 and len(parts[0][0]) >= 5]
_FUZZY_CROPS = [(label, parts[0][0], parts[0][1]) for label, parts, _n in _CROP_LEX
                if len(parts) == 1 and len(parts[0][0]) >= 4]
# Greetings and fillers are never a misheard farm word
_NOT_FUZZY = frozenset(tokens("hello hi hey hallo helo thanks thank okay ok namaste namaskar haan nahi yes no please sorry"))


def _near(tok: str, lexicon: list) -> tuple[int, str] | None:
    """(distance, label) of the closest lexicon word to one token: one letter off for words of up to
    6 letters, two for longer; None when nothing is that close."""
    best: tuple[int, str] | None = None
    for label, word, prefix in lexicon:
        allowed = 1 if len(word) <= 6 else 2
        if prefix:  # a stem ("price*"): compare with the token's start, give or take one letter
            cands = {tok[:n] for n in (len(word) - 1, len(word), len(word) + 1) if 0 < n <= len(tok)}
        else:
            cands = {tok}
        d = min((_edit_distance(c, word, allowed) for c in cands), default=allowed + 1)
        if d <= allowed and (best is None or d < best[0]):
            best = (d, label)
    return best


def fuzzy_crop(text: str) -> str | None:
    """A crop name the speech-to-text misheard ("padi", "wheet", "tamatar" spelt oddly), else None."""
    for tok in tokens(text):
        if len(tok) >= 4 and tok not in _NOT_FUZZY:
            hit = _near(tok, _FUZZY_CROPS)
            if hit:
                return hit[1]
    return None


def fuzzy_intent(text: str, skip_words: set[str] | None = None) -> str | None:
    """The intent of near-miss keywords when the speech-to-text misheard a word ("prise", "barsh",
    "wheather", "mandee"): one letter off for words of 4-6 letters, two for longer. The intent with
    the most near hits wins (TIE_ORDER on a tie); None when nothing is close."""
    counts: dict[str, int] = {}
    for tok in tokens(text):
        if len(tok) < 4 or tok in _NOT_FUZZY or (skip_words and tok in skip_words):
            continue
        best = _near(tok, _FUZZY_LEX)
        if best:
            counts[best[1]] = counts.get(best[1], 0) + 1
    if not counts:
        return None
    top = max(counts.values())
    return next((k for k in TIE_ORDER if counts.get(k) == top), None)


def keyword_guess(text: str, rules: dict[str, Any]) -> str | None:
    """Best guess at what the farmer meant when neither the exact keywords nor the AI could tell:
    near-miss keywords first; else a crop alone is most often a price question, and a place alone
    a weather question. None when there is nothing to go on."""
    used = {t for t in tokens(" ".join(str(v) for v in (rules.get("crop"), rules.get("district"), rules.get("state")) if v))}
    hit = fuzzy_intent(text, skip_words=used)
    if hit:
        return hit
    if rules.get("crop"):
        return "market"
    if rules.get("district") or rules.get("state"):
        return "weather"
    return None


def rule_parse(text: str, locations: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """Keyword rules: {"intent": str | None, "crop", "state", "district", "problem", "rest"} from one
    transcript ("rest": how many words were neither crop nor place, so a bare "धान" has 0)."""
    locations = _locations() if locations is None else locations
    toks = tokens(text)
    crop_hits = _matches(toks, _CROP_LEX)
    place_hits = _matches(toks, _place_lexicon(locations))
    # Place and crop words are not intent words ("भावनगर" is not "भाव")
    used = {k for i, j, _ in crop_hits + place_hits for k in range(i, j)}
    intent_hits = _matches(toks, _INTENT_LEX, skip=used)

    counts: dict[str, int] = {}
    for _i, _j, label in intent_hits:
        counts[label] = counts.get(label, 0) + 1
    strong = {k: v for k, v in counts.items() if k != "chat"}
    if strong:
        best = max(strong.values())
        intent = next(k for k in TIE_ORDER if strong.get(k) == best)
    else:
        intent = "chat" if counts.get("chat") else None

    if intent == "diagnose" and counts.get("loss") and any(
            w in normalize(text) for w in (normalize(x) for x in ("ओला", "ओले", "ओलावृष्टि", "गारपीट", "गारपिट", "hail",
                                                                  "olavrishti", "बाढ़", "flood", "आंधी", "तूफान"))):
        intent = "loss"  # "ओलावृष्टि से फसल खराब हो गई": weather damage is a loss, not a disease
    state, district = _resolve_places([name for _i, _j, name in place_hits], locations)
    problem = " ".join(str(text).split()[:12])[:80] or None if intent == "diagnose" else None
    return {"intent": intent, "crop": crop_hits[0][2] if crop_hits else None,
            "state": state, "district": district, "problem": problem, "rest": len(toks) - len(used),
            "hits": sorted(counts)}


# ── LLM ──────────────────────────────────────────────────────────────────────
def _history_lines(history: Any, limit: int = 4) -> list[str]:
    lines = []
    for m in (history if isinstance(history, list) else [])[-limit:]:
        if isinstance(m, dict) and str(m.get("content") or "").strip():
            lines.append(f"{m.get('role') or 'farmer'}: {str(m['content']).strip()[:200]}")
    return lines


def _lang_name(lang: str) -> str:
    try:
        return importlib.import_module("utils.i18n").lang_name(lang)
    except Exception:  # noqa: BLE001
        return lang or "English"


def llm_prompt(text: str, lang: str, context: dict, history: Any, locations: dict[str, list[str]]) -> str:
    places = json.dumps(locations, ensure_ascii=False, separators=(",", ":"))
    prev = (f"intent={context.get('last_intent') or 'none'}, crop={context.get('crop') or 'none'}, "
            f"state={context.get('state') or 'none'}, district={context.get('district') or 'none'}")
    convo = "\n".join(_history_lines(history)) or "(none)"
    return f"""You read short voice questions from Indian farmers for the Fasal Clinic app.
Return ONLY one JSON object and nothing else:
{{"intent": "...", "crop": null, "state": null, "district": null, "place_said": null, "also": null, "problem": null, "offer_price": null, "distress": false}}

intent is exactly one of:
- "diagnose": describes symptoms, pests or disease on the crop, or asks how to treat them
- "photo": wants a photo of the crop checked
- "market": sell or wait, mandi price, MSP, rates, procurement
- "weather": rain, forecast, storm, hail, heat, cold, weather risk to the crop
- "water": irrigation; when or how much to water the field
- "loss": crop loss or damage record, crop insurance (PMFBY), claim
- "helpline": KVK, helpline or phone number, talk to an expert
- "chat": any other farming question (fertiliser or urea dose, seed, sowing, harvest, government schemes, PM-KISAN, Kisan Credit Card, loans, interest, subsidies, banned pesticides)
- "unclear": not about farming, or cannot be understood
crop: one of {list(CROP_KEYS)} or null (paddy/dhan/धान/भात = "rice", कपास/कापूस/kapas = "cotton", ...).
state, district: only if named in this message, copied exactly from this list, else null: {places}
Never swap in a different or similar-sounding district: if the place said is not on the list, leave district null.
also: if the farmer asks a SECOND, different question in the same message, its intent ("market", "weather" or "water"), else null.
place_said: the village, town, tehsil or district name the farmer said in this message, in English letters as spoken (e.g. "Abhanpur"), else null.
problem: the symptom in a few English words (diagnose only), else null.
offer_price: if the farmer says a trader/buyer offered or quoted a price, that number in rupees (per quintal unless they say per kg), else null. A trader's offer is a "market" question.
distress: true only if the farmer sounds hopeless or suicidal or talks about ending their life, taking poison or pesticide to die, or not wanting to live; ordinary worry about crop loss is false.
Previous turn: {prev}. If the message only answers that turn (just a crop or a place), keep its intent.
Recent conversation:
{convo}
Farmer (speaking {_lang_name(lang)}): "{text}"
JSON:"""


def parse_llm_json(raw: Any) -> dict[str, Any] | None:
    """The first JSON object in an LLM reply (code fences and chatter around it are ignored)."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    s = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
    if fence:
        s = fence.group(1)
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end <= start:
        return None
    blob = s[start:end + 1]
    for attempt in (blob, re.sub(r",\s*([}\]])", r"\1", blob.replace("'", '"'))):
        try:
            data = json.loads(attempt)
        except ValueError:
            continue
        return data if isinstance(data, dict) else None
    return None


def _null(value: Any) -> Any:
    return None if value is None or str(value).strip().lower() in ("", "null", "none", "unknown", "n/a") else value


def validate_llm(data: dict[str, Any] | None, locations: dict[str, list[str]]) -> dict[str, Any] | None:
    """Keep only valid values: an intent from INTENTS, a crop key, a state/district from utils/locations.py."""
    if not isinstance(data, dict):
        return None
    intent = str(data.get("intent") or "").strip().lower()
    if intent not in INTENTS:
        return None
    crop = match_crop(_null(data.get("crop")))
    state_raw, district_raw = _null(data.get("state")), _null(data.get("district"))
    state = next((s for s in locations if state_raw and s.lower() == str(state_raw).strip().lower()), None)
    district = None
    if district_raw:
        want = str(district_raw).strip().lower()
        district = next((d for ds in locations.values() for d in ds if d.lower() == want), None)
        if district is None:
            district = match_place(district_raw, locations)[1]
    if state is None and state_raw:
        state = match_place(state_raw, locations)[0]
    if district and _state_of(district, locations) != state:
        state = state or _state_of(district, locations)
        if _state_of(district, locations) != state:
            district = None
    problem = _null(data.get("problem"))
    return {"intent": intent, "crop": crop, "state": state, "district": district,
            "problem": str(problem).strip()[:80] if problem and intent == "diagnose" else None,
            "offer_price": _price(data.get("offer_price")), "distress": data.get("distress") is True,
            "place_said": _place_said(data.get("place_said")),
            "also": data.get("also") if data.get("also") in ("market", "weather", "water") else None}


def _place_said(value: Any) -> str | None:
    v = _null(value)
    if not isinstance(v, str):
        return None
    v = re.sub(r"[^A-Za-z .\-]", "", v).strip()
    return v[:40] if len(v) >= 3 else None


def _same_place(a: Any, b: Any) -> bool:
    x, y = (re.sub(r"[^a-z]", "", str(v or "").lower()) for v in (a, b))
    return bool(x) and bool(y) and (x == y or x.startswith(y[:5]) or y.startswith(x[:5]))


def _price(value: Any) -> int | None:
    """A rupee amount from the LLM or the rules; None if it isn't a plausible crop price."""
    try:
        v = float(str(value).replace(",", "").replace("₹", "").strip())
    except (TypeError, ValueError):
        return None
    return int(round(v)) if 1 <= v <= 100000 else None


# "1900 rupaye", "₹1,900", "rs 1900", "1900 का भाव दे रहा है": an amount said with a money or offer word
_OFFER_RE = re.compile(r"(?:₹|rs\.?|inr)\s*([\d,]{2,7})|([\d,]{2,7})\s*(?:₹|rs\b|rupa|rupe|rupi|रुपय|रुपए|रुपये|रुपया|रूपये|रु\b|टका|ರೂ|రూ|ரூ)",
                       re.I)
_OFFER_WORDS = ("व्यापारी", "बेपारी", "दलाल", "आढ़ती", "आढ़तिया", "trader", "buyer", "vyapari", "dalal", "offer",
                "दे रहा", "दे रहे", "मांग रहा", "बोल रहा", "fair", "सही है", "ठीक है", "देत हे", "व्यापारी")


def rule_offer_price(text: str) -> int | None:
    t = str(text or "").translate(_DEVANAGARI_DIGITS)
    m = _OFFER_RE.search(t)
    if m:
        return _price(m.group(1) or m.group(2))
    low = t.lower()
    if any(w in low for w in _OFFER_WORDS):
        nums = [n for n in re.findall(r"\d[\d,]{1,6}", t) if 2 <= len(n.replace(",", "")) <= 6]
        if nums:
            return _price(nums[0])
    return None


def llm_parse(text: str, lang: str, context: dict, history: Any,
              locations: dict[str, list[str]]) -> dict[str, Any] | None:
    """One LLM call for intent + slots; None on any failure (no backend, no JSON, invalid values)."""
    try:
        genai = importlib.import_module("utils.genai_handler")
        generate = getattr(genai, "generate_text", None) or genai._openai_generate
        raw = generate(llm_prompt(text, lang, context, history, locations))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Voice intent LLM call failed: {e}")
        return None
    parsed = validate_llm(parse_llm_json(raw), locations)
    if parsed is None:
        logger.warning(f"Voice intent LLM gave no usable JSON: {str(raw)[:200]!r}")
    return parsed


# ── Merge and needs ──────────────────────────────────────────────────────────
def _ctx(context: Any) -> dict[str, Any]:
    return context if isinstance(context, dict) else {}


def _clean(value: Any) -> str | None:
    s = str(value).strip() if value is not None else ""
    return s or None


def merge_place(found: dict[str, Any], state: Any, district: Any, context: dict[str, Any],
                locations: dict[str, list[str]]) -> tuple[str | None, str | None]:
    """Place said now > the conversation's place (unless the app's picker changed since) > the app's place."""
    picked = match_place_names(state, district, locations)
    ctx_place = match_place_names(context.get("state"), context.get("district"), locations)
    if found.get("district") or found.get("state"):
        st = found.get("state") or _state_of(found.get("district"), locations)
        if found.get("district"):
            return st, found["district"]
        # Only the state was said: keep a known district of that state ("छत्तीसगढ़ में" with Raipur picked)
        return st, next((p[1] for p in (picked, ctx_place) if p[0] == st and p[1]), None)
    before = _ctx(context.get("picked"))
    picker_changed = any(picked) and picked != (before.get("state"), before.get("district"))
    if any(ctx_place) and not picker_changed:
        return ctx_place
    return picked if any(picked) else ctx_place


def match_place_names(state: Any, district: Any, locations: dict[str, list[str]]) -> tuple[str | None, str | None]:
    """App-supplied names (exact, any case) -> (state, district) from utils/locations.py."""
    st_raw, d_raw = _clean(state), _clean(district)
    if not locations:  # locations unavailable: pass the app's names through
        return st_raw, d_raw
    st = next((s for s in locations if st_raw and s.lower() == st_raw.lower()), None)
    d = None
    if d_raw:
        owner = next(((s, x) for s, ds in locations.items() for x in ds
                      if x.lower() == d_raw.lower() and (not st or s == st)), None)
        if owner:
            st, d = owner
        elif st:
            d = d_raw  # a district the list doesn't have: keep the app's name
    return st, d


def needs_for(intent: str, crop: str | None, state: str | None, district: str | None) -> str | None:
    if intent == "photo":
        return "photo"
    for slot in NEEDS.get(intent, ()):
        if slot == "crop" and not crop:
            return "crop"
        if slot == "place" and not (state or district):
            return "place"
    return None


def understand(text: Any, lang: str = "en", *, state: Any = None, district: Any = None, context: Any = None,
               history: Any = None, crop: Any = None, use_llm: bool = False) -> dict[str, Any]:
    """Transcript -> {"intent", "slots", "need", "context", "ai"} (see docs/VOICE_API.md)."""
    text_s = str(text or "").strip()
    ctx = _ctx(context)
    locations = _locations()
    rules = rule_parse(text_s, locations) if text_s else {"intent": None, "crop": None, "state": None,
                                                          "district": None, "problem": None, "rest": 0}
    found, ai = dict(rules), False
    distress = importlib.import_module("utils.distress").rule_distress(text_s) if text_s else False
    offer = rule_offer_price(text_s) if text_s else None
    if use_llm and text_s:
        llm = llm_parse(text_s, lang, ctx, history, locations)
        if llm is not None:
            ai = True
            distress = distress or llm.get("distress") is True
            offer = llm.get("offer_price") or offer
            # Repair: keep the rules' slot where the LLM left one out, and the rules' intent if the LLM gave up
            found = {k: llm.get(k) or rules.get(k) for k in ("crop", "state", "district", "problem")}
            if rules.get("crop"):
                found["crop"] = rules["crop"]  # a crop word the farmer actually said beats the LLM's guess
            # The rules' farm intent wins when the LLM gave up or called a farm question small talk
            # ("मेरी पत्ती में क्या दिक्कत है?" is a leaf problem, not chat)
            found["intent"] = rules["intent"] if llm["intent"] in ("unclear", "chat") and rules["intent"] not in (None, "chat") else llm["intent"]
            if found["district"] and found["state"] and _state_of(found["district"], locations) != found["state"]:
                found["district"] = None
            said = llm.get("place_said")
            if said and not rules.get("district") and not _same_place(said, found.get("district")):
                # A village or town not on our list ("Abhanpur"): look it up instead of trusting a look-alike district
                hit = importlib.import_module("utils.geo").resolve(said)
                if hit:
                    found["state"], found["district"] = hit["state"], hit["district"]
                elif found.get("district") and not _same_place(said, found["district"]):
                    found["district"] = None

    also = llm.get("also") if use_llm and text_s and llm is not None else None
    if also and also not in (rules.get("hits") or []):
        also = None  # a second question only when the farmer's own words name it, never the AI's guess
    intent = found.get("intent")
    if offer and intent in (None, "unclear", "chat"):
        intent = "market"  # "व्यापारी 1900 दे रहा है, सही है?" is a price question
    last = ctx.get("last_intent")
    answers_prev = found.get("crop") or found.get("state") or found.get("district")
    bare = rules.get("rest", 0) <= 2  # "धान", "धान की फसल", "रायपुर जिला": an answer, not a new question
    if answers_prev and last in CONTINUABLE and (intent in (None, "unclear") or (intent == "chat" and bare)):
        intent = last  # "धान" after "कौन सी फसल?" continues the market question
    guessed = False
    if text_s and not found.get("crop"):
        found["crop"] = rules["crop"] = fuzzy_crop(text_s)  # "prise of padi": paddy, misheard
    if text_s and intent in (None, "unclear"):
        # Garbled or half-heard speech: guess from near-miss keywords, or the crop or place it named
        guess = keyword_guess(text_s, rules)
        if guess:
            intent, guessed = guess, True
            if guess == "diagnose" and not found.get("problem"):
                found["problem"] = " ".join(text_s.split()[:12])[:80] or None
            logger.info(f"Voice intent guessed from keywords: {guess}")
    if not intent or not text_s:
        intent = "unclear"

    crop_key = found.get("crop") or match_crop(crop) or match_crop(ctx.get("crop"))
    st, dist = merge_place(found, state, district, ctx, locations)
    problem = found.get("problem") if intent == "diagnose" else None
    need = needs_for(intent, crop_key, st, dist)
    picked_state, picked_district = match_place_names(state, district, locations)
    new_ctx = {
        "crop": crop_key, "state": st, "district": dist,
        "last_intent": intent if intent != "unclear" else (last if last in INTENTS else None),
        "picked": {"state": picked_state, "district": picked_district},
    }
    slots = {"crop": crop_key, "state": st, "district": dist, "problem": problem}
    if offer and intent == "market":
        slots["offer_price"] = offer
    if also == intent or need is not None or needs_for(also or "", crop_key, st, dist) is not None:
        also = None
    return {"intent": intent, "slots": slots, "need": need, "context": new_ctx, "ai": ai, "distress": distress,
            "also": also, "guessed": guessed}


__all__ = ["INTENTS", "CROP_KEYS", "understand", "rule_parse", "llm_parse", "parse_llm_json", "validate_llm",
           "match_crop", "match_place", "normalize", "tokens", "rule_offer_price"]
