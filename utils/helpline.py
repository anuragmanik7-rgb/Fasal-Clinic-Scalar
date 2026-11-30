"""
Farmer Emergency Helpline & Nearest KVK Finder
Provides instant access to government helplines and nearest advisory centers.
"""
from __future__ import annotations

import math
from typing import Any

from utils.locations import find_coords

# Government helplines. "en" is the complete list; other languages may
# translate some or all descriptions, and anything missing falls back to "en".
HELPLINES = {
    "en": {
        "kisan_call_center": {"number": "1800-180-1551", "desc": "Kisan Call Center (Free, 24x7)"},
        "crop_insurance": {"number": "1800-200-7710", "desc": "PM Fasal Bima Yojana"},
        "soil_health": {"number": "1800-180-1551", "desc": "Soil Health Card Helpline"},
        "pm_kisan": {"number": "155261", "desc": "PM-KISAN Support"},
        "water_helpline": {"number": "1800-180-2042", "desc": "Water Resource Helpline"},
    },
    "hi": {
        "kisan_call_center": {"number": "1800-180-1551", "desc": "किसान कॉल सेंटर (मुफ्त, 24x7)"},
        "crop_insurance": {"number": "1800-200-7710", "desc": "पीएम फसल बीमा योजना"},
        "soil_health": {"number": "1800-180-1551", "desc": "मृदा स्वास्थ्य कार्ड हेल्पलाइन"},
        "pm_kisan": {"number": "155261", "desc": "पीएम-किसान सहायता"},
        "water_helpline": {"number": "1800-180-2042", "desc": "जल संसाधन हेल्पलाइन"},
    },
    "hne": {
        "kisan_call_center": {"number": "1800-180-1551", "desc": "किसान कॉल सेंटर (मुफ्त, 24x7)"},
        "crop_insurance": {"number": "1800-200-7710", "desc": "पीएम फसल बीमा योजना"},
        "soil_health": {"number": "1800-180-1551", "desc": "माटी के सेहत कार्ड हेल्पलाइन"},
        "pm_kisan": {"number": "155261", "desc": "पीएम-किसान मदद"},
        "water_helpline": {"number": "1800-180-2042", "desc": "पानी (जल संसाधन) हेल्पलाइन"},
    },
    "kn": {
        "kisan_call_center": {"number": "1800-180-1551", "desc": "ಕಿಸಾನ್ ಕಾಲ್ ಸೆಂಟರ್ (ಉಚಿತ, 24x7)"},
        "crop_insurance": {"number": "1800-200-7710", "desc": "ಪಿಎಂ ಫಸಲ್ ಬೀಮಾ ಯೋಜನೆ"},
        "pm_kisan": {"number": "155261", "desc": "ಪಿಎಂ-ಕಿಸಾನ್ ಸಹಾಯ"},
    },
}

# Nearest KVK database (major ones).
# Chhattisgarh entries: every district has a KVK (most run by IGKV, Raipur).
# Their lat/lon are the district towns' (approximate), and phone is None because
# we have no verified numbers; callers should point farmers to 1800-180-1551.
KVK_CENTERS = {
    "Karnataka": [
        {"name": "KVK Davangere", "district": "Davangere", "phone": "08192-233044", "lat": 14.46, "lon": 75.92},
        {"name": "KVK Bengaluru Rural", "district": "Bengaluru", "phone": "080-23636711", "lat": 13.08, "lon": 77.57},
        {"name": "KVK Dharwad", "district": "Hubli", "phone": "0836-2447783", "lat": 15.46, "lon": 75.01},
        {"name": "KVK Mandya", "district": "Mysuru", "phone": "08232-220269", "lat": 12.52, "lon": 76.90},
    ],
    "Andhra Pradesh": [
        {"name": "KVK Guntur", "district": "Guntur", "phone": "0863-2234990", "lat": 16.31, "lon": 80.44},
        {"name": "KVK Tirupati", "district": "Tirupati", "phone": "0877-2248484", "lat": 13.63, "lon": 79.42},
    ],
    "Telangana": [
        {"name": "KVK Rangareddy", "district": "Hyderabad", "phone": "040-24015222", "lat": 17.32, "lon": 78.41},
        {"name": "KVK Warangal", "district": "Warangal", "phone": "0870-2455513", "lat": 17.97, "lon": 79.59},
    ],
    "Tamil Nadu": [
        {"name": "KVK Kancheepuram", "district": "Chennai", "phone": "044-27452371", "lat": 12.83, "lon": 79.70},
        {"name": "KVK Coimbatore", "district": "Coimbatore", "phone": "0422-6611356", "lat": 11.01, "lon": 76.97},
    ],
    "Maharashtra": [
        {"name": "KVK Pune", "district": "Pune", "phone": "020-25691217", "lat": 18.52, "lon": 73.86},
        {"name": "KVK Nagpur", "district": "Nagpur", "phone": "0712-2500279", "lat": 21.15, "lon": 79.09},
    ],
    "Punjab": [
        {"name": "KVK Ludhiana", "district": "Ludhiana", "phone": "0161-2401960", "lat": 30.90, "lon": 75.86},
    ],
    "Gujarat": [
        {"name": "KVK Ahmedabad", "district": "Ahmedabad", "phone": "079-26305065", "lat": 23.02, "lon": 72.57},
    ],
    "Uttar Pradesh": [
        {"name": "KVK Lucknow", "district": "Lucknow", "phone": "0522-2370781", "lat": 26.85, "lon": 80.95},
    ],
    "Chhattisgarh": [
        {"name": "KVK Raipur (IGKV)", "district": "Raipur", "phone": None, "lat": 21.25, "lon": 81.63},
        {"name": "KVK Durg", "district": "Durg", "phone": None, "lat": 21.19, "lon": 81.28},
        {"name": "KVK Bilaspur", "district": "Bilaspur", "phone": None, "lat": 22.08, "lon": 82.14},
        {"name": "KVK Rajnandgaon", "district": "Rajnandgaon", "phone": None, "lat": 21.10, "lon": 81.03},
        {"name": "KVK Bastar (Jagdalpur)", "district": "Jagdalpur", "phone": None, "lat": 19.07, "lon": 82.01},
        {"name": "KVK Surguja (Ambikapur)", "district": "Ambikapur", "phone": None, "lat": 23.12, "lon": 83.20},
        {"name": "KVK Korba", "district": "Korba", "phone": None, "lat": 22.36, "lon": 82.75},
        {"name": "KVK Raigarh", "district": "Raigarh", "phone": None, "lat": 21.90, "lon": 83.40},
        {"name": "KVK Dhamtari", "district": "Dhamtari", "phone": None, "lat": 20.71, "lon": 81.55},
        {"name": "KVK Mahasamund", "district": "Mahasamund", "phone": None, "lat": 21.11, "lon": 82.09},
        {"name": "KVK Janjgir-Champa", "district": "Janjgir-Champa", "phone": None, "lat": 22.01, "lon": 82.58},
        {"name": "KVK Kanker", "district": "Kanker", "phone": None, "lat": 20.27, "lon": 81.49},
    ],
}

_KVK_STATES_LOWER = {name.lower(): name for name in KVK_CENTERS}


def get_helplines(lang: str = "en") -> list[dict]:
    """Get helplines in farmer's language (English for anything not translated)."""
    localized = HELPLINES.get((lang or "").strip().lower(), {})
    lines = []
    for key, entry in HELPLINES["en"].items():
        merged = {**entry, **localized.get(key, {})}
        lines.append({"name": key, **merged})
    return lines


def _distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in km."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def _find_kvk(state: str, district: str = "") -> dict[str, Any] | None:
    """KVK in the state: exact district match, else the closest one, else the first."""
    state_key = _KVK_STATES_LOWER.get((state or "").strip().lower())
    kvks = KVK_CENTERS.get(state_key, []) if state_key else []
    if not kvks:
        return None

    wanted = (district or "").strip().lower()
    for kvk in kvks:
        if kvk["district"].lower() == wanted:
            return kvk

    coords = find_coords(district)
    if coords is not None:
        return min(kvks, key=lambda k: _distance_km(coords, (k["lat"], k["lon"])))
    return kvks[0]


def get_nearest_kvk(state: str, district: str = "") -> dict[str, Any]:
    """Find nearest KVK for farmer's location."""
    kvk = _find_kvk(state, district)
    if kvk is None:
        return {
            "found": False,
            "message": f"Contact Kisan Call Center: 1800-180-1551 for KVK in {state}",
        }
    return {"found": True, **kvk}


def get_helpline_info(state: str, district: str = "", lang: str = "en") -> dict[str, Any]:
    """
    Helplines and the nearest KVK as plain data (for the web UI / API).

    Returns:
        {
            "national": [{"key", "number", "desc"}, ...],   # desc in `lang`, else English
            "kvk": {"name", "district", "phone", "lat", "lon"} | None,  # phone may be None
        }
    """
    national = [
        {"key": h["name"], "number": h["number"], "desc": h["desc"]}
        for h in get_helplines(lang)
    ]
    kvk = _find_kvk(state, district)
    kvk_info = None
    if kvk is not None:
        kvk_info = {
            "name": kvk["name"],
            "district": kvk["district"],
            "phone": kvk.get("phone"),
            "lat": kvk["lat"],
            "lon": kvk["lon"],
        }
    return {"national": national, "kvk": kvk_info}


def format_helpline_card(state: str, district: str, lang: str = "en") -> str:
    """Generate a formatted helpline card for the farmer."""
    kvk = get_nearest_kvk(state, district)
    helplines = get_helplines(lang)

    card = "## 📞 Emergency Helplines\n\n"
    for h in helplines:
        card += f"- **{h['desc']}**: `{h['number']}`\n"

    card += "\n## 🏛️ Nearest KVK\n"
    if kvk["found"]:
        phone = kvk.get("phone") or "via Kisan Call Center 1800-180-1551"
        card += f"- **{kvk['name']}** — {phone}\n"
    else:
        card += f"- {kvk['message']}\n"

    return card


__all__ = ["get_helplines", "get_nearest_kvk", "get_helpline_info", "format_helpline_card"]
