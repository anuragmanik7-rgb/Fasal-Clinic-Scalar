"""
Farm locations — states, their districts, and district coordinates.

Coordinates are the district headquarters town (lat, lon), to two decimals.
Used for weather lookups and nearest-KVK matching.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# State -> districts (display order; the first district is the state's default).
INDIAN_LOCATIONS: dict[str, list[str]] = {
    "Karnataka": ["Bengaluru", "Mysuru", "Davangere", "Belgaum", "Hubli", "Mangaluru", "Tumkur", "Shimoga"],
    "Andhra Pradesh": ["Vijayawada", "Guntur", "Visakhapatnam", "Tirupati", "Kurnool", "Nellore"],
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Salem", "Thanjavur"],
    "Telangana": ["Hyderabad", "Warangal", "Nizamabad", "Karimnagar", "Khammam"],
    "Maharashtra": ["Mumbai", "Pune", "Nagpur", "Nashik", "Aurangabad", "Kolhapur", "Ahmednagar"],
    "Gujarat": ["Ahmedabad", "Surat", "Vadodara", "Rajkot", "Bhavnagar"],
    "Punjab": ["Ludhiana", "Amritsar", "Jalandhar", "Patiala", "Bathinda"],
    "Rajasthan": ["Jaipur", "Jodhpur", "Udaipur", "Kota", "Bikaner"],
    "Madhya Pradesh": ["Bhopal", "Indore", "Gwalior", "Jabalpur", "Ujjain"],
    "Chhattisgarh": [
        "Raipur", "Bilaspur", "Durg", "Rajnandgaon", "Korba", "Raigarh",
        "Jagdalpur", "Ambikapur", "Dhamtari", "Mahasamund", "Janjgir-Champa", "Kanker",
    ],
    "Uttar Pradesh": ["Lucknow", "Kanpur", "Varanasi", "Agra", "Allahabad"],
    "Bihar": ["Patna", "Gaya", "Bhagalpur", "Muzaffarpur"],
    "West Bengal": ["Kolkata", "Howrah", "Durgapur", "Siliguri"],
    "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela", "Berhampur"],
    "Kerala": ["Thiruvananthapuram", "Kochi", "Kozhikode", "Thrissur"],
}

# District -> (lat, lon). Every district in INDIAN_LOCATIONS has an entry.
DISTRICT_COORDS: dict[str, tuple[float, float]] = {
    # Karnataka
    "Bengaluru": (12.97, 77.59), "Mysuru": (12.30, 76.64), "Davangere": (14.46, 75.92),
    "Belgaum": (15.85, 74.50), "Hubli": (15.36, 75.12), "Mangaluru": (12.91, 74.86),
    "Tumkur": (13.34, 77.10), "Shimoga": (13.93, 75.57),
    # Andhra Pradesh
    "Vijayawada": (16.51, 80.65), "Guntur": (16.31, 80.44), "Visakhapatnam": (17.69, 83.22),
    "Tirupati": (13.63, 79.42), "Kurnool": (15.83, 78.04), "Nellore": (14.44, 79.99),
    # Tamil Nadu
    "Chennai": (13.08, 80.27), "Coimbatore": (11.02, 76.96), "Madurai": (9.93, 78.12),
    "Tiruchirappalli": (10.79, 78.70), "Salem": (11.66, 78.15), "Thanjavur": (10.79, 79.14),
    # Telangana
    "Hyderabad": (17.39, 78.49), "Warangal": (17.97, 79.59), "Nizamabad": (18.67, 78.09),
    "Karimnagar": (18.44, 79.13), "Khammam": (17.25, 80.15),
    # Maharashtra
    "Mumbai": (19.08, 72.88), "Pune": (18.52, 73.86), "Nagpur": (21.15, 79.09),
    "Nashik": (20.00, 73.79), "Aurangabad": (19.88, 75.34), "Kolhapur": (16.70, 74.24),
    "Ahmednagar": (19.09, 74.74),
    # Gujarat
    "Ahmedabad": (23.02, 72.57), "Surat": (21.17, 72.83), "Vadodara": (22.31, 73.18),
    "Rajkot": (22.30, 70.80), "Bhavnagar": (21.76, 72.15),
    # Punjab
    "Ludhiana": (30.90, 75.86), "Amritsar": (31.63, 74.87), "Jalandhar": (31.33, 75.58),
    "Patiala": (30.34, 76.39), "Bathinda": (30.21, 74.95),
    # Rajasthan
    "Jaipur": (26.91, 75.79), "Jodhpur": (26.24, 73.02), "Udaipur": (24.59, 73.71),
    "Kota": (25.21, 75.86), "Bikaner": (28.02, 73.31),
    # Madhya Pradesh
    "Bhopal": (23.26, 77.41), "Indore": (22.72, 75.86), "Gwalior": (26.22, 78.18),
    "Jabalpur": (23.18, 79.99), "Ujjain": (23.18, 75.78),
    # Chhattisgarh
    "Raipur": (21.25, 81.63), "Bilaspur": (22.08, 82.14), "Durg": (21.19, 81.28),
    "Rajnandgaon": (21.10, 81.03), "Korba": (22.36, 82.75), "Raigarh": (21.90, 83.40),
    "Jagdalpur": (19.07, 82.01), "Ambikapur": (23.12, 83.20), "Dhamtari": (20.71, 81.55),
    "Mahasamund": (21.11, 82.09), "Janjgir-Champa": (22.01, 82.58), "Kanker": (20.27, 81.49),
    # Uttar Pradesh
    "Lucknow": (26.85, 80.95), "Kanpur": (26.45, 80.33), "Varanasi": (25.32, 82.97),
    "Agra": (27.18, 78.01), "Allahabad": (25.44, 81.85),
    # Bihar
    "Patna": (25.59, 85.14), "Gaya": (24.79, 85.00), "Bhagalpur": (25.24, 86.98),
    "Muzaffarpur": (26.12, 85.39),
    # West Bengal
    "Kolkata": (22.57, 88.36), "Howrah": (22.60, 88.26), "Durgapur": (23.52, 87.31),
    "Siliguri": (26.73, 88.40),
    # Odisha
    "Bhubaneswar": (20.30, 85.82), "Cuttack": (20.46, 85.88), "Rourkela": (22.26, 84.85),
    "Berhampur": (19.31, 84.79),
    # Kerala
    "Thiruvananthapuram": (8.52, 76.94), "Kochi": (9.93, 76.27), "Kozhikode": (11.26, 75.78),
    "Thrissur": (10.53, 76.21),
}

# Shown in the app for the finale: live mandi prices are strongest here (others still answer via fallbacks)
SUPPORTED_STATES = ["Karnataka", "Chhattisgarh", "Maharashtra", "Telangana", "Andhra Pradesh", "Tamil Nadu",
                    "Madhya Pradesh", "Uttar Pradesh", "Gujarat", "Rajasthan"]
# Languages offered up front; the rest of the 11 stay in the API and come back to the app later
SHOWN_LANGUAGES = ["en", "hi", "kn", "mr", "te", "ta", "hne"]


def shown_locations() -> dict[str, list[str]]:
    return {s: INDIAN_LOCATIONS[s] for s in SUPPORTED_STATES if s in INDIAN_LOCATIONS}


# Used only when a district is unknown (kept from the classic UI's old fallback).
DEFAULT_DISTRICT = "Davangere"
DEFAULT_COORDS: tuple[float, float] = DISTRICT_COORDS[DEFAULT_DISTRICT]

_COORDS_LOWER = {name.lower(): coords for name, coords in DISTRICT_COORDS.items()}


def find_coords(district: str | None) -> tuple[float, float] | None:
    """Coordinates for a district (case-insensitive), or None if unknown."""
    return _COORDS_LOWER.get((district or "").strip().lower())


def get_coords(district: str | None) -> tuple[float, float]:
    """Coordinates for a district; unknown districts fall back to DEFAULT_COORDS."""
    coords = find_coords(district)
    if coords is None:
        logger.warning(f"No coordinates for district {district!r}; using {DEFAULT_DISTRICT}")
        return DEFAULT_COORDS
    return coords


__all__ = [
    "INDIAN_LOCATIONS",
    "DISTRICT_COORDS",
    "DEFAULT_DISTRICT",
    "DEFAULT_COORDS",
    "find_coords",
    "SUPPORTED_STATES",
    "SHOWN_LANGUAGES",
    "shown_locations",
    "get_coords",
]
