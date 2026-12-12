"""
Today's mandi prices from AGMARKNET, through data.gov.in.

Dataset: "Current Daily Price of Various Commodities from Various Markets
(Mandi)", resource 9ef84268-d588-465a-a308-a864a43d0070. It holds only the
latest arrival day(s), one row per market x commodity x variety x grade:

    GET https://api.data.gov.in/resource/<id>?api-key=KEY&format=json&limit=500
        &filters[state.keyword]=Karnataka&filters[commodity.keyword]=Tomato
    -> {"total", "count", "records": [{"state", "district", "market", "commodity",
        "variety", "grade", "arrival_date": "12/12/2026",
        "min_price", "max_price", "modal_price"}]}          (Rs/quintal)

Notes from checking the live API (Dec 2026):
  * The ".keyword" filters match exactly. Plain filters[commodity] is a text
    match ("Ragi(Finger Millet)" also returns Bajra), so we use .keyword and
    still check the commodity of every row.
  * Names differ from CEDA/AGMARKNET history: paddy is "Paddy(Common)", ragi is
    "Ragi(Finger Millet)" (COMMODITY_NAMES below). Sugarcane is not traded in
    mandis and returns nothing.
  * District names are the new ones (Belagavi, Bengaluru South, ...); see
    LIVE_DISTRICT_ALIASES.
  * The default python-requests User-Agent is stalled by the gateway (read
    timeout); a custom User-Agent answers in ~0.5 s.

The key comes from the DATA_GOV_IN_API_KEY environment variable and is never
logged. Results are cached in memory and on disk (data/market/cache/live_*.json)
for 1 hour; after a network failure we don't call again for 10 minutes and use
the last saved prices (any age) if there are any. Nothing here raises.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import statistics
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "data" / "market" / "cache"

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
ENV_KEY = "DATA_GOV_IN_API_KEY"
USER_AGENT = "FasalClinic/1.0 (crop advisor for Indian farmers; caches responses, credits AGMARKNET)"
TIMEOUT = (4, 8)                 # connect, read (s)
CACHE_TTL_S = 3600
STALE_MAX_S = float("inf")       # the last saved prices are always better than no answer
RETRY_AFTER_S = 600
PAGE_LIMIT = 500
MAX_PAGES = 3
MAX_DATE_LAG_DAYS = 7            # a district's latest day must be this close to the state's
BEST_MARGIN = 0.03
MAX_MARKETS = 6

SOURCE = {"name": "AGMARKNET daily prices via data.gov.in", "url": "https://data.gov.in"}

# Our state names -> how this dataset spells them (first tried first)
STATE_NAMES: dict[str, list[str]] = {
    "chhattisgarh": ["Chattisgarh", "Chhattisgarh"],
    "kerala": ["Keralam", "Kerala"],
    "delhi": ["NCT of Delhi", "Delhi"],
    "nct of delhi": ["NCT of Delhi"],
    "jammu & kashmir": ["Jammu and Kashmir"],
    "jammu and kashmir": ["Jammu and Kashmir"],
    "orissa": ["Odisha"],
    "pondicherry": ["Puducherry", "Pondicherry"],
    "india": [""],  # all states: the national fallback
}


def state_names(state: str) -> list[str]:
    key = re.sub(r"[^a-z]", "", str(state or "").lower())
    for name, spellings in STATE_NAMES.items():
        if re.sub(r"[^a-z]", "", name) == key:
            return spellings
    return [state]


# Our crop keys -> commodity names in this dataset (first is queried; all are accepted)
COMMODITY_NAMES: dict[str, list[str]] = {
    "rice": ["Paddy(Common)", "Paddy(Dhan)(Common)"],
    "wheat": ["Wheat"],
    "maize": ["Maize"],
    "tomato": ["Tomato"],
    "potato": ["Potato"],
    "onion": ["Onion"],
    "cotton": ["Cotton"],
    "soybean": ["Soyabean"],
    "groundnut": ["Groundnut"],
    "ragi": ["Ragi(Finger Millet)", "Ragi (Finger Millet)"],
    "sugarcane": ["Sugarcane"],
}

# Our district (HQ town) -> district names the live dataset may use
LIVE_DISTRICT_ALIASES: dict[str, list[str]] = {
    "Bengaluru": ["Bengaluru Urban", "Bangalore", "Bengaluru Rural", "Bengaluru South"],
    "Mysuru": ["Mysore"], "Davangere": ["Davanagere"], "Belgaum": ["Belagavi"],
    "Hubli": ["Dharwad"], "Mangaluru": ["Dakshina Kannada", "Mangalore"], "Tumkur": ["Tumakuru"],
    "Shimoga": ["Shivamogga"], "Vijayawada": ["Krishna", "NTR"], "Tirupati": ["Chittoor"],
    "Nellore": ["Sri Potti Sriramulu Nellore", "SPSR Nellore"], "Tiruchirappalli": ["Trichy", "Tiruchirapalli"],
    "Hyderabad": ["Rangareddy", "Ranga Reddy"], "Warangal": ["Warangal Urban", "Hanumakonda"],
    "Mumbai": ["Thane", "Mumbai Suburban"], "Aurangabad": ["Chattrapati Sambhajinagar", "Chhatrapati Sambhajinagar"],
    "Allahabad": ["Prayagraj"], "Kanpur": ["Kanpur Nagar", "Kanpur Dehat"], "Jagdalpur": ["Bastar"],
    "Ambikapur": ["Surguja"], "Kanker": ["Uttar Bastar Kanker"], "Howrah": ["Haora"],
    "Durgapur": ["Paschim Bardhaman", "Barddhaman", "Burdwan"], "Siliguri": ["Darjeeling", "Darjiling", "Jalpaiguri"],
    "Bhubaneswar": ["Khordha", "Khurda"], "Rourkela": ["Sundargarh"], "Berhampur": ["Ganjam"],
    "Kochi": ["Ernakulam"], "Kozhikode": ["Calicut"], "Thiruvananthapuram": ["Trivandrum"],
    "Gurgaon": ["Gurugram"],
}

_lock = threading.Lock()
_mem: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_down_until = 0.0


def api_key() -> str:
    return (os.environ.get(ENV_KEY) or "").strip()


def enabled() -> bool:
    return bool(api_key())


def _norm(name: Any) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def _price(value: Any) -> float | None:
    """A positive finite price from a number or a string like "2,350" / "2350.00"; else None."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        f = float(str(value).replace(",", "").strip()) if isinstance(value, str) else float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


def _iso_date(value: Any) -> str | None:
    """ISO date from "dd/mm/yyyy" (the dataset), "dd-mm-yyyy" or "yyyy-mm-dd"."""
    s = str(value or "").strip()[:10]
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_records(records: Any, crop_key: str | None = None) -> list[dict[str, Any]]:
    """Clean rows: numeric prices (Rs/quintal), ISO date. Rows without a modal price or
    date, or (with crop_key) of another commodity, are dropped."""
    accept = {_norm(n) for n in COMMODITY_NAMES.get(crop_key or "", [])}
    out = []
    for r in records if isinstance(records, list) else []:
        if not isinstance(r, dict):
            continue
        modal, day = _price(r.get("modal_price")), _iso_date(r.get("arrival_date"))
        if not modal or not day:
            continue
        if accept and _norm(r.get("commodity")) not in accept:
            continue
        out.append({
            "state": str(r.get("state") or "").strip(),
            "district": str(r.get("district") or "").strip(),
            "market": re.sub(r"\s+", " ", str(r.get("market") or "")).strip(),
            "commodity": str(r.get("commodity") or "").strip(),
            "variety": str(r.get("variety") or "").strip(),
            "grade": str(r.get("grade") or "").strip(),
            "date": day,
            "min_price": _price(r.get("min_price")),
            "max_price": _price(r.get("max_price")),
            "modal_price": modal,
        })
    return out


# ── Fetching (cached) ────────────────────────────────────────────────────────
def _cache_path(crop_key: str, state: str) -> Path:
    return CACHE_DIR / f"live_{_norm(crop_key)}_{_norm(state)}.json"


def _read_disk(crop_key: str, state: str, max_age: float) -> list[dict[str, Any]] | None:
    try:
        blob = json.loads(_cache_path(crop_key, state).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if time.time() - float(blob.get("fetched_at", 0)) > max_age or not isinstance(blob.get("rows"), list):
        return None
    return blob["rows"]


def _write_disk(crop_key: str, state: str, rows: list[dict[str, Any]]) -> None:
    try:
        path = _cache_path(crop_key, state)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"fetched_at": time.time(), "rows": rows}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        logger.warning(f"Live price cache write failed: {type(e).__name__}")


def _request(key: str, state: str, commodity: str) -> list[dict[str, Any]]:
    """All records for one state + commodity. Raises on failure (the caller catches);
    error messages never include the URL, which carries the key."""
    import requests

    records: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        params = {"api-key": key, "format": "json", "limit": PAGE_LIMIT, "offset": page * PAGE_LIMIT,
                  "filters[commodity.keyword]": commodity}
        if state:
            params["filters[state.keyword]"] = state
        resp = requests.get(API_URL, params=params, timeout=TIMEOUT,
                            headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        if resp.status_code != 200:
            raise ConnectionError(f"data.gov.in HTTP {resp.status_code}")
        body = resp.json()
        batch = body.get("records") if isinstance(body, dict) else None
        if not isinstance(batch, list):
            raise ValueError("data.gov.in: unexpected response")
        records.extend(batch)
        try:
            total = int(body.get("total") or 0)
        except (TypeError, ValueError):
            total = 0
        if len(batch) < PAGE_LIMIT or len(records) >= total:
            break
    return records


def _safe_error(e: Exception, key: str) -> str:
    """Exception text with the key and any api-key query parameter removed."""
    msg = str(e)
    if key:
        msg = msg.replace(key, "***")
    msg = re.sub(r"api-key=[^&\s'\"]*", "api-key=***", msg)
    return f"{type(e).__name__}: {msg[:160]}"


def fetch_today(crop_key: str, state: str, *, offline: bool = False) -> list[dict[str, Any]]:
    """Today's rows for a crop key (CROP_COMMODITIES) in a state ("Karnataka"). [] when
    there is no key, offline, nothing traded, or the API fails without a usable cache."""
    global _down_until
    try:
        names = COMMODITY_NAMES.get(crop_key)
        key = api_key()
        if not names or not state or not key:
            return []
        ck = f"{crop_key}|{_norm(state)}"
        with _lock:
            hit = _mem.get(ck)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            return hit[1]
        disk = _read_disk(crop_key, state, CACHE_TTL_S)
        if disk is not None:
            with _lock:
                _mem[ck] = (time.time(), disk)
            return disk
        if offline or time.time() < _down_until:
            return _read_disk(crop_key, state, STALE_MAX_S) or []
        rows: list[dict[str, Any]] = []
        try:
            for sname in state_names(state):  # dataset spellings, e.g. "Chattisgarh"
                for name in names:  # an alternative name only when the first has no rows
                    rows = parse_records(_request(key, sname, name), crop_key)
                    if rows:
                        break
                if rows:
                    break
        except Exception as e:  # noqa: BLE001
            _down_until = time.time() + RETRY_AFTER_S
            logger.warning(f"Live mandi prices failed for {crop_key}/{state}: {_safe_error(e, key)}")
            return _read_disk(crop_key, state, STALE_MAX_S) or []
        if not rows:
            # Nothing reported today: keep answering with the last prices we saved (never overwrite them with nothing)
            saved = _read_disk(crop_key, state, STALE_MAX_S) or []
            with _lock:
                _mem[ck] = (time.time(), saved)
            return saved
        with _lock:
            _mem[ck] = (time.time(), rows)
        _write_disk(crop_key, state, rows)
        return rows
    except Exception as e:  # noqa: BLE001 - never raise
        logger.warning(f"Live mandi prices error: {type(e).__name__}")
        return []


def clear_cache() -> None:
    global _down_until
    with _lock:
        _mem.clear()
    _down_until = 0.0


# ── Summary ──────────────────────────────────────────────────────────────────
def district_keys(district: Any) -> set[str]:
    """Normalised names the dataset may use for one of our districts."""
    name = str(district or "").strip()
    if not name:
        return set()
    try:
        from utils.market_data import DISTRICT_ALIASES
    except ImportError:
        DISTRICT_ALIASES = {}
    names = [name, DISTRICT_ALIASES.get(name, name), *LIVE_DISTRICT_ALIASES.get(name, [])]
    return {k for k in (_norm(n) for n in names) if k}


def _in_district(row_district: str, keys: set[str]) -> bool:
    d = _norm(row_district)
    if not d or not keys:
        return False
    # exact, or a split district ("Bengaluru South" for "Bengaluru")
    return d in keys or any(len(k) >= 5 and d.startswith(k) for k in keys)


def _by_market(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One price per market: median modal over its varieties/grades on that market's latest day."""
    latest: dict[tuple[str, str], str] = {}
    for r in rows:
        k = (r["market"], r["district"])
        if r["date"] > latest.get(k, ""):
            latest[k] = r["date"]
    prices: dict[tuple[str, str], list[float]] = {}
    for r in rows:
        k = (r["market"], r["district"])
        if r["date"] == latest[k]:
            prices.setdefault(k, []).append(float(r["modal_price"]))
    return [{"market": m or None, "district": d or None, "price": int(round(statistics.median(v))), "date": latest[(m, d)]}
            for (m, d), v in prices.items()]


def _days_between(a: str, b: str) -> int:
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def summarize(rows: list[dict[str, Any]] | None, district: Any = None) -> dict[str, Any]:
    """{"current", "markets", "best"} from fetch_today rows.

    current: district price (median modal of the district's markets on their latest
    day) when the district has markets reporting within a week of the state's latest
    day, else the state price (median over the state's markets on the latest day).
    markets: up to 6 - the farmer's district first, then the state's highest.
    best: the highest market in the state if >= 3% above the reference price.
    """
    empty = {"current": None, "markets": [], "best": None}
    try:
        rows = [r for r in rows or [] if isinstance(r, dict) and _price(r.get("modal_price")) and r.get("date")]
        if not rows:
            return empty
        markets = _by_market(rows)
        state_day = max(m["date"] for m in markets)
        keys = district_keys(district)
        own = [m for m in markets if _in_district(m["district"] or "", keys)
               and _days_between(m["date"], state_day) <= MAX_DATE_LAG_DAYS]
        if own:
            day = max(m["date"] for m in own)
            own_day = [m for m in own if m["date"] == day]
            current = {"price": int(round(statistics.median(m["price"] for m in own_day))), "as_of": day,
                       "level": "district", "source": "live",
                       "market": own_day[0]["market"] if len(own_day) == 1 else None}
        else:
            day_rows = [m for m in markets if m["date"] == state_day]
            current = {"price": int(round(statistics.median(m["price"] for m in day_rows))), "as_of": state_day,
                       "level": "state", "source": "live", "market": None}

        recent = [m for m in markets if _days_between(m["date"], state_day) <= MAX_DATE_LAG_DAYS]
        own_ids = {id(m) for m in own}
        listing = sorted(own, key=lambda m: -m["price"])
        listing += sorted((m for m in recent if id(m) not in own_ids), key=lambda m: -m["price"])
        top = max(recent, key=lambda m: m["price"]) if recent else None
        best = None
        if top and top["price"] >= current["price"] * (1 + BEST_MARGIN):
            best = {"market": top["market"], "district": top["district"], "price": top["price"]}
        return {"current": current, "markets": listing[:MAX_MARKETS], "best": best}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Live price summary failed: {type(e).__name__}: {e}")
        return empty


__all__ = ["SOURCE", "STATE_NAMES", "state_names", "COMMODITY_NAMES", "LIVE_DISTRICT_ALIASES", "api_key", "enabled", "parse_records",
           "fetch_today", "summarize", "district_keys", "clear_cache"]
