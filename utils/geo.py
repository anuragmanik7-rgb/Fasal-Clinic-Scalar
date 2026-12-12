"""Any Indian village, town or district name -> (state, district, lat, lon).

The app's built-in list (utils/locations.py) covers the main districts. When a farmer names
a place that isn't on it ("Abhanpur", "Karnal"), we ask Open-Meteo's free geocoder (no key),
keep the answer on disk, and add the place to the list for the rest of the run, so weather,
prices and follow-up questions all work for it. Never raises; None when nothing is found.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
TIMEOUT = (3, 5)
CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "geo_cache.json"
MISS_RETRY_S = 6 * 3600

# Geocoder state names -> the app's names
STATE_FIX = {"chattisgarh": "Chhattisgarh", "orissa": "Odisha", "nct of delhi": "Delhi",
             "national capital territory of delhi": "Delhi", "jammu & kashmir": "Jammu and Kashmir"}

_lock = threading.Lock()
_mem: dict[str, Any] = {}
_misses: dict[str, float] = {}
_loaded = False


def _key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        _mem.update(json.loads(CACHE_PATH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass


def _save() -> None:
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_PATH.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(_mem, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, CACHE_PATH)
    except OSError as e:
        logger.warning(f"Geo cache write failed: {type(e).__name__}")


def _supported() -> set[str]:
    try:
        from utils.locations import SUPPORTED_STATES
        return {x.lower() for x in SUPPORTED_STATES}
    except ImportError:
        return set()


def _clean_state(admin1: str) -> str:
    s = str(admin1 or "").strip()
    return STATE_FIX.get(s.lower(), s)


def _clean_district(admin2: str, name: str) -> str:
    d = re.sub(r"\s+(district|tahsil|tehsil|division)$", "", str(admin2 or "").strip(), flags=re.I)
    return d or str(name or "").strip()


def _lookup(name: str) -> dict[str, Any] | None:
    import requests

    resp = requests.get(GEOCODE_URL, params={"name": name, "count": 10, "language": "en", "countryCode": "IN",
                                             "format": "json"},
                        headers={"User-Agent": "FasalClinic/1.0"}, timeout=TIMEOUT)
    resp.raise_for_status()
    for r in resp.json().get("results") or []:
        if r.get("country_code") != "IN" or not r.get("admin1"):
            continue
        if _clean_state(r["admin1"]).lower() not in _supported():
            continue  # only the states the app covers
        return {"name": r.get("name") or name, "state": _clean_state(r["admin1"]),
                "district": _clean_district(r.get("admin2"), r.get("name")),
                "lat": round(float(r["latitude"]), 2), "lon": round(float(r["longitude"]), 2)}
    return None


def resolve(name: Any, *, offline: bool = False) -> dict[str, Any] | None:
    """{"name", "state", "district", "lat", "lon"} for a place name, or None."""
    try:
        raw = str(name or "").strip()[:60]
        k = _key(raw)
        if len(k) < 3:
            return None
        with _lock:
            _load()
            if k in _mem:
                hit = _mem[k]
                register(hit)
                return hit
            if offline or time.time() - _misses.get(k, 0) < MISS_RETRY_S:
                return None
        try:
            found = _lookup(raw)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Geocoding failed for a place name: {type(e).__name__}")
            found = None
        with _lock:
            if found is None:
                _misses[k] = time.time()
                return None
            _mem[k] = found
            _save()
        register(found)
        return found
    except Exception as e:  # noqa: BLE001 - never raise
        logger.warning(f"Geo resolve error: {type(e).__name__}")
        return None


def register(place: dict[str, Any]) -> None:
    """Add a resolved place to utils/locations.py's tables for this run (idempotent)."""
    try:
        from utils import locations as L

        state, district = place["state"], place["district"]
        known_state = next((s for s in L.INDIAN_LOCATIONS if s.lower() == state.lower()), None)
        if known_state is None:
            return
        districts = L.INDIAN_LOCATIONS[known_state]
        if not any(d.lower() == district.lower() for d in districts):
            districts.append(district)
        if L.find_coords(district) is None:
            L.DISTRICT_COORDS[district] = (place["lat"], place["lon"])
            L._COORDS_LOWER[district.lower()] = (place["lat"], place["lon"])
        place["state"] = known_state
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Geo register failed: {type(e).__name__}")


__all__ = ["resolve", "register"]
