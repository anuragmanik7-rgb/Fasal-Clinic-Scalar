"""
Mandi prices and the "sell or wait" advice (docs/MARKET_AND_LOSS.md, section 2).

Prices come from CEDA Agri Market Data (Ashoka University), built from
AGMARKNET, through the JSON API behind agmarknet.ceda.ashoka.edu.in:

    GET  /api/states                 -> [{census_state_id, census_state_name}]
    GET  /api/commodities            -> [{category_id, commodity_id, commodity_disp_name}]
    GET  /api/districts?state_id=22  -> [{census_district_id, census_district_name}]
    POST /api/prices {state_id, commodity_id, district_id, calculation_type: "m"|"d",
                      start_date, end_date[, chart_type: "map"]}
         -> {"data": [{"t", "cmdty", "state_id", "state", "p_min", "p_max", "p_modal"}]}

District level: district_id is a Census 2011 district code (0 = the whole
state). Asking for one district is very slow (the site's gateway gives a 504
after 60 s), but adding chart_type "map" returns every district of the state
in one call (well under a second), each row also carrying district_id and
district. We use that one call for district history, the district's latest
price and the best mandi.

Prices are Rs/quintal. Every response is cached on disk for 7 days
(data/market/cache/). Offline, or when CEDA is unreachable, we use stale cache
and then the snapshot (data/market/snapshot.json, built by
scripts/build_market_snapshot.py; scripts/import_market_csv.py merges official
CSV downloads into it).
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import statistics
import threading
import time
from calendar import monthrange
from datetime import date
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
MARKET_DIR = ROOT / "data" / "market"
CACHE_DIR = MARKET_DIR / "cache"
SNAPSHOT_PATH = MARKET_DIR / "snapshot.json"

CEDA_BASE = "https://agmarknet.ceda.ashoka.edu.in"
USER_AGENT = "FasalClinic/1.0 (crop advisor for Indian farmers; caches responses, credits CEDA and AGMARKNET)"
TIMEOUT = (4, 12)                # connect, read (s); a state's 9-year monthly series takes ~4 s
CACHE_TTL_S = 7 * 24 * 3600
RETRY_AFTER_S = 600              # after a network failure, don't call CEDA again for 10 minutes
HISTORY_YEARS = 9                # fetched (snapshot starts 2017)
BAND_YEARS = 8                   # used for the seasonal band and outlook
MIN_YEARS = 3                    # years needed for a month's band / a typical change
MIN_MONTHS_PER_YEAR = 6          # a year with fewer months has no reliable mean
WAIT_RISE_PCT = 6.0
BEST_MANDI_MARGIN = 0.03

CEDA_SOURCE = {"name": "CEDA Agri Market Data (Ashoka University), from AGMARKNET", "url": CEDA_BASE}
IMPORT_SOURCE = {"name": "AGMARKNET price files (data.gov.in / AIKosh), imported", "url": "https://agmarknet.gov.in"}

# Our crop keys -> CEDA commodity (ids from GET /api/commodities)
CROP_COMMODITIES: dict[str, dict[str, Any]] = {
    "rice": {"id": 2, "name": "Paddy(Dhan)(Common)"},
    "wheat": {"id": 1, "name": "Wheat"},
    "maize": {"id": 4, "name": "Maize"},
    "tomato": {"id": 78, "name": "Tomato"},
    "potato": {"id": 24, "name": "Potato"},
    "onion": {"id": 23, "name": "Onion"},
    "cotton": {"id": 15, "name": "Cotton"},
    "soybean": {"id": 13, "name": "Soyabean"},
    "groundnut": {"id": 10, "name": "Groundnut"},
    "ragi": {"id": 30, "name": "Ragi (Finger Millet)"},
    "sugarcane": {"id": 150, "name": "Sugarcane"},
}
CROP_ALIASES = {
    "paddy": "rice", "dhan": "rice", "corn": "maize", "makka": "maize", "soyabean": "soybean",
    "soya": "soybean", "fingermillet": "ragi", "mandua": "ragi", "nachni": "ragi", "kapas": "cotton",
    "peanut": "groundnut", "moongphali": "groundnut", "cornmaize": "maize", "maizemaize": "maize", "sugarcane": "sugarcane", "ganna": "sugarcane",
}

# MSP 2025-26 (Rs/quintal): kharif crops KMS 2025-26, wheat RMS 2025-26.
# Sugarcane has an FRP paid by mills, not an MSP at a procurement centre.
MSP_2025_26: dict[str, int] = {
    "rice": 2369, "maize": 2400, "ragi": 4886, "cotton": 7710,
    "soybean": 5328, "groundnut": 7263, "wheat": 2425,
}
MSP_CROPS = frozenset(MSP_2025_26)
PERISHABLE = frozenset({"tomato", "onion"})  # onion assumed fresh (uncured)

# utils/locations.py states -> Census 2011 state ids (GET /api/states)
STATE_IDS: dict[str, int] = {
    "Karnataka": 29, "Andhra Pradesh": 28, "Tamil Nadu": 33, "Telangana": 36, "Maharashtra": 27,
    "Gujarat": 24, "Punjab": 3, "Rajasthan": 8, "Madhya Pradesh": 23, "Chhattisgarh": 22,
    "Uttar Pradesh": 9, "Bihar": 10, "West Bengal": 19, "Odisha": 21, "Kerala": 32,
}
# utils/locations.py district (HQ town) -> Census 2011 district name, where they differ
DISTRICT_ALIASES: dict[str, str] = {
    "Bengaluru": "Bangalore", "Mysuru": "Mysore", "Davangere": "Davanagere", "Hubli": "Dharwad",
    "Mangaluru": "Dakshina Kannada", "Vijayawada": "Krishna", "Tirupati": "Chittoor",
    "Nellore": "Sri Potti Sriramulu Nellore", "Jagdalpur": "Bastar", "Ambikapur": "Surguja",
    "Kanker": "Uttar Bastar Kanker", "Kanpur": "Kanpur Nagar", "Howrah": "Haora",
    "Durgapur": "Barddhaman", "Siliguri": "Darjiling", "Bhubaneswar": "Khordha",
    "Rourkela": "Sundargarh", "Berhampur": "Ganjam", "Kochi": "Ernakulam",
}

_down_until = 0.0
_snapshot_lock = threading.Lock()
_snapshot: dict[str, Any] | None = None
_snapshot_mtime = -1.0


def _norm(name: Any) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def normalize_crop(crop: Any) -> str | None:
    key = _norm(crop)
    key = CROP_ALIASES.get(key, key)
    return key if key in CROP_COMMODITIES else None


def match_state(state: Any) -> str | None:
    key = _norm(state)
    if not key:
        return None
    if key == "orissa":
        key = "odisha"
    return next((s for s in STATE_IDS if _norm(s) == key), None)


def state_for_district(district: Any) -> str | None:
    try:
        from utils.locations import INDIAN_LOCATIONS
    except ImportError:
        return None
    key = _norm(district)
    return next((s for s, ds in INDIAN_LOCATIONS.items() if any(_norm(d) == key for d in ds)), None) if key else None


# ── Month helpers ────────────────────────────────────────────────────────────
def _add_months(t: str, k: int) -> str:
    y, m = int(t[:4]), int(t[5:7]) + k
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def _num(value: Any) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


def _round_pct(x: float) -> str:
    return str(int(math.floor(abs(x) + 0.5)))


# ── CEDA client (disk-cached) ────────────────────────────────────────────────
def _cache_file(path: str, payload: dict | None) -> Path:
    key = hashlib.sha1(json.dumps([path, payload], sort_keys=True).encode()).hexdigest()[:24]
    return CACHE_DIR / f"{key}.json"


def _read_cache(file: Path, max_age: float | None) -> list | None:
    try:
        blob = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if max_age is not None and time.time() - float(blob.get("fetched_at", 0)) > max_age:
        return None
    data = blob.get("data")
    return data if isinstance(data, list) else None


def _write_cache(file: Path, path: str, payload: dict | None, data: list) -> None:
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"fetched_at": time.time(), "path": path, "request": payload, "data": data},
                                  ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, file)
    except OSError as e:
        logger.warning(f"Market cache write failed: {e}")


def ceda_request(path: str, payload: dict | None = None, *, offline: bool = False) -> list | None:
    """GET (payload None) or POST JSON to CEDA. Returns the "data" list, or None.

    Fresh cache (7 days) first; then the network unless offline or CEDA failed
    in the last 10 minutes; then stale cache.
    """
    global _down_until
    file = _cache_file(path, payload)
    fresh = _read_cache(file, CACHE_TTL_S)
    if fresh is not None:
        return fresh
    if offline or time.time() < _down_until:
        return _read_cache(file, None)
    try:
        import requests

        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        url = CEDA_BASE + path
        if payload is None:
            resp = requests.get(url, headers=headers, timeout=TIMEOUT)
        else:
            resp = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT)
        if resp.status_code >= 500:
            raise ConnectionError(f"HTTP {resp.status_code}")
        resp.raise_for_status()
        body = resp.json()
        data = body.get("data") if isinstance(body, dict) else None
        if not isinstance(data, list):
            raise ValueError(f"unexpected response {str(body)[:120]}")
    except Exception as e:  # noqa: BLE001 - any failure falls back to cache/snapshot
        if getattr(e, "response", None) is None:  # network error, timeout or 5xx; not a 4xx for our request
            _down_until = time.time() + RETRY_AFTER_S
        logger.warning(f"CEDA {path} failed: {e}; using cache or snapshot")
        return _read_cache(file, None)
    _write_cache(file, path, payload, data)
    return data


def fetch_prices(state_id: int, commodity_id: int, start: str, end: str, calc: str = "m",
                 by_district: bool = False, offline: bool = False) -> list | None:
    payload: dict[str, Any] = {"state_id": state_id, "commodity_id": commodity_id, "district_id": 0,
                               "calculation_type": calc, "start_date": start, "end_date": end}
    if by_district:
        payload["chart_type"] = "map"  # one row per district per period
    return ceda_request("/api/prices", payload, offline=offline)


def monthly_series(rows: list | None, district_id: int | None = None) -> dict[str, float]:
    """{"YYYY-MM": modal} from /api/prices rows (one district's rows when district_id is given)."""
    out: dict[str, float] = {}
    for r in rows or []:
        if not isinstance(r, dict) or (district_id is not None and r.get("district_id") != district_id):
            continue
        t, v = str(r.get("t") or "")[:7], _num(r.get("p_modal"))
        if re.fullmatch(r"\d{4}-\d{2}", t) and v:
            out[t] = v
    return dict(sorted(out.items()))


def latest_daily(rows: list | None, district_id: int | None = None) -> dict[str, Any] | None:
    best = None
    for r in rows or []:
        if not isinstance(r, dict) or (district_id is not None and r.get("district_id") != district_id):
            continue
        t, v = str(r.get("t") or "")[:10], _num(r.get("p_modal"))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t) and v and (best is None or t > best["date"]):
            best = {"date": t, "modal": v}
    return best


def match_district(rows: list | None, district: Any) -> tuple[int, str] | None:
    """(census district_id, census name) for our district name, from map rows."""
    key = _norm(DISTRICT_ALIASES.get(str(district or "").strip(), district))
    if not key:
        return None
    for r in rows or []:
        if isinstance(r, dict) and _norm(r.get("district")) == key and r.get("district_id") is not None:
            return int(r["district_id"]), str(r["district"])
    return None


# ── Snapshot ─────────────────────────────────────────────────────────────────
def encode_series(series: dict[str, float]) -> dict[str, Any]:
    if not series:
        return {"start": None, "modal": []}
    months = sorted(series)
    out, t = [], months[0]
    while t <= months[-1]:
        v = series.get(t)
        out.append(int(round(v)) if v else None)
        t = _add_months(t, 1)
    return {"start": months[0], "modal": out}


def decode_series(entry: dict | None) -> dict[str, float]:
    if not isinstance(entry, dict) or not entry.get("start"):
        return {}
    start = str(entry["start"])
    return {_add_months(start, i): float(v) for i, v in enumerate(entry.get("modal") or []) if _num(v)}


def load_snapshot() -> dict[str, Any]:
    """The offline snapshot (re-read when the file changes); {} if missing."""
    global _snapshot, _snapshot_mtime
    with _snapshot_lock:
        try:
            mtime = SNAPSHOT_PATH.stat().st_mtime
        except OSError:
            return {}
        if _snapshot is None or mtime != _snapshot_mtime:
            try:
                _snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
                _snapshot_mtime = mtime
            except (OSError, ValueError) as e:
                logger.warning(f"Market snapshot unreadable: {e}")
                return {}
        return _snapshot


def _snapshot_entry(state: str, crop: str, district: str | None = None) -> dict | None:
    snap = load_snapshot()
    if district:
        entry = (((snap.get("districts") or {}).get(state) or {}).get(district) or {}).get(crop)
    else:
        entry = ((snap.get("series") or {}).get(state) or {}).get(crop)
    return entry if isinstance(entry, dict) else None


# ── Analysis (pure functions) ────────────────────────────────────────────────
def _quartiles(values: list[float]) -> tuple[float, float, float]:
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q2, q3


def seasonal_band(series: dict[str, float], years: int = BAND_YEARS) -> list[dict[str, Any]]:
    """Per calendar month: p25 / median / p75 of modal / that year's mean, over the last `years` years."""
    if not series:
        return []
    last_year = int(max(series)[:4])
    by_year: dict[int, dict[int, float]] = {}
    for t, v in series.items():
        y = int(t[:4])
        if y > last_year - years:
            by_year.setdefault(y, {})[int(t[5:7])] = v
    ratios: dict[int, list[float]] = {m: [] for m in range(1, 13)}
    for months in by_year.values():
        if len(months) < MIN_MONTHS_PER_YEAR:
            continue
        mean = sum(months.values()) / len(months)
        for m, v in months.items():
            ratios[m].append(v / mean)
    band = []
    for m in range(1, 13):
        if len(ratios[m]) >= MIN_YEARS:
            q1, q2, q3 = _quartiles(sorted(ratios[m]))
            band.append({"month": m, "p25": round(q1, 3), "median": round(q2, 3), "p75": round(q3, 3)})
    return band


def price_level(series: dict[str, float]) -> float | None:
    """Mean modal over the 12 months ending at the series' latest month (needs 6 of them)."""
    if not series:
        return None
    last = max(series)
    window = [series[t] for t in (_add_months(last, -i) for i in range(12)) if t in series]
    return sum(window) / len(window) if len(window) >= 6 else None


def outlook(series: dict[str, float], ref_month: int, years: int = BAND_YEARS) -> dict[str, Any]:
    """Typical (median over years) change from ref_month to each of the next 3 months."""
    changes = []
    if series:
        last_year = int(max(series)[:4])
        for k in (1, 2, 3):
            vals = []
            for y in range(last_year - years + 1, last_year + 1):
                a = series.get(f"{y}-{ref_month:02d}")
                b = series.get(_add_months(f"{y}-{ref_month:02d}", k))
                if a and b:
                    vals.append(b / a - 1)
            if len(vals) >= MIN_YEARS:
                month = int(_add_months(f"2000-{ref_month:02d}", k)[5:7])
                changes.append({"month": month, "months_ahead": k, "change_pct": round(statistics.median(vals) * 100, 1)})
    if not changes:
        return {"best_month": None, "typical_change_pct": None, "months_ahead": None, "changes": []}
    best = max(changes, key=lambda c: c["change_pct"])
    return {"best_month": best["month"], "typical_change_pct": best["change_pct"],
            "months_ahead": best["months_ahead"], "changes": changes}


def advise(crop: str, series: dict[str, float], current: dict[str, Any], msp: float | None) -> dict[str, Any]:
    """Band, usual price, outlook and the advice (first matching rule) for a monthly series and current price."""
    price = float(current["price"])
    ref_month = int(str(current["as_of"])[5:7])
    band = seasonal_band(series)
    level = price_level(series)
    b = next((x for x in band if x["month"] == ref_month), None)
    usual_now = round(b["median"] * level) if b and level else None
    out = outlook(series, ref_month)

    usual_reason = None
    if usual_now:
        diff = (price / usual_now - 1) * 100
        if _round_pct(diff) != "0":
            usual_reason = {"key": "reason_above_usual" if diff > 0 else "reason_below_usual",
                            "vars": {"pct": _round_pct(diff), "month": str(ref_month)}}

    def result(advice: str, reasons: list, wait_weeks: int | None = None) -> dict[str, Any]:
        return {"season_band": band, "usual_now": usual_now, "outlook": out, "advice": advice,
                "wait_weeks": wait_weeks, "reasons": [r for r in reasons if r]}

    if crop in MSP_CROPS and msp and price < msp:
        return result("sell_at_msp", [{"key": "reason_below_msp", "vars": {"msp": str(int(round(msp)))}}])
    if crop in PERISHABLE:
        return result("sell_soon", [usual_reason])

    best = out["typical_change_pct"]
    if best is not None and best >= WAIT_RISE_PCT and usual_now and price <= usual_now:
        rise = {"key": "reason_rise_ahead", "vars": {"pct": _round_pct(best), "month": str(out["best_month"])}}
        return result("wait", [rise, usual_reason], wait_weeks=round(out["months_ahead"] * 4.35))

    high = bool(b and level and price >= b["p75"] * level)
    falls = [c["change_pct"] for c in out["changes"]]
    fall_ahead = bool(falls) and max(falls) < 0 and min(falls) <= -1
    if high or fall_ahead:
        fall_reason = None
        if fall_ahead:
            worst = min(out["changes"], key=lambda c: c["change_pct"])
            fall_reason = {"key": "reason_fall_ahead", "vars": {"pct": _round_pct(worst["change_pct"]),
                                                                "month": str(worst["month"])}}
        return result("sell", [usual_reason if high else None, fall_reason])
    return result("sell", [usual_reason])


def best_mandi(map_rows: list | None, district_id: int | None, state_series: dict[str, float] | None = None
               ) -> dict[str, Any] | None:
    """District in the state with the highest modal last month, if >= 3% above the farmer's district."""
    rows = [r for r in map_rows or [] if isinstance(r, dict) and _num(r.get("p_modal")) and r.get("district")]
    if not rows:
        return None
    last = max(str(r.get("t") or "")[:7] for r in rows)
    month = [r for r in rows if str(r.get("t") or "")[:7] == last]
    own = next((_num(r["p_modal"]) for r in month if district_id is not None and r.get("district_id") == district_id), None)
    if own is None and state_series:
        own = state_series.get(last)
    others = [r for r in month if r.get("district_id") != district_id]
    if own is None or not others:
        return None
    top = max(others, key=lambda r: float(r["p_modal"]))
    if float(top["p_modal"]) < own * (1 + BEST_MANDI_MARGIN):
        return None
    return {"district": str(top["district"]), "price": int(round(float(top["p_modal"])))}


# ── Gathering ────────────────────────────────────────────────────────────────
def _window(latest_month: str) -> tuple[str, str]:
    """Daily window: the month before the latest month through the end of the latest month."""
    start = _add_months(latest_month, -1) + "-01"
    y, m = int(latest_month[:4]), int(latest_month[5:7])
    return start, f"{latest_month}-{monthrange(y, m)[1]:02d}"


def _enough(series: dict[str, float]) -> bool:
    return len(series) >= 24 and len({t[:4] for t in series}) >= MIN_YEARS + 1


def _current(latest: dict | None, series: dict[str, float], level: str, source: str) -> dict[str, Any] | None:
    if latest and latest.get("modal") and latest.get("date"):
        return {"price": int(round(float(latest["modal"]))), "as_of": str(latest["date"]), "level": level, "source": source}
    if series:  # no daily price: the latest monthly modal, dated to the month
        last = max(series)
        return {"price": int(round(series[last])), "as_of": last, "level": level, "source": source}
    return None


def _gather(crop: str, state: str, district: str | None, offline: bool, today: date) -> dict[str, Any]:
    cid, sid = CROP_COMMODITIES[crop]["id"], STATE_IDS[state]
    start, end = f"{today.year - HISTORY_YEARS}-01-01", f"{today.year}-12-31"
    got: dict[str, Any] = {"series": {}, "current": None, "best_mandi": None}

    # District level, from the per-district ("map") query
    dmap = fetch_prices(sid, cid, start, end, "m", by_district=True, offline=offline)
    did = match_district(dmap, district) if district else None
    if did:
        dseries = monthly_series(dmap, did[0])
        if _enough(dseries):
            s, e = _window(max(dseries))
            latest = latest_daily(fetch_prices(sid, cid, s, e, "d", by_district=True, offline=offline), did[0])
            if latest and latest["date"][:7] >= max(dseries):
                got["series"], got["current"] = dseries, _current(latest, dseries, "district", "ceda")

    # State level
    sseries: dict[str, float] = {}
    if not got["current"]:
        sseries = monthly_series(fetch_prices(sid, cid, start, end, "m", offline=offline))
        if sseries:
            s, e = _window(max(sseries))
            latest = latest_daily(fetch_prices(sid, cid, s, e, "d", offline=offline))
            got["series"], got["current"] = sseries, _current(latest, sseries, "state", "ceda")
    if dmap:
        got["best_mandi"] = best_mandi(dmap, did[0] if did else None, sseries or None)

    # Snapshot: when CEDA gave nothing, or when an import there is newer
    for level, name in (("district", district), ("state", None)):
        if level == "district" and not district:
            continue
        entry = _snapshot_entry(state, crop, name)
        if not entry:
            continue
        snap_series = decode_series(entry)
        if level == "district" and not _enough(snap_series):
            continue  # a few imported district months: use the state's longer history
        snap_cur = _current(entry.get("latest"), snap_series, level, str(entry.get("source") or "ceda"))
        if not snap_cur:
            continue
        have = got["current"]
        newer = have is not None and snap_cur["as_of"] > have["as_of"] and have["level"] == level
        if have is None or newer:  # an entry replaces only nothing, or older data at its own level
            got["series"] = {**(got["series"] if newer else {}), **snap_series}
            got["current"] = snap_cur
    return got


def empty_advice(crop: Any = None, state: str | None = None, district: str | None = None) -> dict[str, Any]:
    key = normalize_crop(crop)
    return {
        "crop": key or (str(crop) if crop else None),
        "commodity": CROP_COMMODITIES[key]["name"] if key else None,
        "state": state, "district": district, "unit": "quintal",
        "current": None, "msp": MSP_2025_26.get(key) if key else None,
        "history": [], "season_band": [], "usual_now": None,
        "outlook": {"best_month": None, "typical_change_pct": None, "changes": []},
        "advice": "no_data", "wait_weeks": None, "reasons": [], "best_mandi": None,
        "data_as_of": None, "sources": [CEDA_SOURCE],
        "live": False, "markets": [],
    }


def get_market_advice(crop: Any, state: Any = None, district: Any = None, *, offline: bool = False,
                      today: date | None = None) -> dict[str, Any]:
    """The market_advice block of the API contract (docs/MARKET_AND_LOSS.md section 4). Never raises.

    With DATA_GOV_IN_API_KEY set (and not offline), today's AGMARKNET prices from
    data.gov.in (utils/live_prices.py) replace the current price, markets and best
    mandi; the CEDA/snapshot history still gives the seasonal band and outlook.
    """
    district_s = str(district).strip() if district else None
    state_s = match_state(state) or state_for_district(district_s)
    advice = empty_advice(crop, state_s or (str(state).strip() if state else None), district_s)
    key = normalize_crop(crop)
    if not key or not state_s:
        return advice
    try:
        got = _gather(key, state_s, district_s, offline, today or date.today())
    except Exception as e:  # noqa: BLE001 - advice is optional; never break the pipeline
        logger.warning(f"Market data failed for {key}/{state_s}/{district_s}: {e}", exc_info=True)
        got = None
    base = _historic_advice(key, advice, got) if got else advice
    if offline:
        return base
    try:
        from utils import live_prices
        if not live_prices.enabled():
            return base
        out = _overlay_live(key, base, (got or {}).get("series") or {}, state_s, district_s, live_prices) or base
        if not (out.get("current") or {}).get("price"):
            # Never an empty answer: today's all-India mandi price when the state has none
            out = _overlay_live(key, base, {}, "India", None, live_prices, national=True) or out
        return out
    except Exception as e:  # noqa: BLE001 - live prices are optional
        logger.warning(f"Live market overlay failed for {key}/{state_s}: {type(e).__name__}: {e}")
        return base


def _overlay_live(key: str, base: dict[str, Any], series: dict[str, float], state: str, district: str | None,
                  live_prices: Any, national: bool = False) -> dict[str, Any] | None:
    """base advice with today's live prices, or None when there are none."""
    summary = live_prices.summarize(live_prices.fetch_today(key, state), district)
    current = summary.get("current")
    if not current or not current.get("price"):
        return None
    if national:
        current = {**current, "level": "national", "market": None}
        summary = {**summary, "best": None}  # a far-away state's mandi is no use to this farmer
    analysis = advise(key, series, current, base["msp"])  # empty series: no band, rule-based advice
    analysis["outlook"] = {k: analysis["outlook"][k] for k in ("best_month", "typical_change_pct", "changes")}
    best = summary.get("best")
    sources = [s for s in base["sources"] if s is not CEDA_SOURCE or series] + [live_prices.SOURCE]
    return {
        **base,
        "current": current,
        "history": base["history"] if series else [],
        **analysis,
        "best_mandi": {"district": best["district"], "price": best["price"], "market": best["market"]} if best else None,
        "data_as_of": current["as_of"],
        "sources": sources,
        "live": True,
        "markets": summary.get("markets") or [],
    }


def _historic_advice(key: str, advice: dict[str, Any], got: dict[str, Any]) -> dict[str, Any]:
    """The advice from CEDA/snapshot data alone (empty advice when there is no price)."""
    state_s, district_s = advice["state"], advice["district"]
    series, current = got["series"], got["current"]
    if not current:
        return advice
    try:
        analysis = advise(key, series, current, advice["msp"])
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Market analysis failed for {key}/{state_s}: {e}", exc_info=True)
        return advice
    history = [{"month": t, "modal": int(round(series[t]))} for t in sorted(series)[-24:]]
    analysis["outlook"] = {k: analysis["outlook"][k] for k in ("best_month", "typical_change_pct", "changes")}
    return {
        **advice,
        "current": current,
        "history": history,
        **analysis,
        "best_mandi": got["best_mandi"],
        "data_as_of": current["as_of"],
        "sources": [CEDA_SOURCE] + ([IMPORT_SOURCE] if current["source"] == "import" else []),
    }


def market_summary(advice: dict[str, Any] | None) -> dict[str, Any]:
    """{"advice", "price", "change_pct"} for the knowledge stage event."""
    advice = advice or {}
    return {"advice": advice.get("advice") or "no_data",
            "price": (advice.get("current") or {}).get("price"),
            "change_pct": (advice.get("outlook") or {}).get("typical_change_pct")}


FAIR_SHARE = 0.97          # an offer within 3% of today's price is fair
ABOVE_SHARE = 1.10         # more than 10% over today's price is "above market"
BETTER_MIN_GAIN = 50       # Rs/quintal a better mandi must beat both the offer and the reference by
KG_BELOW = 200             # offers under this may be Rs/kg


def _offer_per_quintal(offer: float, ref: float) -> tuple[float, str]:
    """(Rs/quintal, "kg"|"quintal"). Farmers often quote Rs/kg ("25 rupaye kilo"). An offer
    under Rs 200 is read as Rs/kg (x100) when that lands closer to today's price than the
    number as Rs/quintal does: Rs 20 for tomato at Rs 1700/q -> Rs 2000/q, but Rs 150 when
    tomato has crashed to Rs 300/q stays Rs 150/q."""
    # ...and only when the per-kg reading is plausible (0.5x-1.6x today's price): a "Rs 50" offer for
    # Rs 2430 paddy is a lowball per quintal, not Rs 5000/q
    if offer < KG_BELOW and 0.5 <= offer * 100 / ref <= 1.6 \
            and abs(math.log(offer * 100 / ref)) < abs(math.log(offer / ref)):
        return offer * 100, "kg"
    return offer, "quintal"


def fair_price_verdict(advice: dict[str, Any] | None, offer: float | int | None) -> dict[str, Any] | None:
    """Is a trader's offer fair against today's price (advice["current"]["price"], Rs/quintal)?

    {"price": offer in Rs/quintal, "offer_unit": "quintal"|"kg" (as the farmer said it),
     "reference": today's price, "reference_place": district or state, "as_of": its date,
     "verdict": "below_msp" (MSP crop, offer under MSP: sell at a procurement centre)
              | "above" (offer > 110% of reference) | "fair" (offer >= 97% of reference) | "low",
     "gap": reference - offer (Rs, negative when the offer is above), "pct": the same in %,
     "msp": MSP or None, "better": {market, district, price, gain} or None}
    "better" is the best mandi (or the highest listed market) when it pays at least Rs 50
    more than both the offer and the reference; gain = its price - offer.
    None when there is no reference price or no valid offer.
    """
    advice = advice or {}
    current = advice.get("current") or {}
    ref, raw = _num(current.get("price")), _num(offer)
    if not ref or not raw:
        return None
    price, unit = _offer_per_quintal(raw, ref)
    crop = normalize_crop(advice.get("crop"))
    msp = _num(advice.get("msp")) if crop in MSP_CROPS else None
    if msp and price < msp:
        verdict = "below_msp"
    elif price > ABOVE_SHARE * ref:
        verdict = "above"  # more than today's rate: a good deal if it's real ("₹10,000, right?")
    elif price >= FAIR_SHARE * ref:
        verdict = "fair"
    else:
        verdict = "low"

    candidates = []
    best = advice.get("best_mandi")
    if isinstance(best, dict) and _num(best.get("price")):
        candidates.append({"market": best.get("market"), "district": best.get("district"), "price": _num(best["price"])})
    for m in advice.get("markets") or []:
        if isinstance(m, dict) and _num(m.get("price")):
            candidates.append({"market": m.get("market"), "district": m.get("district"), "price": _num(m["price"])})
    better = None
    if candidates:
        top = max(candidates, key=lambda c: c["price"])
        if top["price"] - max(price, ref) >= BETTER_MIN_GAIN:
            better = {"market": top["market"], "district": top["district"], "price": int(round(top["price"])),
                      "gain": int(round(top["price"] - price))}

    level = current.get("level")
    place = advice.get("district") if level == "district" and advice.get("district") else advice.get("state")
    return {
        "price": int(round(price)), "offer_unit": unit,
        "reference": int(round(ref)), "reference_place": place, "as_of": current.get("as_of"),
        "verdict": verdict,
        "gap": int(round(ref - price)), "pct": int(round((ref - price) / ref * 100)),
        "msp": int(round(msp)) if msp else None,
        "better": better,
    }


__all__ = [
    "CROP_COMMODITIES", "STATE_IDS", "MSP_2025_26", "MSP_CROPS", "PERISHABLE", "SNAPSHOT_PATH", "CACHE_DIR",
    "ceda_request", "fetch_prices", "monthly_series", "latest_daily", "match_district",
    "seasonal_band", "price_level", "outlook", "advise", "best_mandi",
    "encode_series", "decode_series", "load_snapshot",
    "normalize_crop", "match_state", "get_market_advice", "empty_advice", "market_summary", "fair_price_verdict",
]
