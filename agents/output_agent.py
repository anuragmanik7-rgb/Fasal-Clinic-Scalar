"""
Output Agent - Multilingual Voice & Visual Response Generation
Supports Kannada, Hindi, Telugu, Tamil with gTTS
Generates Bloom Simulator visualizations and PDF audit reports
"""
from __future__ import annotations

import logging
import math
import os
import re
import struct
import wave
from datetime import datetime
from pathlib import Path
from typing import Any

from gtts import gTTS

from utils.bloom_simulator import build_bloom_figure
from utils.i18n import LANGUAGES
from utils.pdf_audit import generate_audit_pdf

logger = logging.getLogger(__name__)

# Language mapping for gTTS, from the registry in utils/i18n.py.
# Chhattisgarhi ("hne") has no gTTS voice and is read with the Hindi voice ("hi").
# Odia ("or") has no gTTS voice at all (None -> fallback tone).
LANGUAGE_MAP = {lang["code"]: lang["tts"] for lang in LANGUAGES}

# Multilingual response templates
RESPONSE_TEMPLATES = {
    "en": {
        "header": "Fasal Clinic Advisory Report",
        "disease_detected": "Detected Condition: {disease}",
        "confidence": "Confidence Level: {confidence}",
        "severity": "Severity: {severity} - Potential Yield Loss: {yield_loss}",
        "weather": "Current Weather: {temp}°C, Rainfall: {rain}mm",
        "market": "Market Price: ₹{price}/quintal at {mandi} mandi",
        "actions": "Recommended Actions:",
        "disclaimer": "Important Disclaimers:",
        "compliance_alert": "COMPLIANCE ALERT: Your query mentions restricted agricultural chemicals.",
        "consult": "Please consult your local Krishi Vigyan Kendra (KVK) for approved alternatives.",
    },
    "hi": {
        "header": "फसल क्लिनिक सलाहकार रिपोर्ट",
        "disease_detected": "पहचानी गई स्थिति: {disease}",
        "confidence": "विश्वास स्तर: {confidence}",
        "severity": "गंभीरता: {severity} - संभावित उपज हानि: {yield_loss}",
        "weather": "वर्तमान मौसम: {temp}°C, वर्षा: {rain}mm",
        "market": "बाजार भाव: ₹{price}/क्विंटल ({mandi} मंडी में)",
        "actions": "अनुशंसित कार्य:",
        "disclaimer": "महत्वपूर्ण अस्वीकरण:",
        "compliance_alert": "अनुपालन चेतावनी: आपकी क्वेरी में प्रतिबंधित कृषि रसायनों का उल्लेख है।",
        "consult": "कृपया स्वीकृत विकल्पों के लिए अपने स्थानीय कृषि विज्ञान केंद्र से संपर्क करें।",
    },
    "hne": {
        "header": "फसल क्लिनिक सलाह रिपोर्ट",
        "disease_detected": "फसल के हालत: {disease}",
        "confidence": "कतका पक्का: {confidence}",
        "severity": "बीमारी कतका गंभीर: {severity} - उपज म नुकसान: {yield_loss}",
        "weather": "अभी के मौसम: {temp}°C, पानी गिरिस: {rain}mm",
        "market": "मंडी भाव: ₹{price}/क्विंटल ({mandi} मंडी म)",
        "actions": "का करना हे:",
        "disclaimer": "जरूरी बात:",
        "compliance_alert": "चेतावनी: तुंहर सवाल म सरकार डहर ले बंद (बैन) करे गे दवई के नाम हवय।",
        "consult": "मान्य दूसर दवई बर अपन तीर के कृषि विज्ञान केंद्र (KVK) ले पूछव।",
    },
    "kn": {
        "header": "ಫಸಲ್ ಕ್ಲಿನಿಕ್ ಸಲಹಾ ವರದಿ",
        "disease_detected": "ಪತ್ತೆಯಾದ ಸ್ಥಿತಿ: {disease}",
        "confidence": "ವಿಶ್ವಾಸ ಮಟ್ಟ: {confidence}",
        "severity": "ತೀವ್ರತೆ: {severity} - ಸಂಭಾವ್ಯ ಇಳುವರಿ ನಷ್ಟ: {yield_loss}",
        "weather": "ಪ್ರಸ್ತುತ ಹವಾಮಾನ: {temp}°C, ಮಳೆ: {rain}mm",
        "market": "ಮಾರುಕಟ್ಟೆ ಬೆಲೆ: ₹{price}/ಕ್ವಿಂಟಲ್ ({mandi} ಮಂಡಿ)",
        "actions": "ಶಿಫಾರಸು ಮಾಡಿದ ಕ್ರಮಗಳು:",
        "disclaimer": "ಮುಖ್ಯ ಹಕ್ಕು ನಿರಾಕರಣೆಗಳು:",
        "compliance_alert": "ಅನುಸರಣೆ ಎಚ್ಚರಿಕೆ: ನಿಮ್ಮ ಪ್ರಶ್ನೆಯಲ್ಲಿ ನಿಷೇಧಿತ ಕೃಷಿ ರಾಸಾಯನಿಕಗಳ ಉಲ್ಲೇಖವಿದೆ.",
        "consult": "ದಯವಿಟ್ಟು ಅನುಮೋದಿತ ಪರ್ಯಾಯಗಳಿಗಾಗಿ ನಿಮ್ಮ ಸ್ಥಳೀಯ KVK ಅನ್ನು ಸಂಪರ್ಕಿಸಿ.",
    },
    "te": {
        "header": "ఫసల్ క్లినిక్ సలహా నివేదిక",
        "disease_detected": "గుర్తించిన స్థితి: {disease}",
        "confidence": "నమ్మకం స్థాయి: {confidence}",
        "severity": "తీవ్రత: {severity} - సంభావ్య దిగుబడి నష్టం: {yield_loss}",
        "weather": "ప్రస్తుత వాతావరణం: {temp}°C, వర్షపాతం: {rain}mm",
        "market": "మార్కెట్ ధర: ₹{price}/క్వింటాల్ ({mandi} మండి)",
        "actions": "సిఫార్సు చేసిన చర్యలు:",
        "disclaimer": "ముఖ్యమైన హక్కు నిరాకరణలు:",
        "compliance_alert": "అనుసరణ హెచ్చరిక: మీ ప్రశ్నలో నిషేధిత వ్యవసాయ రసాయనాలు ఉన్నాయి.",
        "consult": "దయచేసి ఆమోదించిన ప్రత్యామ్నాయాల కోసం మీ స్థానిక KVK ని సంప్రదించండి.",
    },
    "ta": {
        "header": "ஃபசல் கிளினிக் ஆலோசனை அறிக்கை",
        "disease_detected": "கண்டறியப்பட்ட நிலை: {disease}",
        "confidence": "நம்பகத்தன்மை அளவு: {confidence}",
        "severity": "தீவிரம்: {severity} - சாத்தியமான விளைச்சல் இழப்பு: {yield_loss}",
        "weather": "தற்போதைய வானிலை: {temp}°C, மழை: {rain}mm",
        "market": "சந்தை விலை: ₹{price}/குவிண்டால் ({mandi} மண்டி)",
        "actions": "பரிந்துரைக்கப்பட்ட நடவடிக்கைகள்:",
        "disclaimer": "முக்கிய மறுப்புகள்:",
        "compliance_alert": "இணக்க எச்சரிக்கை: உங்கள் கேள்வியில் தடைசெய்யப்பட்ட வேளாண் இரசாயனங்கள் உள்ளன.",
        "consult": "அங்கீகரிக்கப்பட்ட மாற்றுகளுக்கு உங்கள் உள்ளூர் KVK ஐ அணுகவும்.",
    },
    "pa": {
        "header": "ਫ਼ਸਲ ਕਲੀਨਿਕ ਸਲਾਹ ਰਿਪੋਰਟ",
        "disease_detected": "ਪਛਾਣੀ ਗਈ ਸਥਿਤੀ: {disease}",
        "confidence": "ਭਰੋਸਾ ਪੱਧਰ: {confidence}",
        "severity": "ਗੰਭੀਰਤਾ: {severity} - ਸੰਭਾਵੀ ਝਾੜ ਨੁਕਸਾਨ: {yield_loss}",
        "weather": "ਮੌਜੂਦਾ ਮੌਸਮ: {temp}°C, ਮੀਂਹ: {rain}mm",
        "market": "ਮੰਡੀ ਭਾਅ: ₹{price}/ਕੁਇੰਟਲ ({mandi} ਮੰਡੀ)",
        "actions": "ਸਿਫਾਰਸ਼ ਕੀਤੀਆਂ ਕਾਰਵਾਈਆਂ:",
        "disclaimer": "ਮਹੱਤਵਪੂਰਨ ਬੇਦਾਅਵਾ:",
        "compliance_alert": "ਪਾਲਣਾ ਚੇਤਾਵਨੀ: ਤੁਹਾਡੀ ਪੁੱਛ-ਗਿੱਛ ਵਿੱਚ ਪਾਬੰਦੀਸ਼ੁਦਾ ਖੇਤੀ ਰਸਾਇਣ ਹਨ।",
        "consult": "ਪ੍ਰਵਾਨਿਤ ਵਿਕਲਪਾਂ ਲਈ ਆਪਣੇ ਸਥਾਨਕ KVK ਨਾਲ ਸੰਪਰਕ ਕਰੋ।",
    },
    "gu": {
        "header": "ફસલ ક્લિનિક સલાહ રિપોર્ટ",
        "disease_detected": "ઓળખાયેલી સ્થિતિ: {disease}",
        "confidence": "વિશ્વાસ સ્તર: {confidence}",
        "severity": "ગંભીરતા: {severity} - સંભવિત ઉપજ નુકસાન: {yield_loss}",
        "weather": "હાલનું હવામાન: {temp}°C, વરસાદ: {rain}mm",
        "market": "બજાર ભાવ: ₹{price}/ક્વિન્ટલ ({mandi} માર્કેટ)",
        "actions": "ભલામણ કરેલ પગલાં:",
        "disclaimer": "મહત્વપૂર્ણ અસ્વીકરણ:",
        "compliance_alert": "અનુપાલન ચેતવણી: તમારી ક્વેરીમાં પ્રતિબંધિત કૃષિ રસાયણો છે.",
        "consult": "મંજૂર વિકલ્પો માટે તમારા સ્થાનિક KVK નો સંપર્ક કરો.",
    },
    "mr": {
        "header": "फसल क्लिनिक सल्ला अहवाल",
        "disease_detected": "ओळखलेली स्थिती: {disease}",
        "confidence": "विश्वास पातळी: {confidence}",
        "severity": "तीव्रता: {severity} - संभाव्य उत्पादन नुकसान: {yield_loss}",
        "weather": "सध्याचे हवामान: {temp}°C, पाऊस: {rain}mm",
        "market": "बाजार भाव: ₹{price}/क्विंटल ({mandi} मंडी)",
        "actions": "शिफारस केलेल्या कृती:",
        "disclaimer": "महत्त्वाचे अस्वीकरण:",
        "compliance_alert": "अनुपालन इशारा: तुमच्या प्रश्नात प्रतिबंधित कृषी रसायने आहेत.",
        "consult": "मंजूर पर्यायांसाठी तुमच्या स्थानिक KVK शी संपर्क साधा.",
    },
    "bn": {
        "header": "ফসল ক্লিনিক পরামর্শ প্রতিবেদন",
        "disease_detected": "সনাক্ত অবস্থা: {disease}",
        "confidence": "আত্মবিশ্বাস স্তর: {confidence}",
        "severity": "তীব্রতা: {severity} - সম্ভাব্য ফলন ক্ষতি: {yield_loss}",
        "weather": "বর্তমান আবহাওয়া: {temp}°C, বৃষ্টি: {rain}mm",
        "market": "বাজার দর: ₹{price}/কুইন্টাল ({mandi} মান্ডি)",
        "actions": "সুপারিশকৃত পদক্ষেপ:",
        "disclaimer": "গুরুত্বপূর্ণ দাবিত্যাগ:",
        "compliance_alert": "অনুসরণ সতর্কতা: আপনার প্রশ্নে নিষিদ্ধ কৃষি রাসায়নিক রয়েছে।",
        "consult": "অনুমোদিত বিকল্পের জন্য আপনার স্থানীয় KVK এর সাথে যোগাযোগ করুন।",
    },
    "or": {
        "header": "ଫସଲ କ୍ଲିନିକ ପରାମର୍ଶ ରିପୋର୍ଟ",
        "disease_detected": "ଚିହ୍ନଟ ହୋଇଥିବା ଅବସ୍ଥା: {disease}",
        "confidence": "ବିଶ୍ୱାସ ସ୍ତର: {confidence}",
        "severity": "ତୀବ୍ରତା: {severity} - ସମ୍ଭାବ୍ୟ ଅମଳ କ୍ଷତି: {yield_loss}",
        "weather": "ବର୍ତ୍ତମାନ ପାଣିପାଗ: {temp}°C, ବର୍ଷା: {rain}mm",
        "market": "ବଜାର ଦର: ₹{price}/କ୍ୱିଣ୍ଟାଲ ({mandi} ମଣ୍ଡି)",
        "actions": "ସୁପାରିଶ କରାଯାଇଥିବା କାର୍ଯ୍ୟ:",
        "disclaimer": "ଗୁରୁତ୍ୱପୂର୍ଣ୍ଣ ଦାବିତ୍ୟାଗ:",
        "compliance_alert": "ଅନୁପାଳନ ସତର୍କତା: ଆପଣଙ୍କ ପ୍ରଶ୍ନରେ ନିଷିଦ୍ଧ କୃଷି ରାସାୟନିକ ଅଛି।",
        "consult": "ଅନୁମୋଦିତ ବିକଳ୍ପ ପାଇଁ ଆପଣଙ୍କ ସ୍ଥାନୀୟ KVK ସହ ଯୋଗାଯୋଗ କରନ୍ତୁ।",
    },
}

# Disease name translations
DISEASE_NAMES = {
    "uncertain_detection": {"en": "Uncertain - Need clearer photo", "hi": "अनिश्चित - स्पष्ट फोटो चाहिए", "kn": "ಅನಿಶ್ಚಿತ - ಸ್ಪಷ್ಟ ಫೋಟೋ ಬೇಕು", "te": "అనిశ్చితం - స్పష్టమైన ఫోటో కావాలి", "ta": "நிச்சயமற்றது - தெளிவான புகைப்படம் தேவை"},
    "unknown": {"en": "Unknown - Upload crop photo", "hi": "अज्ञात - फसल फोटो अपलोड करें", "kn": "ಅಜ್ಞಾತ - ಬೆಳೆ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ", "te": "తెలియదు - పంట ఫోటో అప్‌లోడ్ చేయండి", "ta": "தெரியாது - பயிர் புகைப்படம் பதிவேற்றவும்"},
    "maize_blight": {"en": "Maize Blight", "hi": "मक्का झुलसा", "kn": "ಮೆಕ್ಕೆಜೋಳ ಬ್ಲೈಟ್", "te": "మొక్కజొన్న బ్లైట్", "ta": "சோள தீக்காயம்"},
    "maize_(maize)_northern_leaf_blight": {"en": "Maize Northern Leaf Blight", "hi": "मक्का उत्तरी पत्ती झुलसा", "kn": "ಮೆಕ್ಕೆಜೋಳ ಉತ್ತರ ಎಲೆ ಬ್ಲೈಟ್", "te": "మొక్కజొన్న ఉత్తర ఆకు బ్లైట్", "ta": "சோள வடக்கு இலை தீக்காயம்"},
    "maize_(maize)_common_rust_": {"en": "Maize Common Rust", "hi": "मक्का सामान्य रस्ट", "kn": "ಮೆಕ್ಕೆಜೋಳ ತುಕ್ಕು", "te": "మొక్కజొన్న తుప్పు", "ta": "சோள துரு"},
    "maize_(maize)_healthy": {"en": "Healthy Maize", "hi": "स्वस्थ मक्का", "kn": "ಆರೋಗ್ಯಕರ ಮೆಕ್ಕೆಜೋಳ", "te": "ఆరోగ్యకరమైన మొక్కజొన్న", "ta": "ஆரோக்கியமான சோளம்"},
    "tomato_early_blight": {"en": "Tomato Early Blight", "hi": "टमाटर अगेती झुलसा", "kn": "ಟೊಮ್ಯಾಟೊ ಮುಂಚೆಯ ಬ್ಲೈಟ್", "te": "టమాటా ముందస్తు బ్లైట్", "ta": "தக்காளி ஆரம்ப தீக்காயம்"},
    "tomato_late_blight": {"en": "Tomato Late Blight", "hi": "टमाटर पछेती झुलसा", "kn": "ಟೊಮ್ಯಾಟೊ ತಡವಾದ ಬ್ಲೈಟ್", "te": "టమాటా చివరి బ్లైట్", "ta": "தக்காளி தாமதமான தீக்காயம்"},
    "tomato_healthy": {"en": "Healthy Tomato", "hi": "स्वस्थ टमाटर", "kn": "ಆರೋಗ್ಯಕರ ಟೊಮ್ಯಾಟೊ", "te": "ఆరోగ్యకరమైన టమాటా", "ta": "ஆரோக்கியமான தக்காளி"},
    "potato_early_blight": {"en": "Potato Early Blight", "hi": "आलू अगेती झुलसा", "kn": "ಆಲೂಗಡ್ಡೆ ಮುಂಚೆಯ ಬ್ಲೈಟ್", "te": "బంగాళదుంప ముందస్తు బ్లైట్", "ta": "உருளைக்கிழங்கு ஆரம்ப தீக்காயம்"},
    "potato_late_blight": {"en": "Potato Late Blight", "hi": "आलू पछेती झुलसा", "kn": "ಆಲೂಗಡ್ಡೆ ತಡವಾದ ಬ್ಲೈಟ್", "te": "బంగాళదుంప చివరి బ్లైట్", "ta": "உருளைக்கிழங்கு தாமதமான தீக்காயம்"},
    "potato_healthy": {"en": "Healthy Potato", "hi": "स्वस्थ आलू", "kn": "ಆರೋಗ್ಯಕರ ಆಲೂಗಡ್ಡೆ", "te": "ఆరోగ్యకరమైన బంగాళదుంప", "ta": "ஆரோக்கியமான உருளைக்கிழங்கு"},
    "sugarcane_redrot": {"en": "Sugarcane Red Rot", "hi": "गन्ना लाल सड़न", "kn": "ಕಬ್ಬು ಕೆಂಪು ಕೊಳೆತ", "te": "చెరకు ఎరుపు కుళ్ళు", "ta": "கரும்பு சிவப்பு அழுகல்"},
    "sugarcane_rust": {"en": "Sugarcane Rust", "hi": "गन्ना रस्ट", "kn": "ಕಬ್ಬು ತುಕ್ಕು", "te": "చెరకు తుప్పు", "ta": "கரும்பு துரு"},
    "sugarcane_healthy": {"en": "Healthy Sugarcane", "hi": "स्वस्थ गन्ना", "kn": "ಆರೋಗ್ಯಕರ ಕಬ್ಬು", "te": "ఆరోగ్యకరమైన చెరకు", "ta": "ஆரோக்கியமான கரும்பு"},
    "wheat_yellow_rust": {"en": "Wheat Yellow Rust", "hi": "गेहूं पीला रस्ट", "kn": "ಗೋಧಿ ಹಳದಿ ತುಕ್ಕು", "te": "గోధుమ పసుపు తుప్పు", "ta": "கோதுமை மஞ்சள் துரு"},
    "wheat_healthy": {"en": "Healthy Wheat", "hi": "स्वस्थ गेहूं", "kn": "ಆರೋಗ್ಯಕರ ಗೋಧಿ", "te": "ఆరోగ్యకరమైన గోధుమ", "ta": "ஆரோக்கியமான கோதுமை"},
    "ragi_blast": {"en": "Ragi Blast", "hi": "रागी ब्लास्ट", "kn": "ರಾಗಿ ಬ್ಲಾಸ್ಟ್", "te": "రాగి బ్లాస్ట్", "ta": "கேழ்வரகு வெடிப்பு"},
    "ragi_healthy": {"en": "Healthy Ragi", "hi": "स्वस्थ रागी", "kn": "ಆರೋಗ್ಯಕರ ರಾಗಿ", "te": "ఆరోగ్యకరమైన రాగి", "ta": "ஆரோக்கியமான கேழ்வரகு"},
}

# Chhattisgarhi names, merged into every DISEASE_NAMES entry below.
# Local crop words are paired with the common one: पताल (टमाटर), कुसियार (गन्ना),
# मड़िया (रागी); गहूं = wheat. Rust = गेरुआ, blast = झोंका, as in Hindi farm advisories.
_DISEASE_NAMES_HNE = {
    "uncertain_detection": "पक्का पता नइ चलिस - साफ फोटो चाही",
    "unknown": "पता नइ - फसल के फोटो डारव",
    "maize_blight": "मक्का के झुलसा रोग",
    "maize_(maize)_northern_leaf_blight": "मक्का के उत्तरी पाना झुलसा",
    "maize_(maize)_common_rust_": "मक्का के गेरुआ (रस्ट) रोग",
    "maize_(maize)_healthy": "मक्का बने हवय",
    "tomato_early_blight": "पताल (टमाटर) के अगेती झुलसा",
    "tomato_late_blight": "पताल (टमाटर) के पछेती झुलसा",
    "tomato_healthy": "पताल (टमाटर) बने हवय",
    "potato_early_blight": "आलू के अगेती झुलसा",
    "potato_late_blight": "आलू के पछेती झुलसा",
    "potato_healthy": "आलू बने हवय",
    "sugarcane_redrot": "कुसियार (गन्ना) के लाल सड़न",
    "sugarcane_rust": "कुसियार (गन्ना) के गेरुआ रोग",
    "sugarcane_healthy": "कुसियार (गन्ना) बने हवय",
    "wheat_yellow_rust": "गहूं के पीला गेरुआ",
    "wheat_healthy": "गहूं बने हवय",
    "ragi_blast": "रागी (मड़िया) के झोंका रोग",
    "ragi_healthy": "रागी (मड़िया) बने हवय",
}
for _label, _name in _DISEASE_NAMES_HNE.items():
    DISEASE_NAMES.setdefault(_label, {"en": _label.replace("_", " ").title()})["hne"] = _name


def _get_disease_name(disease_label: str, lang: str) -> str:
    """Get localized disease name."""
    names = DISEASE_NAMES.get(disease_label, {})
    return names.get(lang, names.get("en", disease_label.replace("_", " ").title()))


def _market_advice_line(advice: dict[str, Any] | None, lang: str) -> str | None:
    """'Sell or wait' verdict in the farmer's language (utils.i18n web strings)."""
    if not isinstance(advice, dict) or advice.get("advice") in (None, "no_data"):
        return None
    try:
        from utils.i18n import t

        return t(f"advice_{advice['advice']}", lang, weeks=advice.get("wait_weeks") or "")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Market advice text unavailable: {e}")
        return None


def _format_response(state: dict[str, Any], lang: str = "en") -> str:
    """Format comprehensive response in the target language."""
    templates = RESPONSE_TEMPLATES.get(lang, RESPONSE_TEMPLATES["en"])
    compliance = state.get("compliance", {})

    # Check compliance first
    if not compliance.get("allowed", True):
        return (
            f"⚠️ {templates['compliance_alert']}\n\n"
            f"❌ {templates['consult']}\n\n"
            "Blocked substances: "
            + ", ".join(
                v.get("chemical", str(v)) if isinstance(v, dict) else str(v)
                for v in compliance.get("violations", [])
            )
        )

    # Build response
    disease = state.get("disease_prediction", {})
    disease_label = disease.get("label", "unknown")
    confidence = disease.get("confidence", 0.0)

    knowledge = state.get("knowledge", {})
    weather = knowledge.get("weather", {})
    market = knowledge.get("market", {})
    agronomy = knowledge.get("agronomy", {})

    recommendations = state.get("recommendations", [])
    treatment = state.get("treatment", "")
    
    # Handle uncertain/unknown detection
    if disease_label in ["uncertain_detection", "unknown", "error"]:
        uncertain_msg = {
            "en": "⚠️ Could not identify crop disease clearly.\n\n📸 Tips for better photo:\n• Use good lighting\n• Take close-up of affected leaf\n• Avoid shadows and blur\n• Show both healthy and diseased parts\n\nPlease upload a clearer photo of the affected crop leaf.",
            "hi": "⚠️ फसल की बीमारी स्पष्ट रूप से पहचान नहीं हो पाई।\n\n📸 बेहतर फोटो के लिए:\n• अच्छी रोशनी का उपयोग करें\n• प्रभावित पत्ती का क्लोज-अप लें\n• छाया और धुंधलापन से बचें\n\nकृपया प्रभावित फसल की पत्ती की स्पष्ट फोटो अपलोड करें।",
            "hne": "⚠️ फसल के बीमारी ल बने ढंग ले नइ पहिचान सकेन।\n\n📸 बने फोटो बर:\n• दिन के अंजोर म फोटो खींचव\n• बीमार पाना ल तीर ले खींचव\n• छइहाँ अउ धुंधला फोटो ले बचव\n• बने अउ बीमार, दूनो हिस्सा देखावव\n\nबीमार पाना के साफ फोटो फेर डारव।",
            "kn": "⚠️ ಬೆಳೆ ರೋಗವನ್ನು ಸ್ಪಷ್ಟವಾಗಿ ಗುರುತಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.\n\n📸 ಉತ್ತಮ ಫೋಟೋಗಾಗಿ:\n• ಉತ್ತಮ ಬೆಳಕು ಬಳಸಿ\n• ಪ್ರಭಾವಿತ ಎಲೆಯ ಕ್ಲೋಸ್-ಅಪ್ ತೆಗೆಯಿರಿ\n• ನೆರಳು ಮತ್ತು ಮಸುಕು ತಪ್ಪಿಸಿ\n\nದಯವಿಟ್ಟು ಪ್ರಭಾವಿತ ಬೆಳೆ ಎಲೆಯ ಸ್ಪಷ್ಟ ಫೋಟೋ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
            "te": "⚠️ పంట వ్యాధిని స్పష్టంగా గుర్తించలేకపోయాము.\n\n📸 మంచి ఫోటో కోసం:\n• మంచి వెలుతురు ఉపయోగించండి\n• ప్రభావిత ఆకు క్లోజ్-అప్ తీయండి\n• నీడలు మరియు అస్పష్టత నివారించండి\n\nదయచేసి ప్రభావిత పంట ఆకు యొక్క స్పష్టమైన ఫోటో అప్‌లోడ్ చేయండి.",
            "ta": "⚠️ பயிர் நோயை தெளிவாக அடையாளம் காண முடியவில்லை.\n\n📸 சிறந்த புகைப்படத்திற்கு:\n• நல்ல ஒளியைப் பயன்படுத்தவும்\n• பாதிக்கப்பட்ட இலையின் க்ளோஸ்-அப் எடுக்கவும்\n• நிழல் மற்றும் மங்கலைத் தவிர்க்கவும்\n\nபாதிக்கப்பட்ட பயிர் இலையின் தெளிவான புகைப்படத்தை பதிவேற்றவும்.",
        }
        return uncertain_msg.get(lang, uncertain_msg["en"])

    lines = [
        f"🌾 {templates['header']}",
        "=" * 40,
        "",
        f"🔬 {templates['disease_detected'].format(disease=_get_disease_name(disease_label, lang))}",
        f"📊 {templates['confidence'].format(confidence=f'{confidence:.0%}')}",
    ]

    # Add severity if available and disease is valid
    if agronomy and disease_label not in ["uncertain_detection", "unknown"]:
        severity = agronomy.get("severity", "unknown")
        yield_loss = agronomy.get("yield_loss_range", "varies")
        lines.append(f"⚠️ {templates['severity'].format(severity=severity, yield_loss=yield_loss)}")

    lines.append("")

    # Weather info (enriched with OpenWeatherMap data)
    weather_line = f"🌤️ {templates['weather'].format(temp=weather.get('temp_c', 'N/A'), rain=weather.get('rain_mm', 0))}"
    if weather.get("weather_desc"):
        weather_line += f" ({weather['weather_desc']})"
    if weather.get("humidity"):
        weather_line += f", 💧 {weather['humidity']}%"
    if weather.get("wind_speed"):
        weather_line += f", 💨 {weather['wind_speed']}km/h"
    lines.append(weather_line)

    # Only show market info for valid crop detection, and only a real price (None = no recent data)
    if disease_label not in ["uncertain_detection", "unknown", "error"] and market.get("modal_price") is not None:
        lines.append(
            f"💰 {templates['market'].format(price=market['modal_price'], mandi=market.get('mandi') or 'Local')}"
        )
        advice_line = _market_advice_line(knowledge.get("market_advice"), lang)
        if advice_line:
            lines.append(f"   {advice_line}")

    lines.append("")

    # Recommended actions
    lines.append(f"📋 {templates['actions']}")

    # Add FULL treatment advice (from NVIDIA 70B model) with proper formatting
    if treatment:
        # Split multi-line treatment into properly indented lines
        treatment_lines = treatment.strip().split("\n")
        for tline in treatment_lines:
            tline = tline.strip()
            if tline:
                if tline.startswith(("•", "-", "*", "●")):
                    lines.append(f"   {tline}")
                elif tline[0:1].isdigit():
                    lines.append(f"   {tline}")
                else:
                    lines.append(f"   💊 {tline}")

    # Add other recommendations
    for i, rec in enumerate(recommendations[:5], 1):
        if disease_label in ["uncertain_detection", "unknown"] and "market" in rec.lower():
            continue
        lines.append(f"   {i}. {rec}")

    lines.append("")

    # Disclaimers
    disclaimers = compliance.get("disclaimers", [])
    if disclaimers:
        lines.append(f"📢 {templates['disclaimer']}")
        for disclaimer in disclaimers[:3]:
            lines.append(f"   • {disclaimer}")

    return "\n".join(lines)


SPOKEN_MAX_WORDS = 75
_SENTENCE_END = re.compile(r"(?<=[.!?\u0964\u0965])\s+|\n+")
_DIGITS = re.compile(r"\d+(?:[.,]\d+)?")


def _first_words(text: str, limit: int = SPOKEN_MAX_WORDS) -> str:
    """Whole opening sentences up to `limit` words; a first sentence longer than that is cut."""
    out: list[str] = []
    for sentence in (s.strip() for s in _SENTENCE_END.split(text) if s and s.strip()):
        words = sentence.split()
        if out and len(out) + len(words) > limit:
            break
        out += words
        if len(out) >= limit:
            return " ".join(out[:limit])
    return " ".join(out)


def spoken_summary(text: str, lang: str) -> str:
    """What the result slip reads out: the crop problem and what to do, in at most 75 words.

    The full answer stays on screen and in the PDF. An AI summary is used only when it keeps to the
    word limit, adds no number the answer does not have, and names no banned chemical; otherwise the
    answer's opening sentences are read.
    """
    clean = " ".join(str(text or "").split())
    if len(clean.split()) <= SPOKEN_MAX_WORDS:
        return clean
    if os.getenv("OPENAI_API_KEY") and os.getenv("FASAL_SPOKEN_SUMMARY", "1").lower() not in ("0", "false", "off"):
        try:
            from utils import genai_handler, voice_replies as vr
            name, hint = vr._lang_prompt(lang)
            prompt = f"""Summarise this crop diagnosis for a farmer who will HEAR it, not read it.
Language: {name}. {hint}
Say: what is wrong with the crop, then what to do about it (the most important 2-3 steps).
At most {SPOKEN_MAX_WORDS} words; short, simple sentences; no lists, markdown, emojis or headings.
Use ONLY facts from the text. Never add or change a number, dose, date, phone number or chemical name.
Text: {clean}
Summary:"""
            raw = re.sub(r"^\s*summary\s*:\s*", "", str(genai_handler.generate_text(prompt) or ""), flags=re.I)
            summary = vr.clean_spoken(raw)
            new_numbers = set(_DIGITS.findall(summary)) - set(_DIGITS.findall(clean))
            if summary and len(summary.split()) <= SPOKEN_MAX_WORDS + 10 and not new_numbers and not vr.has_banned(summary):
                return summary
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Spoken summary failed: {type(e).__name__}")
    return _first_words(clean)


def _generate_voice(text: str, lang: str, output_dir: Path) -> Path:
    """Generate voice output using gTTS. Truncated for speed."""
    tts_lang = LANGUAGE_MAP.get(lang, "en")
    audio_path = output_dir / f"response_{lang}_{datetime.now().strftime('%H%M%S')}.mp3"

    if not tts_lang:
        logger.info(f"No gTTS voice for '{lang}'. Generating fallback audio.")
        return _generate_fallback_audio(output_dir)

    try:
        # Simplify text for TTS (remove emojis)
        clean_text = text.replace("🌾", "").replace("🔬", "").replace("📊", "")
        clean_text = clean_text.replace("⚠️", "").replace("🌤️", "").replace("💰", "")
        clean_text = clean_text.replace("📋", "").replace("📢", "").replace("💊", "")
        clean_text = clean_text.replace("❌", "").replace("=", "")

        # Read out a short summary: the problem and what to do (full report on screen and in the PDF)
        clean_text = spoken_summary(clean_text, lang)

        from utils import elevenlabs_tts
        if elevenlabs_tts.available(lang):
            try:
                elevenlabs_tts.save(clean_text, lang, audio_path)
                logger.info(f"Generated ElevenLabs voice output: {audio_path}")
                return audio_path
            except Exception as e:  # noqa: BLE001
                logger.warning(f"ElevenLabs voice failed, using gTTS: {e}")

        tts = gTTS(text=clean_text, lang=tts_lang, slow=False)
        tts.save(str(audio_path))
        logger.info(f"Generated voice output: {audio_path}")
        return audio_path

    except Exception as e:
        logger.warning(f"gTTS failed: {e}. Generating fallback audio.")
        return _generate_fallback_audio(output_dir)


def _generate_fallback_audio(output_dir: Path) -> Path:
    """Generate fallback audio (beep tone) when TTS is unavailable."""
    audio_path = output_dir / "fallback_response.wav"

    sample_rate = 16000
    duration = 2.0
    frequencies = [440, 550, 660]  # A4, C#5, E5 chord

    with wave.open(str(audio_path), "w") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)

        frames = []
        for i in range(int(duration * sample_rate)):
            value = sum(
                int(4000 * math.sin(2 * math.pi * f * (i / sample_rate)))
                for f in frequencies
            )
            value = max(-32767, min(32767, value))
            frames.append(struct.pack("<h", value))

        wav_file.writeframes(b"".join(frames))

    logger.info(f"Generated fallback audio: {audio_path}")
    return audio_path


def _calculate_health_trajectory(disease_label: str, confidence: float) -> tuple[float, float]:
    if disease_label == "invalid_image" or "invalid" in disease_label.lower():
        return 0.0, 0.0

    # Base health depends on disease severity
    severity_map = {
        "healthy": (85, 95),
        "blight": (35, 75),
        "rust": (45, 80),
        "rot": (25, 65),
        "blast": (40, 78),
        "spot": (50, 82),
        "default": (50, 80),
    }

    before_health = 50.0
    after_potential = 85.0

    for keyword, (before, after) in severity_map.items():
        if keyword in disease_label.lower():
            before_health = before
            after_potential = after
            break

    # Adjust based on confidence (higher confidence = more accurate projection)
    improvement = (after_potential - before_health) * confidence
    after_health = before_health + improvement

    return before_health, min(95.0, after_health)


def run_output(state: dict[str, Any]) -> dict[str, Any]:
    """
    LangGraph node: Generate final output (text, voice, chart, PDF).

    Input state keys:
        - disease_prediction: Disease info from vision
        - knowledge: Weather, market, agronomy info
        - recommendations: Action recommendations
        - treatment: Disease treatment
        - compliance: Compliance report
        - lang/user_language: Language code

    Output state keys:
        - final_response: Formatted text response
        - voice_output_path: Path to audio file
        - bloom_figure: Plotly figure object
        - audit_pdf_path: Path to PDF audit log
        - status: "output_complete"
    """
    lang = state.get("lang", state.get("user_language", "en"))
    compliance = state.get("compliance", {})

    # Generate text response
    response_text = _format_response(state, lang)

    # Setup output directory
    out_dir = Path("models/outputs")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Generate voice
    audio_path = _generate_voice(response_text, lang, out_dir)

    # Generate Bloom Simulator chart
    disease = state.get("disease_prediction", {})
    disease_label = disease.get("label", "unknown")
    confidence = disease.get("confidence", 0.0)

    before_health, after_health = _calculate_health_trajectory(disease_label, confidence)
    bloom_figure = build_bloom_figure(
        before_health=before_health,
        after_health=after_health,
        days=14,
    )

    # Generate audit PDF
    audit_payload = {
        "disease": disease_label,
        "disease_localized": _get_disease_name(disease_label, lang),
        "confidence": f"{confidence:.2%}",
        "crop_type": state.get("crop_type", "unknown"),
        "compliance_allowed": compliance.get("allowed", True),
        "risk_level": compliance.get("risk_level", "low"),
        "violations": ", ".join(
            v.get("name", str(v)) if isinstance(v, dict) else str(v)
            for v in compliance.get("violations", [])
        ) or "None",
        "disclaimers": " | ".join(
            d if isinstance(d, str) else str(d)
            for d in compliance.get("disclaimers", [])[:3]
        ),
        "recommendations": state.get("recommendations", [])[:5],
        "weather": state.get("knowledge", {}).get("weather", {}),
        "market": state.get("knowledge", {}).get("market", {}),
        "language": lang,
        "timestamp": datetime.now().isoformat(),
    }
    audit_pdf_path = generate_audit_pdf(audit_payload)

    return {
        **state,
        "final_response": response_text,
        "voice_output_path": str(audio_path),
        "bloom_figure": bloom_figure,
        "audit_pdf_path": audit_pdf_path,
        "loss_record": _build_loss_record(state, lang, before_health, out_dir),
        "status": "output_complete",
    }


def _build_loss_record(state: dict[str, Any], lang: str, health_before: float, out_dir: Path) -> dict[str, Any] | None:
    """Crop-loss record (utils/crop_loss.py) when a photo was sent; None for text-only requests."""
    if state.get("image") is None and not state.get("image_bytes"):
        return None
    try:
        from utils.crop_loss import build_loss_record

        disease = state.get("disease_prediction") or {}
        label = str(disease.get("label") or "unknown")
        crop = state.get("crop_type")
        if not crop or crop in ("unknown", "uncertain", "invalid"):
            crop = state.get("detected_crop")
        return build_loss_record(
            image_bytes=state.get("image_bytes"),
            image=state.get("image"),
            crop=crop,
            label=label,
            confidence=float(disease.get("confidence") or 0.0),
            health_before=health_before,
            cause_name=" ".join(str(_get_disease_name(label, lang)).split()),
            cause_name_en=" ".join(str(_get_disease_name(label, "en")).split()),
            model=disease.get("source"),
            state=state.get("state_name") or None,
            district=state.get("district") or None,
            device=state.get("device_location"),
            user_text=state.get("user_text") or "",
            output_dir=out_dir,
        )
    except Exception as e:  # noqa: BLE001 - the advisory must not fail because of the record
        logger.error(f"Crop loss record failed: {e}", exc_info=True)
        return None


# Export
__all__ = ["run_output", "RESPONSE_TEMPLATES", "DISEASE_NAMES"]
