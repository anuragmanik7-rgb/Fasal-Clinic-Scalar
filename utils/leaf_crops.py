"""Which crops' leaves the photo check can diagnose today (the trained classes with diseases),
said the same way in the app, the voice replies and WhatsApp."""
from __future__ import annotations

LEAF_CROPS = ["tomato", "potato", "maize", "wheat", "sugarcane", "ragi", "capsicum", "grape", "apple"]

LEAF_CROPS_LINE = {
    "en": "Leaf check works for: tomato, potato, maize, wheat, sugarcane, ragi, capsicum, grape and apple. More crops coming soon.",
    "hi": "पत्ती जाँच इन फसलों के लिए: टमाटर, आलू, मक्का, गेहूं, गन्ना, रागी, शिमला मिर्च, अंगूर और सेब। और फसलें जल्द आ रही हैं।",
    "hne": "पाना जाँच ए फसल मन बर: टमाटर, आलू, मक्का, गहूं, कुसियार, रागी, शिमला मिरची, अंगूर अउ सेब। अउ फसल जल्दी आवत हे।",
    "mr": "पान तपासणी या पिकांसाठी: टोमॅटो, बटाटा, मका, गहू, ऊस, नाचणी, ढोबळी मिरची, द्राक्ष आणि सफरचंद. आणखी पिके लवकरच.",
    "kn": "ಎಲೆ ಪರೀಕ್ಷೆ ಈ ಬೆಳೆಗಳಿಗೆ: ಟೊಮೆಟೊ, ಆಲೂಗಡ್ಡೆ, ಮೆಕ್ಕೆಜೋಳ, ಗೋಧಿ, ಕಬ್ಬು, ರಾಗಿ, ದಪ್ಪ ಮೆಣಸಿನಕಾಯಿ, ದ್ರಾಕ್ಷಿ ಮತ್ತು ಸೇಬು. ಇನ್ನಷ್ಟು ಬೆಳೆಗಳು ಶೀಘ್ರದಲ್ಲೇ.",
    "te": "ఆకు పరీక్ష ఈ పంటలకు: టమాటా, బంగాళదుంప, మొక్కజొన్న, గోధుమ, చెరకు, రాగి, క్యాప్సికం, ద్రాక్ష మరియు ఆపిల్. మరిన్ని పంటలు త్వరలో.",
    "ta": "இலை சோதனை இந்தப் பயிர்களுக்கு: தக்காளி, உருளைக்கிழங்கு, மக்காச்சோளம், கோதுமை, கரும்பு, கேழ்வரகு, குடைமிளகாய், திராட்சை மற்றும் ஆப்பிள். மேலும் பயிர்கள் விரைவில்.",
}


def leaf_crops_line(lang: str) -> str:
    return LEAF_CROPS_LINE.get(lang) or LEAF_CROPS_LINE["en"]


__all__ = ["LEAF_CROPS", "LEAF_CROPS_LINE", "leaf_crops_line"]
