"""
Voice front door, step 2: the short spoken answer (docs/VOICE_API.md, POST /api/voice).

compose() turns the intent, slots and the payload of the feature it ran (market advice,
weather advice, diagnosis result, helplines) into at most ~60 words, numbers kept as digits:
- Templates for Hindi, Marathi, Chhattisgarhi and English (any other language gets English).
  Advice and alert texts come from the app's own strings (utils/i18n.py), so they read the same
  as the cards on screen.
- With an LLM, the template and the facts behind it are reworded in the farmer's language. The
  wording is rejected (template kept) if it adds a number that is not in the facts or names a
  banned pesticide.
"""
from __future__ import annotations

import importlib
import json
import logging
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

TEMPLATE_LANGS = ("en", "hi", "mr", "hne")
DEVANAGARI_LANGS = frozenset({"hi", "mr", "hne"})
MAX_WORDS = 60
IST = timezone(timedelta(hours=5, minutes=30))

CROP_NAMES: dict[str, dict[str, str]] = {
    "en": {"rice": "paddy", "wheat": "wheat", "maize": "maize", "tomato": "tomato", "potato": "potato",
           "onion": "onion", "cotton": "cotton", "soybean": "soybean", "groundnut": "groundnut", "ragi": "ragi",
           "sugarcane": "sugarcane"},
    "hi": {"rice": "धान", "wheat": "गेहूं", "maize": "मक्का", "tomato": "टमाटर", "potato": "आलू", "onion": "प्याज",
           "cotton": "कपास", "soybean": "सोयाबीन", "groundnut": "मूंगफली", "ragi": "रागी", "sugarcane": "गन्ना"},
    "mr": {"rice": "भात", "wheat": "गहू", "maize": "मका", "tomato": "टोमॅटो", "potato": "बटाटा", "onion": "कांदा",
           "cotton": "कापूस", "soybean": "सोयाबीन", "groundnut": "भुईमूग", "ragi": "नाचणी", "sugarcane": "ऊस"},
    "hne": {"rice": "धान", "wheat": "गहूं", "maize": "मक्का", "tomato": "पताल", "potato": "आलू", "onion": "गोंदली",
            "cotton": "कपास", "soybean": "सोयाबीन", "groundnut": "मूंगफली", "ragi": "रागी", "sugarcane": "कुसियार"},
}

# Sentences the replies are built from ({...} filled per reply)
PHRASES: dict[str, dict[str, str]] = {
    "en": {
        "today": "today", "tomorrow": "tomorrow",
        "price": "Government mandi data: {crop} in {place} is {price} rupees per quintal.",
        "msp": "The government MSP is {msp} rupees.",
        "advice": "Advice: {advice}.",
        "best_mandi": "{district} mandi is paying {price} rupees.",
        "ask_kcc": "For today's rate near you, call the Kisan Call Centre on 1800-180-1551.",
        "dose_guard": "Never use more than the dose written on the label. A stronger dose does not work faster: it burns the crop, harms your health and leaves poison in the food. Spray the label dose, and if it is not working, call the Kisan Call Centre on 1800-180-1551.",
        "banned_chem": "That pesticide is banned or restricted in India. Please don't use it; ask your nearest KVK or the Kisan Call Centre on 1800-180-1551 for a safe alternative.",
        "chat_failed": "I couldn't answer that right now. Ask me about mandi prices, rain, crop disease or crop loss, or call the Kisan Call Centre on 1800-180-1551.",
        "offer_above": "{offer} rupees is more than today's rate of {ref} rupees in {place}. If the trader really pays this, it is a good deal: sell, and watch the weighing.",
        "offer_fair": "{offer} rupees is a fair price. Today's rate in {place} is {ref} rupees.",
        "offer_low": "{offer} rupees is low. Today's rate in {place} is {ref} rupees, {gap} rupees more. Ask for at least {ref} rupees.",
        "offer_below_msp": "{offer} rupees is below the government MSP of {msp} rupees. Sell at a government procurement centre instead.",
        "offer_better": "{market} mandi in {district} is paying {price} rupees today, {gain} rupees more per quintal.",
        "loss_photos": "Take photos of the damaged crop now; I will make a record with the time and location for your claim.",
        "no_prices": "Mandis in {place} have not reported {crop} today.",
        "alert": "Warning: risk of {threat} from {date}.",
        "rain_week": "About {mm} mm of rain is expected in the next 7 days.",
        "rain_tomorrow": "Tomorrow {mm} mm, {chance}% chance.",
        "rain_tomorrow_low": "Little chance of rain tomorrow.",
        "rain_none": "Little chance of rain in the next 7 days.",
        "weather_unavailable": "The weather forecast is not available right now. Please ask again later.",
        "water_for": "{crop}: {advice}.",
        "disease": "This looks like {disease} on your {crop}.",
        "disease_nocrop": "This looks like {disease}.",
        "uncertain": "I can't be sure of the disease from words alone.",
        "first_step": "First step: {action}",
        "safe_step": "Pick off and destroy badly affected leaves, and don't spray without advice.",
        "photo_ask": "Send a clear photo of the leaves and I will check it.",
        "diag_failed": "The check could not finish right now. Send a photo or ask again in a while.",
        "kisan": "Call the Kisan Call Center free on {number}.",
        "kvk": "Your nearest centre is {name}.",
        "kvk_phone": "Your nearest centre is {name}, phone {phone}.",
        "loss": "To make a crop loss record, take a photo of the damaged crop. For insurance, tell your insurer "
                "within 72 hours of the damage, or call 14447.",
        "photo": "Fine. Take a clear photo of the sick part of the crop.",
        "need_crop": "Which crop? I have mandi prices for paddy, wheat, maize, cotton, soybean, groundnut, ragi, tomato, potato, onion and sugarcane.",
        "need_place": "Which district are you in? Say the district name.",
        "unclear": "Sorry, I can help with farming: crop disease, mandi prices, rain, watering, crop loss and helplines. Please ask again, for example: what is the price of paddy?",
        "chat_nokey": "The AI for this question is not switched on yet, the key is not set. You can ask about "
                      "prices, weather, watering, crop disease or the helpline.",
    },
    "hi": {
        "today": "आज", "tomorrow": "कल",
        "price": "सरकारी मंडी आंकड़ों के अनुसार {place} में {crop} का भाव {price} रुपये प्रति क्विंटल है।",
        "msp": "सरकारी MSP {msp} रुपये है।",
        "advice": "सलाह: {advice}।",
        "best_mandi": "{district} मंडी में {price} रुपये भाव मिल रहा है।",
        "ask_kcc": "आपके पास का आज का भाव जानने के लिए किसान कॉल सेंटर 1800-180-1551 पर कॉल करें।",
        "dose_guard": "लेबल पर लिखी मात्रा से ज़्यादा दवा कभी न डालें। ज़्यादा दवा जल्दी असर नहीं करती: फसल जलती है, आपकी सेहत बिगड़ती है और अनाज में ज़हर रह जाता है। लेबल वाली मात्रा ही छिड़किए, असर न हो तो किसान कॉल सेंटर 1800-180-1551 पर कॉल कीजिए।",
        "banned_chem": "यह कीटनाशक भारत में प्रतिबंधित है। इसका इस्तेमाल न करें; सुरक्षित विकल्प के लिए नज़दीकी KVK या किसान कॉल सेंटर 1800-180-1551 से पूछें।",
        "chat_failed": "अभी इसका जवाब नहीं दे पाया। मंडी भाव, बारिश, फसल रोग या फसल नुकसान के बारे में पूछिए, या किसान कॉल सेंटर 1800-180-1551 पर कॉल कीजिए।",
        "offer_above": "{offer} रुपये आज के भाव से ज़्यादा है; आज {place} में भाव {ref} रुपये है। अगर व्यापारी सच में इतना दे रहा है तो अच्छा सौदा है: बेच दीजिए, बस तौल पर नज़र रखिए।",
        "offer_fair": "{offer} रुपये सही भाव है। आज {place} में भाव {ref} रुपये है।",
        "offer_low": "{offer} रुपये कम है। आज {place} में भाव {ref} रुपये है, यानी {gap} रुपये ज़्यादा। कम से कम {ref} रुपये माँगिए।",
        "offer_below_msp": "{offer} रुपये सरकारी समर्थन मूल्य {msp} रुपये से कम है। सरकारी खरीदी केंद्र पर बेचिए।",
        "offer_better": "आज {district} की {market} मंडी में {price} रुपये मिल रहा है, प्रति क्विंटल {gain} रुपये ज़्यादा।",
        "loss_photos": "अभी खराब फसल की फोटो लीजिए, मैं क्लेम के लिए समय और जगह के साथ रिकॉर्ड बना दूँगा।",
        "no_prices": "आज {place} की मंडियों से {crop} का भाव नहीं आया।",
        "alert": "चेतावनी: {date} से {threat} का खतरा है।",
        "rain_week": "अगले 7 दिन में करीब {mm} मिमी बारिश का अनुमान है।",
        "rain_tomorrow": "कल {mm} मिमी, संभावना {chance}%।",
        "rain_tomorrow_low": "कल बारिश की संभावना कम है।",
        "rain_none": "अगले 7 दिन बारिश की संभावना कम है।",
        "weather_unavailable": "अभी मौसम का अनुमान नहीं मिल रहा। थोड़ी देर बाद फिर पूछिए।",
        "water_for": "{crop}: {advice}।",
        "disease": "{crop} में {disease} लग रहा है।",
        "disease_nocrop": "यह {disease} लग रहा है।",
        "uncertain": "सिर्फ़ सुनकर बीमारी पक्की नहीं बता सकते।",
        "first_step": "पहला काम: {action}",
        "safe_step": "ज़्यादा खराब पत्ते तोड़कर नष्ट करें और बिना सलाह के दवा न छिड़कें।",
        "photo_ask": "पत्तों की साफ़ फोटो भेजिए, तब पक्का बताएंगे।",
        "diag_failed": "जांच अभी पूरी नहीं हो पाई। फोटो भेजिए या थोड़ी देर बाद फिर पूछिए।",
        "kisan": "किसान कॉल सेंटर {number} पर मुफ़्त फोन करें।",
        "kvk": "आपका नज़दीकी केंद्र {name} है।",
        "kvk_phone": "आपका नज़दीकी केंद्र {name} है, फोन {phone}।",
        "loss": "फसल नुकसान का रिकॉर्ड बनाने के लिए खराब फसल की फोटो लीजिए। बीमा के लिए नुकसान के 72 घंटे के "
                "अंदर बीमा कंपनी को बताएं या 14447 पर फोन करें।",
        "photo": "ठीक है, फसल के बीमार हिस्से की साफ़ फोटो लीजिए।",
        "need_crop": "कौन सी फसल? मेरे पास धान, गेहूं, मक्का, कपास, सोयाबीन, मूंगफली, रागी, टमाटर, आलू, प्याज़ और गन्ने के मंडी भाव हैं।",
        "need_place": "आपका ज़िला कौन सा है? ज़िले का नाम बोलिए।",
        "unclear": "माफ़ कीजिए, मैं खेती में मदद करता हूँ: फसल रोग, मंडी भाव, बारिश, सिंचाई, फसल नुकसान और हेल्पलाइन। फिर से पूछिए, जैसे: धान का भाव क्या है?",
        "chat_nokey": "इस सवाल के लिए AI अभी चालू नहीं है, key सेट नहीं है। आप भाव, मौसम, सिंचाई, फसल रोग या "
                      "हेल्पलाइन के बारे में पूछ सकते हैं।",
    },
    "mr": {
        "today": "आज", "tomorrow": "उद्या",
        "price": "सरकारी बाजार आकडेवारीनुसार {place} मध्ये {crop} भाव {price} रुपये प्रति क्विंटल आहे.",
        "msp": "सरकारी हमीभाव (MSP) {msp} रुपये आहे.",
        "advice": "सल्ला: {advice}.",
        "best_mandi": "{district} बाजारात {price} रुपये भाव मिळत आहे.",
        "ask_kcc": "जवळचा आजचा भाव जाणण्यासाठी किसान कॉल सेंटर 1800-180-1551 वर कॉल करा.",
        "dose_guard": "लेबलवर लिहिलेल्या प्रमाणापेक्षा जास्त औषध कधीही वापरू नका. जास्त औषधाने लवकर फायदा होत नाही: पीक जळते, तब्येत बिघडते आणि धान्यात विष राहते. लेबलप्रमाणेच फवारणी करा, फरक न पडल्यास किसान कॉल सेंटर 1800-180-1551 वर कॉल करा.",
        "banned_chem": "हे कीटकनाशक भारतात बंदी घातलेले आहे. ते वापरू नका; सुरक्षित पर्यायासाठी जवळच्या KVK किंवा किसान कॉल सेंटर 1800-180-1551 ला विचारा.",
        "chat_failed": "आत्ता उत्तर देता आले नाही. बाजारभाव, पाऊस, पीक रोग किंवा पीक नुकसानाबद्दल विचारा, किंवा किसान कॉल सेंटर 1800-180-1551 वर कॉल करा.",
        "offer_above": "{offer} रुपये आजच्या भावापेक्षा जास्त आहे; आज {place} मध्ये भाव {ref} रुपये आहे. व्यापारी खरंच इतके देत असेल तर चांगला सौदा आहे: विका, फक्त वजनाकडे लक्ष ठेवा.",
        "offer_fair": "{offer} रुपये योग्य भाव आहे. आज {place} मध्ये भाव {ref} रुपये आहे.",
        "offer_low": "{offer} रुपये कमी आहे. आज {place} मध्ये भाव {ref} रुपये आहे, म्हणजे {gap} रुपये जास्त. किमान {ref} रुपये मागा.",
        "offer_below_msp": "{offer} रुपये सरकारी हमीभाव {msp} रुपयांपेक्षा कमी आहे. सरकारी खरेदी केंद्रावर विका.",
        "offer_better": "आज {district} मधील {market} बाजारात {price} रुपये मिळत आहे, प्रति क्विंटल {gain} रुपये जास्त.",
        "loss_photos": "आत्ता खराब पिकाचे फोटो काढा, मी दाव्यासाठी वेळ आणि ठिकाणासह नोंद तयार करेन.",
        "no_prices": "आज {place} मधील बाजारांनी {crop} चा भाव कळवलेला नाही.",
        "alert": "इशारा: {date} पासून {threat} चा धोका आहे.",
        "rain_week": "पुढील 7 दिवसांत सुमारे {mm} मिमी पावसाचा अंदाज आहे.",
        "rain_tomorrow": "उद्या {mm} मिमी, शक्यता {chance}%.",
        "rain_tomorrow_low": "उद्या पावसाची शक्यता कमी आहे.",
        "rain_none": "पुढील 7 दिवस पावसाची शक्यता कमी आहे.",
        "weather_unavailable": "सध्या हवामान अंदाज मिळत नाही. थोड्या वेळाने पुन्हा विचारा.",
        "water_for": "{crop}: {advice}.",
        "disease": "{crop} वर {disease} दिसत आहे.",
        "disease_nocrop": "हा {disease} दिसत आहे.",
        "uncertain": "फक्त ऐकून रोग नक्की सांगता येत नाही.",
        "first_step": "आधी हे करा: {action}",
        "safe_step": "जास्त खराब पाने काढून नष्ट करा आणि सल्ल्याशिवाय औषध फवारू नका.",
        "photo_ask": "पानांचा स्पष्ट फोटो पाठवा, मग नक्की सांगू.",
        "diag_failed": "तपासणी आत्ता पूर्ण झाली नाही. फोटो पाठवा किंवा थोड्या वेळाने पुन्हा विचारा.",
        "kisan": "किसान कॉल सेंटरला {number} वर मोफत फोन करा.",
        "kvk": "तुमचे जवळचे केंद्र {name} आहे.",
        "kvk_phone": "तुमचे जवळचे केंद्र {name} आहे, फोन {phone}.",
        "loss": "पीक नुकसानीची नोंद करण्यासाठी खराब पिकाचा फोटो काढा. विम्यासाठी नुकसानीनंतर 72 तासांत विमा "
                "कंपनीला कळवा किंवा 14447 वर फोन करा.",
        "photo": "ठीक आहे, पिकाच्या खराब भागाचा स्पष्ट फोटो काढा.",
        "need_crop": "कोणते पीक? माझ्याकडे भात, गहू, मका, कापूस, सोयाबीन, भुईमूग, नाचणी, टोमॅटो, बटाटा, कांदा आणि ऊस यांचे बाजारभाव आहेत.",
        "need_place": "तुमचा जिल्हा कोणता? जिल्ह्याचे नाव सांगा.",
        "unclear": "माफ करा, मी शेतीसाठी मदत करतो: पीक रोग, बाजारभाव, पाऊस, पाणी, पीक नुकसान आणि हेल्पलाइन. पुन्हा विचारा, उदा.: कापसाचा भाव काय आहे?",
        "chat_nokey": "या प्रश्नासाठी AI सध्या चालू नाही, key सेट केलेली नाही. तुम्ही भाव, हवामान, पाणी, पीक रोग "
                      "किंवा हेल्पलाइनबद्दल विचारू शकता.",
    },
    "hne": {
        "today": "आज", "tomorrow": "कल",
        "price": "सरकारी मंडी आंकड़ा के मुताबिक {place} म {crop} के भाव {price} रुपिया प्रति क्विंटल हे।",
        "msp": "सरकारी MSP {msp} रुपिया हे।",
        "advice": "सलाह: {advice}।",
        "best_mandi": "{district} मंडी म {price} रुपिया भाव मिलत हे।",
        "ask_kcc": "तीर के आज के भाव बर किसान कॉल सेंटर 1800-180-1551 म फोन करव।",
        "dose_guard": "लेबल म लिखे मात्रा ले जादा दवा कभू झन डारव। जादा दवा जल्दी असर नइ करय: फसल जरथे, तबियत बिगड़थे अउ अनाज म जहर रहि जाथे। लेबल वाला मात्रा छिंचव, असर नइ होय त किसान कॉल सेंटर 1800-180-1551 म फोन करव।",
        "banned_chem": "ए दवा भारत म बंद हे। एला झन बउरव; सुरक्षित दवा बर तीर के KVK या किसान कॉल सेंटर 1800-180-1551 ले पूछव।",
        "chat_failed": "अभी एकर जवाब नइ दे पाएंव। मंडी भाव, पानी-बादर, फसल के बीमारी या फसल नुकसान बर पूछव, या किसान कॉल सेंटर 1800-180-1551 म फोन करव।",
        "offer_above": "{offer} रुपिया आज के भाव ले जादा हे; आज {place} म भाव {ref} रुपिया हे। व्यापारी सिरतोन अतका देत हे त बढ़िया सौदा हे: बेच देव, बस तौल ल देखत रहव।",
        "offer_fair": "{offer} रुपिया ठीक भाव हे। आज {place} म भाव {ref} रुपिया हे।",
        "offer_low": "{offer} रुपिया कम हे। आज {place} म भाव {ref} रुपिया हे, माने {gap} रुपिया जादा। कम से कम {ref} रुपिया मांगव।",
        "offer_below_msp": "{offer} रुपिया सरकारी समर्थन मूल्य {msp} रुपिया ले कम हे। सरकारी खरीदी केंद्र म बेचव।",
        "offer_better": "आज {district} के {market} मंडी म {price} रुपिया मिलत हे, प्रति क्विंटल {gain} रुपिया जादा।",
        "loss_photos": "अभी खराब फसल के फोटो खींचव, मैं क्लेम बर समय अउ जगह के संग रिकॉर्ड बना देहूँ।",
        "no_prices": "आज {place} के मंडी ले {crop} के भाव नइ आइस।",
        "alert": "चेतावनी: {date} ले {threat} के खतरा हे।",
        "rain_week": "अवइया 7 दिन म करीब {mm} मिमी पानी गिरे के अनुमान हे।",
        "rain_tomorrow": "कल {mm} मिमी, संभावना {chance}%।",
        "rain_tomorrow_low": "कल पानी गिरे के संभावना कम हे।",
        "rain_none": "अवइया 7 दिन पानी गिरे के संभावना कम हे।",
        "weather_unavailable": "अभी मौसम के अनुमान नइ मिलत हे। थोरिक बाद फेर पूछव।",
        "water_for": "{crop}: {advice}।",
        "disease": "{crop} म {disease} लगत हे।",
        "disease_nocrop": "ए {disease} लगत हे।",
        "uncertain": "सिरिफ सुन के बीमारी पक्का नइ बताए सकन।",
        "first_step": "पहिली काम: {action}",
        "safe_step": "जादा खराब पाना ला टोर के नष्ट करव अउ बिना सलाह के दवई झन छिंचव।",
        "photo_ask": "पाना के साफ फोटो भेजव, तब पक्का बताबो।",
        "diag_failed": "जांच अभी पूरा नइ हो पाइस। फोटो भेजव या थोरिक बाद फेर पूछव।",
        "kisan": "किसान कॉल सेंटर {number} म मुफ्त फोन करव।",
        "kvk": "तुंहर तीर के केंद्र {name} हे।",
        "kvk_phone": "तुंहर तीर के केंद्र {name} हे, फोन {phone}।",
        "loss": "फसल नुकसान के रिकॉर्ड बनाए बर खराब फसल के फोटो खींचव। बीमा बर नुकसान के 72 घंटा के भीतर बीमा "
                "कंपनी ला बतावव या 14447 म फोन करव।",
        "photo": "ठीक हे, फसल के बीमार हिस्सा के साफ फोटो खींचव।",
        "need_crop": "कोन फसल? मोर कर धान, गहूं, मक्का, कपास, सोयाबीन, मूंगफली, रागी, टमाटर, आलू, प्याज अउ गन्ना के मंडी भाव हे।",
        "need_place": "तुंहर जिला कोन हे? जिला के नाव बोलव।",
        "unclear": "माफी देहू, मैं खेती म मदद करथंव: फसल के बीमारी, मंडी भाव, पानी-बादर, सिंचाई, फसल नुकसान अउ हेल्पलाइन। फेर से पूछव, जइसे: धान के भाव का हे?",
        "chat_nokey": "ए सवाल बर AI अभी चालू नइ हे, key सेट नइ हे। तुमन भाव, मौसम, पानी, फसल के बीमारी या "
                      "हेल्पलाइन बर पूछ सकथव।",
    },
}

_MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
              "November", "December"]
BANNED_HINT = "Endosulfan, Monocrotophos, Methyl Parathion, Phorate, Carbofuran, Paraquat"


# ── Small helpers ────────────────────────────────────────────────────────────
def template_lang(lang: Any) -> str:
    code = str(lang or "en").strip().lower()
    return code if code in TEMPLATE_LANGS else "en"


def phrase(key: str, lang: str, **vars: Any) -> str:
    text = PHRASES[template_lang(lang)].get(key) or PHRASES["en"][key]
    return text.format(**vars) if vars else text


def app_text(key: str, lang: str, **vars: Any) -> str | None:
    """One of the app's own strings (utils/i18n.py), formatted; None if missing."""
    try:
        i18n = importlib.import_module("utils.i18n")
        text = i18n.t(key, lang, **vars) if vars else i18n.t(key, lang)
    except Exception:  # noqa: BLE001 - missing key, missing var, stubbed module
        return None
    text = " ".join(str(text or "").split())
    return text if text and text != key else None


def month_name(month: int, lang: str) -> str:
    return app_text(f"month_{month}", lang) or _MONTHS_EN[month - 1]


def today_ist() -> date:
    return datetime.now(IST).date()


def spoken_date(value: Any, lang: str, today: date | None = None) -> str:
    """"2026-12-01" -> "1 December" (or "today"/"tomorrow"); "2025-10" -> "October 2025"."""
    s = str(value or "").strip()
    m = re.match(r"^(\d{4})-(\d{2})(?:-(\d{2}))?", s)
    if not m:
        return s
    year, month = int(m.group(1)), int(m.group(2))
    if not 1 <= month <= 12:
        return s
    if not m.group(3):
        return f"{month_name(month, lang)} {year}"
    try:
        d = date(year, month, int(m.group(3)))
    except ValueError:
        return s
    today = today or today_ist()
    if d == today:
        return phrase("today", lang)
    if d == today + timedelta(days=1):
        return phrase("tomorrow", lang)
    return f"{d.day} {month_name(month, lang)}"


def crop_name(crop: str | None, lang: str) -> str | None:
    if not crop:
        return None
    return CROP_NAMES[template_lang(lang)].get(crop) or crop


def place_name(name: str | None, lang: str) -> str | None:
    """District/state name, in Devanagari for Hindi, Marathi and Chhattisgarhi when we know it."""
    if not name or template_lang(lang) not in DEVANAGARI_LANGS:
        return name
    try:
        words = importlib.import_module("utils.voice_intent").PLACE_WORDS.get(name) or []
    except Exception:  # noqa: BLE001
        return name
    native = next((w.rstrip("*") for w in words if not w.isascii() and " " not in w), None)
    return native or name


def _vars_spoken(vars: Any, lang: str) -> dict[str, str]:
    """Alert / advice vars with ISO dates spoken and month numbers named. {date} in an action is
    a deadline ("spray before {date}"), so it is never "today"."""
    out = {}
    for k, v in (vars if isinstance(vars, dict) else {}).items():
        if k == "month" and str(v).isdigit() and 1 <= int(v) <= 12:
            out[k] = month_name(int(v), lang)
        elif isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v):
            spoken = spoken_date(v, lang)
            if k == "date" and spoken == phrase("today", lang):
                spoken = spoken_date(v, lang, today=date.min)  # the calendar date
            out[k] = spoken
        else:
            out[k] = str(v)
    return out


# "Water on today" -> "Water today": the app's "{day}" strings expect a date
_RELATIVE_FIXES = {
    "en": (("on today", "today"), ("on tomorrow", "tomorrow")),
    "hi": (("आज को", "आज"), ("कल को", "कल")),
    "hne": (("आज के", "आज"), ("कल के", "कल")),
    "mr": (("आज रोजी", "आज"), ("उद्या रोजी", "उद्या")),
}


def _relative_fix(text: str | None, lang: str) -> str | None:
    for a, b in _RELATIVE_FIXES.get(template_lang(lang), ()) if text else ():
        text = text.replace(a, b)
    return text


def keyed_text(item: Any, lang: str) -> str | None:
    """{"key", "vars"} from the domain modules -> the app's sentence in `lang`."""
    if not isinstance(item, dict) or not item.get("key"):
        return None
    return app_text(str(item["key"]), lang, **_vars_spoken(item.get("vars"), lang))


def _end(text: str, lang: str) -> str:
    """Close a sentence the way the language does (danda for Hindi and Chhattisgarhi)."""
    text = text.strip().rstrip(".।")
    return text + ("।" if template_lang(lang) in ("hi", "hne") else ".")


def _num(value: Any) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def _int(value: Any) -> int | None:
    f = _num(value)
    return int(round(f)) if f is not None else None


def join_words(parts: list[str | None], limit: int = MAX_WORDS) -> str:
    """Sentences in priority order, stopping before ~limit words (the first is always kept)."""
    out: list[str] = []
    count = 0
    for p in parts:
        if not p:
            continue
        n = len(p.split())
        if out and count + n > limit:
            break
        out.append(p)
        count += n
    return " ".join(out)


_SYMBOLS_RE = re.compile(r"[*#_`>|\[\]]+")


# Devanagari, Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada digits -> 0-9
INDIC_DIGITS = str.maketrans({chr(base + i): str(i) for base in (0x966, 0x9E6, 0xA66, 0xAE6, 0xB66, 0xBE6, 0xC66, 0xCE6)
                              for i in range(10)})


def clean_spoken(text: Any) -> str:
    """No markdown, emojis or Indic digits; one line."""
    s = str(text or "").translate(INDIC_DIGITS)
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("So", "Cs", "Co"))
    s = _SYMBOLS_RE.sub(" ", s)
    return " ".join(s.split()).strip(" \"'")


def _fits_script(text: str, lang: str) -> bool:
    """Is the text mostly in the reply language's script (Devanagari for hi/mr/hne, Latin otherwise)?"""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False
    deva = sum(1 for ch in letters if "ऀ" <= ch <= "ॿ")
    share = deva / len(letters)
    return share >= 0.6 if template_lang(lang) in DEVANAGARI_LANGS else share <= 0.1


def has_banned(text: str) -> bool:
    try:
        from agents.compliance_agent import _check_banned_substances

        return bool(_check_banned_substances(text))
    except Exception as e:  # noqa: BLE001 - the pipeline already screened its treatment text
        logger.warning(f"Banned-substance check unavailable: {e}")
        return False


# ── Drafts (template reply + the facts behind it) ────────────────────────────
def _place_of(slots: dict, data: dict | None, lang: str) -> str | None:
    d = data or {}
    loc = d.get("location") if isinstance(d.get("location"), dict) else {}
    name = slots.get("district") or d.get("district") or loc.get("district") or slots.get("state") or d.get("state")
    return place_name(name, lang)


INDIA = {"en": "India", "hi": "भारत", "mr": "भारत", "hne": "भारत"}


def market_draft(slots: dict, data: dict | None, lang: str) -> tuple[str, dict]:
    d = data if isinstance(data, dict) else {}
    crop = crop_name(slots.get("crop") or d.get("crop"), lang) or ""
    place = _place_of(slots, d, lang) or ""
    current = d.get("current") if isinstance(d.get("current"), dict) else {}
    price = _int(current.get("price"))
    advice = str(d.get("advice") or "no_data")
    if price is None or advice == "no_data":
        msp = _int(d.get("msp"))
        parts = [phrase("no_prices", lang, crop=crop, place=place),
                 phrase("msp", lang, msp=msp) if msp else None,
                 phrase("ask_kcc", lang)]
        return join_words([_end(x, lang) if x else None for x in parts]), {"crop": crop, "place": place,
                                                                            "prices": None, "msp_rupees": msp}
    if current.get("level") == "national":
        place = INDIA.get(template_lang(lang), "India")
    when = spoken_date(current.get("as_of") or d.get("data_as_of"), lang)
    msp = _int(d.get("msp"))
    advice_text = app_text(f"advice_{advice}", lang, weeks=d.get("wait_weeks") or "")
    reasons = [keyed_text(r, lang) for r in d.get("reasons") or []]
    best = d.get("best_mandi") if isinstance(d.get("best_mandi"), dict) else {}
    best_price = _int(best.get("price"))
    parts = [
        phrase("price", lang, crop=crop, place=place, price=price, date=when),
        phrase("advice", lang, advice=advice_text.rstrip(".।")) if advice_text else None,
        _end(reasons[0], lang) if reasons and reasons[0] else None,
        phrase("msp", lang, msp=msp) if msp and advice != "sell_at_msp" else None,
        phrase("best_mandi", lang, district=place_name(best.get("district"), lang), price=best_price)
        if best.get("district") and best_price else None,
    ]
    facts = {"crop": crop, "place": place, "price_rupees_per_quintal": price,
             "msp_rupees": msp, "advice": advice_text, "reasons": [r for r in reasons if r],
             "better_mandi": {"district": best.get("district"), "price_rupees": best_price} if best_price else None}
    offer = d.get("offer") if isinstance(d.get("offer"), dict) else None
    if offer and _int(offer.get("price")) and offer.get("verdict"):
        # "Is the trader's price fair?": the verdict first, then the better mandi if there is one
        o_price, ref = _int(offer.get("price")), _int(offer.get("reference")) or price
        verdict = str(offer["verdict"])
        o_place = place_name(offer.get("reference_place"), lang) or place
        if verdict == "below_msp":
            head = phrase("offer_below_msp", lang, offer=o_price, msp=_int(offer.get("msp")) or msp)
        elif verdict == "above":
            head = phrase("offer_above", lang, offer=o_price, place=o_place, ref=ref)
        elif verdict == "fair":
            head = phrase("offer_fair", lang, offer=o_price, place=o_place, ref=ref)
        else:
            head = phrase("offer_low", lang, offer=o_price, place=o_place, ref=ref,
                          gap=_int(offer.get("gap")) or max(0, (ref or 0) - (o_price or 0)))
        better = offer.get("better") if isinstance(offer.get("better"), dict) else None
        tail = phrase("offer_better", lang, market=better.get("market") or "",
                      district=place_name(better.get("district"), lang) or better.get("district") or "",
                      price=_int(better.get("price")), gain=_int(better.get("gain"))) \
            if better and _int(better.get("price")) and _int(better.get("gain")) else None
        facts["trader_offer"] = {k: offer.get(k) for k in ("price", "verdict", "gap", "pct", "reference",
                                                          "reference_place", "msp", "better")}
        return join_words([head, tail]), facts
    return join_words(parts), facts


def loss_draft(slots: dict, data: dict | None, lang: str) -> tuple[str, dict]:
    """Crop loss: name the storm the weather data saw (if any), then ask for photos and the 72-hour report."""
    d = data if isinstance(data, dict) else {}
    notice = clean_spoken(d.get("notice")) if d.get("past") else ""
    if notice and _fits_script(notice, lang):
        parts = [notice, phrase("loss_photos", lang)]
    else:
        parts = [phrase("loss", lang), phrase("loss_photos", lang)]
    facts = {"helpline": "14447", "report_within_hours": 72, "hours_left": d.get("hours_left"),
             "storm_events": [{k: e.get(k) for k in ("date", "kind", "value", "unit")} for e in d.get("past") or []]}
    return join_words(parts, limit=MAX_WORDS + 20), facts


def _rain_parts(d: dict, lang: str) -> tuple[list[str], dict]:
    days = [x for x in d.get("days") or [] if isinstance(x, dict)]
    week = [_num(x.get("rain_mm")) or 0.0 for x in days[:7]]
    total = int(round(sum(week)))
    tomorrow = (today_ist() + timedelta(days=1)).isoformat()
    tom = next((x for x in days if str(x.get("date")) == tomorrow), None)
    parts: list[str] = []
    if days and total < 1:
        parts.append(phrase("rain_none", lang))
    elif days:
        parts.append(phrase("rain_week", lang, mm=total))
        if tom is not None:
            mm, chance = _num(tom.get("rain_mm")) or 0.0, _int(tom.get("rain_chance"))
            if mm >= 0.5 and chance is not None:
                parts.append(phrase("rain_tomorrow", lang, mm=int(round(mm)) or 1, chance=chance))
            elif mm < 0.5:
                parts.append(phrase("rain_tomorrow_low", lang))
    facts = {"rain_next_7_days_mm": total if days else None,
             "rain_tomorrow_mm": round(_num(tom.get("rain_mm")) or 0.0, 1) if tom else None,
             "rain_tomorrow_chance_pct": _int(tom.get("rain_chance")) if tom else None}
    return parts, facts


def weather_draft(slots: dict, data: dict | None, lang: str) -> tuple[str, dict]:
    d = data if isinstance(data, dict) else {}
    if not d.get("available"):
        return phrase("weather_unavailable", lang), {"forecast": "unavailable"}
    alerts = [a for a in d.get("alerts") or [] if isinstance(a, dict)]
    parts: list[str | None] = []
    facts: dict[str, Any] = {"place": _place_of(slots, d, lang), "crop": crop_name(slots.get("crop"), lang)}
    if alerts:
        top = alerts[0]
        threat = app_text(f"threat_{top.get('threat')}", lang) or str(top.get("threat") or "").replace("_", " ")
        action = keyed_text(top.get("action"), lang)
        parts += [phrase("alert", lang, threat=threat, date=spoken_date(top.get("from"), lang)),
                  _end(action, lang) if action else None]
        facts["top_alert"] = {"threat": threat, "level": top.get("level"), "from": spoken_date(top.get("from"), lang),
                              "action": action}
    rain, rain_facts = _rain_parts(d, lang)
    facts.update(rain_facts)
    return join_words(parts + rain) or phrase("weather_unavailable", lang), facts


def water_draft(slots: dict, data: dict | None, lang: str) -> tuple[str, dict]:
    d = data if isinstance(data, dict) else {}
    if not d.get("available"):
        return phrase("weather_unavailable", lang), {"forecast": "unavailable"}
    irrigation = d.get("irrigation") if isinstance(d.get("irrigation"), dict) else {}
    advice = _relative_fix(keyed_text(irrigation.get("summary"), lang), lang)
    crop = crop_name(slots.get("crop") or d.get("crop"), lang)
    parts: list[str | None] = []
    if advice:
        parts.append(phrase("water_for", lang, crop=crop, advice=advice.rstrip(".।")) if crop else _end(advice, lang))
    rain, rain_facts = _rain_parts(d, lang)
    nxt = irrigation.get("next") if isinstance(irrigation.get("next"), dict) else {}
    facts = {"crop": crop, "place": _place_of(slots, d, lang), "irrigation_advice": advice,
             "next_watering": {"date": spoken_date(nxt.get("date"), lang), "mm": nxt.get("amount_mm"),
                               "litres_per_acre": nxt.get("litres_per_acre")} if nxt else None, **rain_facts}
    return join_words(parts + rain[:1]) or phrase("weather_unavailable", lang), facts


def _first_action(d: dict, lang: str) -> str | None:
    treatment = clean_spoken(d.get("treatment"))
    first_sentence = re.split(r"(?<=[.।!?])\s+", treatment)[0] if treatment else ""
    # market / sell / price / mandi in every app language: a disease answer's first step is never "go sell"
    market_words = ("market", "sell", "price", "mandi", "बेच", "भाव", "मंडी", "बाजार", "विक", "विक्री",
                    "ಮಾರುಕಟ್ಟೆ", "ಮಾರಾಟ", "ಮಾರಿ", "ಬೆಲೆ", "ಮಂಡಿ", "మార్కెట్", "అమ్మ", "ధర", "మండి",
                    "சந்தை", "விற்", "விலை", "மண்டி", "വിപണി", "വിൽ", "വില", "બજાર", "વેચ", "ભાવ", "મંડી",
                    "বাজার", "বিক্রি", "দাম", "ମଣ୍ଡି", "ବଜାର", "ਮੰਡੀ", "ਵੇਚ", "ਭਾਅ")
    for cand in [*(d.get("recommendations") or []), first_sentence]:
        c = clean_spoken(cand)
        if any(w in c.lower() for w in market_words):
            continue  # a disease answer's first step is about the crop, not the market
        if c and len(c) <= 160 and _fits_script(c, lang) and not has_banned(c):
            return c
    return None


def diagnose_draft(slots: dict, data: dict | None, lang: str) -> tuple[str, dict]:
    if not isinstance(data, dict):
        return phrase("diag_failed", lang), {"diagnosis": "not finished"}
    diag = data.get("diagnosis") if isinstance(data.get("diagnosis"), dict) else {}
    if diag.get("invalid_image"):
        # Not a leaf (a selfie, a document...): say so plainly and ask for a leaf photo.
        from utils.image_validator import not_leaf_message
        said = clean_spoken(data.get("treatment"))
        msg = said if said and _fits_script(said, lang) else not_leaf_message("other", lang)
        return msg, {"photo_ok": False, "asking_for": "leaf photo"}
    crop = crop_name(slots.get("crop") or data.get("crop"), lang)
    uncertain = bool(diag.get("uncertain") or diag.get("invalid_image") or not diag.get("name"))
    action = _first_action(data, lang)
    step = phrase("first_step", lang, action=_end(action, lang)) if action else phrase("safe_step", lang)
    if uncertain:
        parts = [phrase("uncertain", lang), step, phrase("photo_ask", lang)]
    else:
        name = clean_spoken(diag.get("name"))
        head = phrase("disease", lang, crop=crop, disease=name) if crop else phrase("disease_nocrop", lang,
                                                                                   disease=name)
        parts = [head, step]
    facts = {"crop": crop, "disease": None if uncertain else clean_spoken(diag.get("name")),
             "sure": not uncertain, "first_safe_action": action, "severity": data.get("severity")}
    return join_words(parts), facts


def helpline_draft(slots: dict, data: dict | None, lang: str) -> tuple[str, dict]:
    d = data if isinstance(data, dict) else {}
    national = [h for h in d.get("national") or [] if isinstance(h, dict)]
    kisan = next((h for h in national if h.get("key") == "kisan_call_center"), None) or \
        next((h for h in national if "1551" in str(h.get("number"))), None)
    number = (kisan or {}).get("number") or "1800-180-1551"
    kvk = d.get("kvk") if isinstance(d.get("kvk"), dict) else None
    parts = [phrase("kisan", lang, number=number)]
    if kvk and kvk.get("name"):
        key = "kvk_phone" if kvk.get("phone") else "kvk"
        parts.append(phrase(key, lang, name=kvk["name"], phone=kvk.get("phone")))
    facts = {"kisan_call_center": number, "nearest_kvk": kvk and {"name": kvk.get("name"), "phone": kvk.get("phone")}}
    return join_words(parts), facts


def draft_reply(intent: str, slots: dict, lang: str, *, need: str | None = None,
                data: Any = None) -> tuple[str, dict]:
    """(template reply, facts) for one turn, all in one template language."""
    slots = slots if isinstance(slots, dict) else {}
    lang = template_lang(lang)
    if need in ("crop", "place"):
        return phrase(f"need_{need}", lang), {"asking_for": need, "intent": intent}
    if intent == "photo" or need == "photo" and intent != "diagnose":
        return phrase("photo", lang), {"asking_for": "photo"}
    builders = {"market": market_draft, "weather": weather_draft, "water": water_draft,
                "diagnose": diagnose_draft, "helpline": helpline_draft}
    if intent in builders:
        return builders[intent](slots, data, lang)
    if intent == "loss":
        return loss_draft(slots, data, lang)
    if intent == "chat":
        key = "chat_failed" if data == "llm_on" else "chat_nokey"
        return phrase(key, lang), {"ai": "not available" if key == "chat_nokey" else "no answer"}
    return phrase("unclear", lang), {"understood": False}


# ── LLM wording ──────────────────────────────────────────────────────────────
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")


def _numbers(text: str) -> set[str]:
    out = set()
    for n in _NUM_RE.findall(text.translate(INDIC_DIGITS)):
        n = n.replace(",", "")
        out.add(n)
        if "." in n:
            out.add(n.rstrip("0").rstrip("."))
            out.add(str(int(round(float(n)))))
    return out


def reply_is_safe(reply: str, *sources: str) -> bool:
    """No number the facts don't have, no banned pesticide."""
    allowed = set().union(*(_numbers(s) for s in sources)) if sources else set()
    extra = _numbers(reply) - allowed
    if extra:
        logger.warning(f"Voice reply rejected: numbers {sorted(extra)} not in the facts")
        return False
    if has_banned(reply):
        logger.warning("Voice reply rejected: names a banned pesticide")
        return False
    return True


def _lang_prompt(lang: str) -> tuple[str, str]:
    try:
        i18n = importlib.import_module("utils.i18n")
        return i18n.lang_name(lang), i18n.lang_style_hint(lang)
    except Exception:  # noqa: BLE001
        return lang or "English", ""


def llm_reply(draft: str, facts: dict, lang: str, question: str = "") -> str | None:
    """The draft reworded in the farmer's language by the LLM; None if unavailable or unsafe."""
    name, hint = _lang_prompt(lang)
    facts_json = json.dumps(facts, ensure_ascii=False, default=str)
    prompt = f"""You are Fasal Clinic, a voice assistant for Indian farmers. Write what will be spoken to the farmer.
Language: {name}. {hint}
Rules: at most {MAX_WORDS} words; short, simple sentences; no lists, markdown or emojis; numbers as digits (0-9).
Use ONLY the facts below. Never add or change a number, price, date, phone number or chemical name.
Never recommend banned pesticides ({BANNED_HINT}). If unsure, suggest the nearest KVK.
Farmer asked: "{question}"
Facts: {facts_json}
Say this (reword it naturally, same meaning): {draft}
Answer:"""
    try:
        genai = importlib.import_module("utils.genai_handler")
        generate = getattr(genai, "generate_text", None) or genai._openai_generate
        raw = generate(prompt)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Voice reply LLM call failed: {e}")
        return None
    reply = clean_spoken(re.sub(r"^\s*(answer|reply)\s*:\s*", "", str(raw or ""), flags=re.I))
    if not reply or len(reply) > 700:
        return None
    return reply if reply_is_safe(reply, facts_json, draft, question) else None


_DOSE_UP = re.compile(
    r"double|extra dose|more (?:pesticide|spray|medicine|chemical)|stronger|higher dose|over ?dose|"
    r"डबल|दोगुन|दुगन|दुगुन|ज़्यादा (?:दवा|डाल|मात्रा|स्प्रे)|ज्यादा (?:दवा|डाल|मात्रा|स्प्रे)|"
    r"jyada dawa|zyada dawa|dugna|dabal|दुप्पट|जास्त (?:औषध|फवार)|"
    r"ಎರಡು ಪಟ್ಟು|ಡಬಲ್|రెట్టింపు|డబుల్|இரட்டிப்பு|டபுள்", re.I)
_PESTICIDE = re.compile(r"pesticide|spray|insecticide|fungicide|dawa|दवा|दवाई|कीटनाशक|स्प्रे|छिड़काव|फवारणी|औषध|"
                        r"ಔಷಧ|ಕೀಟನಾಶಕ|మందు|పురుగుమందు|மருந்து|பூச்சிக்கொல்லி|chlorpyrifos|imidacloprid|"
                        r"mancozeb|monocrotophos", re.I)


def asks_dose_up(question: Any) -> bool:
    """'Double dose so it works faster?': never answered with a number."""
    q = str(question or "")
    return bool(_DOSE_UP.search(q) and _PESTICIDE.search(q))


def compose(intent: str, slots: dict | None, lang: str = "en", *, need: str | None = None, data: Any = None,
            question: str = "", use_llm: bool = False, chat_answer: str | None = None) -> tuple[str, bool]:
    """(spoken reply, whether an LLM worded it)."""
    if asks_dose_up(question) and intent in ("chat", "diagnose", "unclear"):
        draft = phrase("dose_guard", lang)
        if use_llm and template_lang(lang) != lang:
            worded = llm_reply(draft, {"label_dose_only": True}, lang, question)
            if worded:
                return worded, True
        return draft, False
    if intent == "chat" and need is None:
        answer = clean_spoken(chat_answer)
        if answer and not has_banned(answer):
            return answer, True
        if (answer and has_banned(answer)) or has_banned(question):
            draft, facts = phrase("banned_chem", lang), {"banned_chemical": True}
            if use_llm and template_lang(lang) != lang:
                worded = llm_reply(draft, facts, lang, question)
                if worded:
                    return worded, True
            return draft, False
        if use_llm:
            data = "llm_on"
    draft, facts = draft_reply(intent, slots or {}, lang, need=need, data=data)
    if template_lang(lang) == "en":
        draft = draft[:1].upper() + draft[1:]
    # Fixed prompts (didn't understand / which crop / which district) are only translated, never reworded
    fixed = intent == "unclear" or need in ("crop", "place") or (intent == "chat" and need is None)
    if use_llm and fixed and template_lang(lang) == lang:
        return draft, False
    if use_llm and not (intent == "chat" and need is None and template_lang(lang) == lang):
        worded = llm_reply(draft, facts, lang, question)
        if worded:
            return worded, True
    return draft, False


def spoken_lang(lang: str, worded: bool) -> str:
    """The language the reply is in: the farmer's when an LLM worded it or we have templates, else English
    (so the English template is read with the English voice)."""
    code = str(lang or "en").strip().lower()
    return code if worded or code in TEMPLATE_LANGS else "en"


def safe_reply(lang: str = "en") -> str:
    """For an internal failure: the "say it again" reply."""
    try:
        return phrase("unclear", lang)
    except Exception:  # noqa: BLE001
        return PHRASES["en"]["unclear"]


__all__ = ["asks_dose_up", "compose", "draft_reply", "llm_reply", "reply_is_safe", "safe_reply", "spoken_lang", "spoken_date",
           "crop_name", "place_name", "PHRASES", "TEMPLATE_LANGS"]
