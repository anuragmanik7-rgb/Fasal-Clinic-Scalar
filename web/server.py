"""
Fasal Clinic web backend: JSON + NDJSON streaming API for the custom frontend,
with the classic Gradio UI mounted at /classic.

Started by `python main.py` (uvicorn on 127.0.0.1:$PORT, default 8000).
Standalone: `uvicorn --factory web.server:create_app` from the project root.
See web/API.md for the endpoint contract.

The agents write files relative to the working directory, so run from the
project root (models/outputs/ is resolved against the cwd, like the agents do).
"""
from __future__ import annotations

import asyncio
import importlib
import io
import json
import logging
import math
import os
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Iterator

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

logger = logging.getLogger("agribloom.web")

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"

STAGES = ["orchestrator", "vision", "knowledge", "compliance", "output"]
PIPELINE_TIMEOUT_S = 180.0
NDJSON_TYPE = "application/x-ndjson; charset=utf-8"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
HTTP_TIMEOUT_S = 5
USER_AGENT = "FasalClinic/1.0"
DEFAULT_COORDS = (17.3850, 78.4867)  # run_pipeline's default; used only if utils.locations fails

# Files we serve from models/outputs/ (anything else is a 404); JSON only for crop-loss records
FILE_TYPES = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".pdf": "application/pdf", ".json": "application/json"}
JSON_PREFIX = "claim_"

# Labels that mean "no confident diagnosis" (includes text-only requests)
NO_DIAGNOSIS = {
    "uncertain_detection", "unknown", "error",
    "model_error", "model_not_loaded", "model_unavailable",
}

SEASON_NAMES = {"kharif": "Kharif", "rabi": "Rabi", "spring": "Zaid (Spring)"}

# Browser MediaRecorder content types -> extension OpenAI accepts (no .opus: Opus audio ships in Ogg)
AUDIO_EXTS = {
    "audio/webm": ".webm", "video/webm": ".webm", "audio/ogg": ".ogg",
    "audio/opus": ".ogg", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/wave": ".wav", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
    "audio/mpeg": ".mp3", "audio/flac": ".flac",
}
OPENAI_TRANSCRIBE_URL = "https://api.openai.com/v1/audio/transcriptions"

# Voice front door (docs/VOICE_API.md)
VOICE_DIAGNOSE_TIMEOUT_S = 30.0
VOICE_FILE_PREFIX = "voice_"
VOICE_KEEP_FILES = 200           # newest spoken replies kept in models/outputs/
VOICE_LLM_CHECK_TTL_S = 60.0
VOICE_GOTO = {"market": "market", "weather": "weather", "water": "weather", "loss": "loss",
              "helpline": "help", "photo": "check", "diagnose": "check"}
# card.type names the payload: water answers from the same weather-advice payload
VOICE_CARD_TYPES = {"market": "market", "weather": "weather", "water": "weather",
                    "diagnose": "diagnose", "helpline": "helpline", "loss": "loss"}
# Spoken when the farmer taps "start": the app is used by voice from the first second
VOICE_WELCOME = {
    "en": "Welcome to Fasal Clinic. I'm ready. Tell me what you need: a sick crop, the mandi price, rain, or crop loss.",
    "hi": "फसल क्लिनिक में आपका स्वागत है। मैं तैयार हूँ। बताइए, क्या चाहिए: फसल की बीमारी, मंडी भाव, बारिश, या फसल नुकसान।",
    "hne": "फसल क्लिनिक म तुंहर स्वागत हे। मैं तियार हंव। बतावव, का चाही: फसल के बीमारी, मंडी भाव, पानी-बादर, या फसल नुकसान।",
    "mr": "फसल क्लिनिकमध्ये आपले स्वागत आहे. मी तयार आहे. सांगा, काय हवे: पिकाचा रोग, बाजारभाव, पाऊस, की पीक नुकसान.",
    "bn": "ফসল ক্লিনিকে আপনাকে স্বাগত। আমি প্রস্তুত। বলুন, কী দরকার: ফসলের রোগ, মান্ডির দাম, বৃষ্টি, নাকি ফসলের ক্ষতি।",
    "or": "ଫସଲ କ୍ଲିନିକକୁ ସ୍ୱାଗତ। ମୁଁ ପ୍ରସ୍ତୁତ। କୁହନ୍ତୁ, କ'ଣ ଦରକାର: ଫସଲ ରୋଗ, ମଣ୍ଡି ଦର, ବର୍ଷା, ନା ଫସଲ କ୍ଷତି।",
    "pa": "ਫਸਲ ਕਲੀਨਿਕ ਵਿੱਚ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ। ਮੈਂ ਤਿਆਰ ਹਾਂ। ਦੱਸੋ, ਕੀ ਚਾਹੀਦਾ ਹੈ: ਫਸਲ ਦੀ ਬਿਮਾਰੀ, ਮੰਡੀ ਦਾ ਭਾਅ, ਮੀਂਹ, ਜਾਂ ਫਸਲ ਦਾ ਨੁਕਸਾਨ।",
    "gu": "ફસલ ક્લિનિકમાં આપનું સ્વાગત છે. હું તૈયાર છું. કહો, શું જોઈએ: પાકનો રોગ, મંડીનો ભાવ, વરસાદ, કે પાકનું નુકસાન.",
    "kn": "ಫಸಲ್ ಕ್ಲಿನಿಕ್‌ಗೆ ಸ್ವಾಗತ. ನಾನು ಸಿದ್ಧ. ಹೇಳಿ, ಏನು ಬೇಕು: ಬೆಳೆ ರೋಗ, ಮಂಡಿ ಬೆಲೆ, ಮಳೆ, ಅಥವಾ ಬೆಳೆ ನಷ್ಟ.",
    "te": "ఫసల్ క్లినిక్‌కు స్వాగతం. నేను సిద్ధంగా ఉన్నాను. చెప్పండి, ఏం కావాలి: పంట రోగం, మండి ధర, వర్షం, లేదా పంట నష్టం.",
    "ta": "ஃபசல் கிளினிக்கிற்கு வரவேற்கிறோம். நான் தயார். சொல்லுங்கள், என்ன வேண்டும்: பயிர் நோய், மண்டி விலை, மழை, அல்லது பயிர் இழப்பு.",
}

PLACEHOLDER_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fasal Clinic</title>
<style>body{font-family:system-ui,sans-serif;max-width:560px;margin:15vh auto;padding:0 16px;
color:#14532d;background:#f7fdf9}a{color:#166534;font-weight:600}</style></head>
<body><h1>Fasal Clinic</h1>
<p>The new interface isn't built yet (expected at <code>web/static/index.html</code>).</p>
<p><a href="/classic/">Open the classic Fasal Clinic UI &rarr;</a></p>
</body></html>"""


# ── JSON helpers ─────────────────────────────────────────────────────────────
def jsonable(obj: Any) -> Any:
    """Recursively convert to JSON-safe values (numpy -> python, NaN -> None)."""
    if obj is None or isinstance(obj, (bool, str, int)):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Path):
        return str(obj)
    try:
        import numpy as np

        if isinstance(obj, np.generic):
            return jsonable(obj.item())
        if isinstance(obj, np.ndarray):
            return jsonable(obj.tolist())
    except ImportError:
        pass
    return str(obj)


def _ndjson(obj: dict[str, Any]) -> bytes:
    return (json.dumps(jsonable(obj), ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def _d(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _num(value: Any, ndigits: int | None = None) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return round(f, ndigits) if ndigits is not None else f


def _text(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


# ── Result mapping ───────────────────────────────────────────────────────────
def outputs_dir() -> Path:
    """Where the output agent writes audio/PDF (cwd-relative, like the agents)."""
    return Path("models/outputs").resolve()


def _disease_name(label: str, lang: str) -> str:
    try:
        from agents.output_agent import _get_disease_name

        name = _get_disease_name(label, lang)
    except Exception:
        name = label.replace("_", " ").title()
    return " ".join(str(name).split())


def _health(label: str, confidence: float) -> dict[str, float | None]:
    try:
        from agents.output_agent import _calculate_health_trajectory

        before, after = _calculate_health_trajectory(label, confidence)
        return {"before": _num(before, 1), "after": _num(after, 1)}
    except Exception as e:
        logger.warning(f"Health trajectory unavailable: {e}")
        return {"before": None, "after": None}


def _diagnosis(state: dict[str, Any]) -> dict[str, Any]:
    pred = _d(state.get("disease_prediction"))
    lang = state.get("lang") or state.get("user_language") or "en"
    label = str(pred.get("label") or "unknown")
    top3 = []
    for item in pred.get("top3") or []:
        if isinstance(item, dict) and item.get("label") is not None:
            top_label = str(item["label"])
            top3.append({
                "label": top_label,
                "name": _disease_name(top_label, lang),
                "confidence": _num(item.get("confidence"), 4),
            })
    return {
        "label": label,
        "name": _disease_name(label, lang),
        "confidence": _num(pred.get("confidence"), 4) or 0.0,
        "source": _text(pred.get("source")),
        "uncertain": label in NO_DIAGNOSIS,
        "invalid_image": label == "invalid_image",
        "top3": top3,
    }


def _violation(v: Any) -> dict[str, Any]:
    if not isinstance(v, dict):
        return {"name": str(v), "status": None, "reason": None}
    status = _text(v.get("status"))
    parts = []
    if status == "BANNED":
        ban_date = _text(v.get("ban_date"))
        parts.append(f"Banned since {ban_date}" if ban_date and ban_date != "unknown" else "Banned")
    elif status == "RESTRICTED":
        restriction = _text(v.get("restriction"))
        parts.append(f"Restricted: {restriction}" if restriction else "Restricted")
    elif status:
        parts.append(status.title())
    if _text(v.get("regulation")):
        parts.append(f"({v['regulation']})")
    return {
        "name": _text(v.get("chemical")) or _text(v.get("name")),
        "status": status,
        "reason": " ".join(parts) or None,
    }


def _compliance(state: dict[str, Any]) -> dict[str, Any]:
    c = _d(state.get("compliance"))
    alternatives = []
    for chem, items in _d(c.get("safe_alternatives")).items():
        for alt in items or []:
            alt = alt if isinstance(alt, dict) else {"name": str(alt)}
            alternatives.append({
                "for": chem,
                "name": _text(alt.get("name")),
                "type": _text(alt.get("type")),
                "dosage": _text(alt.get("dosage")),
                "source": _text(alt.get("source")),
            })
    return {
        "allowed": bool(c.get("allowed", True)),
        "risk_level": _text(c.get("risk_level")),
        "violations": [_violation(v) for v in c.get("violations") or []],
        "disclaimers": [str(x) for x in c.get("disclaimers") or []],
        "alternatives": alternatives,
    }


def _file_url(path: Any) -> str | None:
    if not path:
        return None
    try:
        p = Path(str(path)).resolve()
    except (OSError, ValueError):
        return None
    if p.parent != outputs_dir() or not p.is_file():
        return None
    return f"/files/{p.name}"


def _market_advice(state: dict[str, Any], crop: str | None) -> dict[str, Any] | None:
    """knowledge.market_advice when it is for the crop the result reports (else null)."""
    advice = _d(_d(state.get("knowledge")).get("market_advice"))
    if not advice or not crop or str(advice.get("crop") or "").lower() != crop.lower():
        return None
    return advice


def _weather_advice(state: dict[str, Any], crop: str | None) -> dict[str, Any] | None:
    """knowledge.weather_advice when it is for the crop the result reports (else null)."""
    advice = _d(_d(state.get("knowledge")).get("weather_advice"))
    if not advice or not crop:
        return None
    try:
        key = importlib.import_module("utils.weather_risk").normalize_crop(crop)
    except (ImportError, AttributeError):
        key = crop.lower()
    return advice if str(advice.get("crop") or "") == str(key) else None


def _alert_counts(advice: dict[str, Any] | None) -> dict[str, int]:
    alerts = _d(advice).get("alerts") or []
    return {level: sum(1 for a in alerts if isinstance(a, dict) and a.get("level") == level)
            for level in ("high", "medium")}


def _loss_record(state: dict[str, Any]) -> dict[str, Any] | None:
    record = state.get("loss_record")
    if not isinstance(record, dict):
        return None
    files = _d(record.get("files"))
    out = {k: v for k, v in record.items() if k != "files"}
    out["evidence_pdf_url"] = _file_url(files.get("pdf"))
    out["cropic_json_url"] = _file_url(files.get("json"))
    loc = _d(record.get("location"))
    out["intimation"] = importlib.import_module("utils.claim_intimation").build(
        lang=str(state.get("lang") or "en"), crop=record.get("crop"),
        cause=_d(record.get("cause")).get("type"),
        loss_at=_d(record.get("photo")).get("taken_at") or record.get("created_at"),
        state=record.get("state"), district=record.get("district"),
        lat=loc.get("lat"), lon=loc.get("lon"), record_id=record.get("record_id"))
    return out


def _result_crop(state: dict[str, Any], diagnosis: dict[str, Any]) -> str | None:
    real = not diagnosis["uncertain"] and not diagnosis["invalid_image"]
    crop = _text(state.get("crop_type")) if real else None
    if crop in (None, "unknown"):
        crop = _text(state.get("detected_crop"))  # crop named in the farmer's text
    return crop


def build_result(state: dict[str, Any], *, elapsed: float, has_image: bool) -> dict[str, Any]:
    """Map the final pipeline state to the clean, JSON-safe result schema."""
    diagnosis = _diagnosis(state)
    knowledge = _d(state.get("knowledge"))
    weather = _d(knowledge.get("weather"))
    market = _d(knowledge.get("market"))
    agronomy = _d(knowledge.get("agronomy"))

    # Without a real diagnosis the agents report severity "unknown"/"varies", a
    # crop_type derived from the label ("uncertain"), and a market price for a
    # default crop; output_agent hides those too, so they map to null here.
    real = not diagnosis["uncertain"] and not diagnosis["invalid_image"]
    severity = _text(agronomy.get("severity")) if real else None
    if severity == "unknown":
        severity = None
    yield_loss = _text(agronomy.get("yield_loss_range")) if severity else None

    crop = _result_crop(state, diagnosis)
    if not real:
        market = {}

    result = {
        "status": _text(state.get("status")),
        "lang": state.get("lang") or state.get("user_language") or "en",
        "elapsed": round(elapsed, 2),
        "has_image": has_image,
        "diagnosis": diagnosis,
        "crop": crop,
        "severity": severity,
        "yield_loss": yield_loss,
        "treatment": _text(state.get("treatment")),
        "recommendations": [str(r) for r in state.get("recommendations") or []],
        "compliance": _compliance(state),
        "weather": {
            "temp_c": _num(weather.get("temp_c"), 1),
            "rain_mm": _num(weather.get("rain_mm"), 1),
            "humidity": _num(weather.get("humidity")),
            "wind_speed": _num(weather.get("wind_speed"), 1),
            "desc": _text(weather.get("weather_desc")),
            "source": _text(weather.get("source")),
        } if weather else None,
        "market": {
            "crop": _text(market.get("crop")),
            "modal_price": _num(market.get("modal_price")),
            "msp": _num(market.get("msp")),
            "mandi": _text(market.get("mandi")),
            "distance_km": _num(market.get("distance_km"), 1),
            "trend": _text(market.get("price_trend")),
        } if market else None,
        "health": _health(diagnosis["label"], diagnosis["confidence"]),
        "final_response": _text(state.get("final_response")),
        "audio_url": _file_url(state.get("voice_output_path")),
        "pdf_url": _file_url(state.get("audit_pdf_path")),
        "market_advice": _market_advice(state, crop),
        "weather_advice": _weather_advice(state, crop),
        "loss_record": _loss_record(state),
    }
    return jsonable(result)


def stage_data(node: str, state: dict[str, Any]) -> dict[str, Any]:
    """Small per-node summary carried by each stage "done" event."""
    if node == "orchestrator":
        return jsonable({
            "route": _text(state.get("route")),
            "lang": _text(state.get("lang")),
            "intent": _text(state.get("detected_intent")),
            "crop": _text(state.get("detected_crop")),
        })
    if node == "vision":
        d = _diagnosis(state)
        return {k: d[k] for k in ("label", "name", "confidence", "source", "uncertain", "invalid_image")}
    if node == "knowledge":
        w = _d(_d(state.get("knowledge")).get("weather"))
        crop = _result_crop(state, _diagnosis(state))
        advice = _d(_market_advice(state, crop))
        market = {"advice": _text(advice.get("advice")) or "no_data",
                  "price": _num(_d(advice.get("current")).get("price")),
                  "change_pct": _num(_d(advice.get("outlook")).get("typical_change_pct"), 1)}
        return jsonable({"temp_c": _num(w.get("temp_c"), 1), "rain_mm": _num(w.get("rain_mm"), 1),
                         "market": market, "alerts": _alert_counts(_weather_advice(state, crop))})
    if node == "compliance":
        c = state.get("compliance")
        if not isinstance(c, dict):
            return {"allowed": None, "violations": 0, "risk_level": None}
        return {
            "allowed": bool(c.get("allowed", True)),
            "violations": len(c.get("violations") or []),
            "risk_level": _text(c.get("risk_level")),
        }
    return {}


# ── Season (crop calendar) ───────────────────────────────────────────────────
def current_season_key(month: int | None = None) -> str:
    """Kharif Jun-Sep, Rabi Oct-Feb, Zaid/spring Mar-May.

    Computed here because utils.crop_calendar.get_current_season() returns
    "spring" for October-December.
    """
    m = month or datetime.now().month
    if 6 <= m <= 9:
        return "kharif"
    if m >= 10 or m <= 2:
        return "rabi"
    return "spring"


def season_info(month: int | None = None) -> dict[str, Any]:
    from utils.crop_calendar import CROP_CALENDAR

    key = current_season_key(month)
    crops = []
    for crop, seasons in CROP_CALENDAR.items():
        info = _d(_d(seasons).get(key))
        if info:
            entry = {"crop": crop, "sowing": info.get("sowing"), "watch": list(info.get("diseases_peak") or [])}
            if info.get("harvesting"):
                entry["harvest"] = info["harvesting"]
            crops.append(entry)
    return {"name": SEASON_NAMES.get(key, key.title()), "key": key, "crops": crops}


# ── Location helpers ─────────────────────────────────────────────────────────
def _coords_for(district: str) -> tuple[float, float]:
    """utils.locations.get_coords (it has its own default district); run_pipeline's default if that fails."""
    try:
        coords = importlib.import_module("utils.locations").get_coords(district)
        lat, lon = float(coords[0]), float(coords[1])
        return (lat, lon) if math.isfinite(lat) and math.isfinite(lon) else DEFAULT_COORDS
    except Exception as e:
        logger.warning(f"No coordinates for district {district!r}: {e}")
        return DEFAULT_COORDS


def _http_get_json(url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    import requests

    resp = requests.get(
        url, params=params, timeout=HTTP_TIMEOUT_S,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, dict) else {}


def _match_location(state: str, district: str) -> tuple[str | None, str | None]:
    """Same matching as ui/app.py detect_location_from_coords."""
    locations = importlib.import_module("utils.locations").INDIAN_LOCATIONS
    state_l, district_l = state.strip().lower(), district.strip().lower()
    if not state_l:
        return None, None
    matched_state = next(
        (s for s in locations if s.lower() in state_l or state_l in s.lower()), None
    )
    if not matched_state:
        return None, None
    districts = list(locations[matched_state])
    matched_district = districts[0] if districts else None
    if district_l:
        for d in districts:
            if d.lower() in district_l or district_l in d.lower():
                matched_district = d
                break
    return matched_state, matched_district


def _parse_coord(value: str) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _device_location(lat: str, lon: str, accuracy: str) -> dict[str, float] | None:
    """Device GPS from the form ("Add my location"), or None if absent/invalid."""
    lat_f, lon_f = _parse_coord(lat), _parse_coord(lon)
    if lat_f is None or lon_f is None or abs(lat_f) > 90 or abs(lon_f) > 180 or (lat_f == 0 and lon_f == 0):
        return None
    loc = {"lat": lat_f, "lon": lon_f}
    acc = _parse_coord(accuracy)
    if acc is not None and acc >= 0:
        loc["accuracy"] = acc
    return loc


# ── Diagnose stream ──────────────────────────────────────────────────────────
async def _diagnose_events(
    stream_fn: Callable[..., Iterator[tuple[str, dict[str, Any]]]],
    kwargs: dict[str, Any],
    has_image: bool,
    timeout: float,
) -> AsyncIterator[bytes]:
    """Run the blocking LangGraph stream in a thread; yield NDJSON lines."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    cancelled = threading.Event()
    t0 = time.monotonic()

    def put(item: tuple) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # event loop closed (client gone / shutdown)
            pass

    def worker() -> None:
        try:
            for node, state in stream_fn(**kwargs):
                if cancelled.is_set():
                    return
                put(("node", node, state))
            put(("end", None, None))
        except Exception as e:  # noqa: BLE001 - reported to the client
            logger.error(f"Diagnose pipeline failed: {e}", exc_info=True)
            put(("error", None, e))

    yield _ndjson({"type": "start", "stages": STAGES, "has_image": has_image})
    threading.Thread(target=worker, name="agribloom-diagnose", daemon=True).start()

    final_state: dict[str, Any] | None = None
    try:
        while True:
            remaining = timeout - (time.monotonic() - t0)
            try:
                if remaining <= 0:
                    raise asyncio.TimeoutError
                kind, node, payload = await asyncio.wait_for(queue.get(), timeout=remaining)
            except asyncio.TimeoutError:
                cancelled.set()
                logger.error(f"Diagnose pipeline timed out after {timeout:.0f}s")
                yield _ndjson({
                    "type": "error", "code": "timeout",
                    "message": f"Analysis took longer than {timeout:.0f} seconds. Please try again.",
                })
                return

            t = round(time.monotonic() - t0, 2)
            if kind == "node":
                final_state = payload if isinstance(payload, dict) else final_state
                if node in STAGES and isinstance(payload, dict):
                    try:
                        data = stage_data(node, payload)
                    except Exception as e:  # never let a summary break the stream
                        logger.warning(f"stage_data({node}) failed: {e}")
                        data = {}
                    yield _ndjson({"type": "stage", "stage": node, "state": "done", "t": t, "data": data})
                    if node == "orchestrator" and str(payload.get("route") or "").startswith("knowledge"):
                        yield _ndjson({"type": "stage", "stage": "vision", "state": "skipped", "t": t})
            elif kind == "error":
                yield _ndjson({"type": "error", "code": "failed", "message": str(payload)[:500] or "Pipeline failed"})
                return
            else:  # end
                if final_state is None:
                    yield _ndjson({"type": "error", "code": "failed", "message": "Pipeline produced no output"})
                    return
                try:
                    data = build_result(final_state, elapsed=time.monotonic() - t0, has_image=has_image)
                except Exception as e:
                    logger.error(f"Result mapping failed: {e}", exc_info=True)
                    yield _ndjson({"type": "error", "code": "failed", "message": f"Result mapping failed: {e}"})
                    return
                yield _ndjson({"type": "result", "data": data})
                return
    finally:
        cancelled.set()


def _single_error_stream(code: str, message: str, has_image: bool) -> StreamingResponse:
    lines = [
        _ndjson({"type": "start", "stages": STAGES, "has_image": has_image}),
        _ndjson({"type": "error", "code": code, "message": message}),
    ]
    return StreamingResponse(iter(lines), media_type=NDJSON_TYPE)


# ── Background warm-up ───────────────────────────────────────────────────────
def _warm_vision_engine() -> None:
    start = time.time()
    try:
        from agents.vision_agent import _resolve_and_load_engine

        engine = _resolve_and_load_engine()
        logger.info(
            f"Vision engine warm-up finished in {time.time() - start:.1f}s "
            f"({type(engine).__name__ if engine is not None else 'no engine'})"
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Vision engine warm-up failed: {e}")


# ── Voice (docs/VOICE_API.md) ────────────────────────────────────────────────
def _genai_module() -> Any | None:
    try:
        return importlib.import_module("utils.genai_handler")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"GenAI unavailable: {e}")
        return None


_llm_check: dict[str, Any] = {}


def _llm_available(genai: Any | None) -> bool:
    """is_genai_available(), remembered for a minute: without keys it probes Ollama on localhost,
    which takes seconds on Windows when nothing is listening."""
    check = getattr(genai, "is_genai_available", None)
    if check is None:
        return False
    now = time.monotonic()
    if _llm_check.get("fn") is check and now < _llm_check.get("until", 0.0):
        return _llm_check["value"]
    try:
        value = bool(check())
    except Exception as e:  # noqa: BLE001
        logger.warning(f"GenAI availability check failed: {e}")
        value = False
    _llm_check.update(fn=check, value=value, until=now + VOICE_LLM_CHECK_TTL_S)
    return value


_FALLBACK_STATE: dict[str, Any] = {}


def _tts_save(text: str, tts_lang: str, path: Path, slow: bool = False) -> None:
    from gtts import gTTS

    gTTS(text=text, lang=tts_lang, slow=slow).save(str(path))


OPENAI_SPEECH_URL = "https://api.openai.com/v1/audio/speech"


def _openai_tts_save(text: str, path: Path, slow: bool = False) -> None:
    """Second voice: OpenAI speech when gTTS fails (rate limit, network) or has no voice for the language."""
    import requests

    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("no OpenAI key")
    body = {"model": os.getenv("OPENAI_TTS_MODEL", "").strip() or "gpt-4o-mini-tts", "voice": "alloy",
            "input": text[:1500], "response_format": "mp3",
            "instructions": "Speak warmly and clearly, like a village agriculture officer."
                            + (" Speak slowly." if slow else "")}
    resp = requests.post(OPENAI_SPEECH_URL, json=body, timeout=30,
                         headers={"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT})
    if resp.status_code != 200 or not resp.content:
        raise RuntimeError(f"OpenAI speech HTTP {resp.status_code}")
    path.write_bytes(resp.content)


def _prune_voice_files(out: Path, keep: int = VOICE_KEEP_FILES) -> None:
    try:
        files = sorted(out.glob(f"{VOICE_FILE_PREFIX}*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            old.unlink(missing_ok=True)
    except OSError as e:
        logger.warning(f"Voice file cleanup failed: {e}")


def _voice_audio(text: str, lang: str, slow: bool = False) -> str | None:
    """gTTS of the reply as models/outputs/voice_<id>.mp3 -> "/files/<name>"; None if TTS fails.
    Same voices as the output agent (utils.i18n "tts": Chhattisgarhi reads with Hindi, Odia has none)."""
    if not text:
        return None
    try:
        tts_lang = importlib.import_module("utils.i18n").get_language(lang).get("tts")
    except Exception:  # noqa: BLE001
        tts_lang = "hi" if lang == "hne" else (lang or "en")
    out = outputs_dir()
    path = out / f"{VOICE_FILE_PREFIX}{uuid.uuid4().hex[:16]}.mp3"
    out.mkdir(parents=True, exist_ok=True)
    eleven = importlib.import_module("utils.elevenlabs_tts")
    engines = ([("elevenlabs", lambda: eleven.save(text, lang, path, slow))] if eleven.available(lang) else []) + \
        ([("gtts", lambda: _tts_save(text, tts_lang, path, slow=True) if slow else _tts_save(text, tts_lang, path))] if tts_lang else []) + \
        [("openai", lambda: _openai_tts_save(text, path, slow))]
    for name, speak in engines:  # ElevenLabs -> gTTS -> OpenAI speech -> text only (the app still shows the words)
        try:
            speak()
            if not path.is_file() or path.stat().st_size == 0:
                raise RuntimeError("no audio written")
            _FALLBACK_STATE["tts_last"] = name
            break
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Voice TTS {name} failed ({tts_lang or lang}): {e}")
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
    else:
        _FALLBACK_STATE["tts_last"] = "text_only"
        return None
    _prune_voice_files(out)
    return f"/files/{path.name}"


def _collect_diagnosis(
    stream_fn: Callable[..., Iterator[tuple[str, dict[str, Any]]]],
    kwargs: dict[str, Any],
    timeout: float,
    has_image: bool = False,
) -> dict[str, Any] | None:
    """Run the pipeline to the end in a thread (same stream as /api/diagnose); the final result
    data, or None on failure or after `timeout` seconds."""
    box: dict[str, Any] = {}
    cancelled = threading.Event()
    t0 = time.monotonic()

    def worker() -> None:
        try:
            for _node, state in stream_fn(**kwargs):
                if cancelled.is_set():
                    return
                if isinstance(state, dict):
                    box["state"] = state
            box["done"] = True
        except Exception as e:  # noqa: BLE001
            logger.error(f"Voice diagnose pipeline failed: {e}", exc_info=True)

    thread = threading.Thread(target=worker, name="agribloom-voice-diagnose", daemon=True)
    thread.start()
    thread.join(timeout)
    cancelled.set()
    if not box.get("done") or "state" not in box:
        if thread.is_alive():
            logger.error(f"Voice diagnose timed out after {timeout:.0f}s")
        return None
    return build_result(box["state"], elapsed=time.monotonic() - t0, has_image=has_image)


_REPEAT_RE = re.compile(
    r"\brepeat\b|say (?:it|that) again|again,? slowly|slowly|didn'?t (?:understand|get)|"
    r"फिर से (?:बोल|बता|सुना)|दोबारा (?:बोल|बता|सुना)|धीरे (?:बोल|बता)|समझ नहीं आया|समझ नही आया|"
    r"phir se bol|dobara bol|dheere bol|samajh nahi aaya|फेर से बोल|धीरे-धीरे|"
    r"पुन्हा सांग|हळू सांग|समजले नाही|ಮತ್ತೆ ಹೇಳಿ|ನಿಧಾನವಾಗಿ|ಅರ್ಥ ಆಗಲಿಲ್ಲ|మళ్ళీ చెప్ప|నెమ్మదిగా|అర్థం కాలేదు|"
    r"மீண்டும் சொல்|மெதுவாக|புரியவில்லை", re.I)


def _last_assistant(history: Any) -> str | None:
    for m in reversed(history if isinstance(history, list) else []):
        if isinstance(m, dict) and str(m.get("role") or "") in ("assistant", "app", "bot") and _text(m.get("content")):
            return str(m["content"])[:1500]
    return None


# helplines a /call/<number> link may open (WhatsApp tap-to-call); nothing else
CALLABLE = {
    "14416": "Tele-MANAS (मानसिक स्वास्थ्य, मुफ़्त, 24x7)",
    "18008914416": "Tele-MANAS (मुफ़्त, 24x7)",
    "18001801551": "Kisan Call Centre · किसान कॉल सेंटर",
    "14447": "PMFBY फसल बीमा · Crop insurance",
    "112": "Emergency · आपातकाल",
}


def _voice_history(history: Any) -> list[dict[str, str]]:
    """Contract history ({role: farmer|assistant, content}) -> follow-up messages."""
    out = []
    for m in history if isinstance(history, list) else []:
        if isinstance(m, dict) and _text(m.get("content")):
            role = "user" if str(m.get("role") or "farmer") in ("farmer", "user") else "assistant"
            out.append({"role": role, "content": str(m["content"])[:500]})
    return out[-6:]


def _voice_card(intent: str, slots: dict[str, Any], lang: str,
                stream_fn: Callable[..., Iterator[tuple[str, dict[str, Any]]]], timeout: float,
                question: str) -> dict[str, Any] | None:
    """Run the feature the intent asks for, with the same functions its endpoint calls; its payload."""
    crop, state, district = slots.get("crop"), slots.get("state"), slots.get("district")
    if intent == "market":
        md = importlib.import_module("utils.market_data")
        advice = md.get_market_advice(crop or "", state or "", district or "", offline=False)
        offer = slots.get("offer_price")
        verdict_fn = getattr(md, "fair_price_verdict", None)
        if offer and verdict_fn and isinstance(advice, dict):
            try:
                verdict = verdict_fn(advice, offer)
            except Exception as e:  # noqa: BLE001 - the plain price answer still works
                logger.warning(f"Fair-price check failed: {e}")
                verdict = None
            if verdict:
                advice = {**advice, "offer": verdict}
        return advice
    if intent in ("weather", "water"):
        return importlib.import_module("utils.weather_risk").get_weather_advice(
            crop or None, state or None, district or None, lat=None, lon=None, soil=None, stage=None,
            offline=False)
    if intent == "helpline":
        return importlib.import_module("utils.helpline").get_helpline_info(
            state or "", district=district or "", lang=lang)
    if intent == "loss":
        # What the weather data saw in the farmer's district: hail, storm, very heavy rain
        tl = importlib.import_module("utils.voice_replies").template_lang(lang)
        res = importlib.import_module("utils.storm_check").check(state, district, tl)
        # the message to read out on 14447 or send the insurer, everything known filled in
        top = (res.get("past") or [None])[0] if isinstance(res, dict) else None
        lat, lon = _coords_for(district or "")
        if isinstance(res, dict):
            ci = importlib.import_module("utils.claim_intimation")
            res["intimation"] = ci.build(
                lang=lang, crop=crop, cause=(top or {}).get("kind") or ci.cause_from_words(question) or "weather",
                loss_at=(top or {}).get("date"), state=state, district=district,
                lat=lat if district else None, lon=lon if district else None)
        return res
    if intent == "diagnose":
        lat, lon = _coords_for(district or "")
        # The crop may come from an earlier turn: name it so the pipeline's text routing sees it
        text = question if not crop or crop in question.lower() else f"{question} ({crop})"
        kwargs = {
            "image": None, "image_path": "", "user_text": text, "user_language": lang, "lang": lang,
            "offline": False, "lat": float(lat), "lon": float(lon), "image_bytes": None,
            "state_name": state or "", "district": district or "", "device_location": None,
        }
        return _collect_diagnosis(stream_fn, kwargs, timeout)
    return None


def voice_turn(
    body: dict[str, Any],
    stream_fn: Callable[..., Iterator[tuple[str, dict[str, Any]]]],
    timeout: float = VOICE_DIAGNOSE_TIMEOUT_S,
) -> dict[str, Any]:
    """One spoken question -> the /api/voice response (blocking; run it in a thread)."""
    vi = importlib.import_module("utils.voice_intent")
    vr = importlib.import_module("utils.voice_replies")
    text = (_text(body.get("text")) or "")[:1000]
    lang = (_text(body.get("lang")) or "en").lower().replace("_", "-").split("-")[0] or "en"  # "hi-IN" -> "hi"
    genai = _genai_module()
    llm = _llm_available(genai)

    last_answer = _last_assistant(body.get("history"))
    if last_answer and _REPEAT_RE.search(text) and len(text.split()) <= 7:
        # "फिर से बोलो" / "say it slowly": the same answer again, slower
        logger.info("Voice turn: repeat, slowly")
        return {"intent": "repeat", "slots": {}, "reply": last_answer,
                "audio": _voice_audio(last_answer, lang, slow=True), "need": None, "card": None, "goto": None,
                "context": body.get("context") if isinstance(body.get("context"), dict) else {}, "ai": False}

    u = vi.understand(text, lang, state=body.get("state"), district=body.get("district"),
                      context=body.get("context"), history=body.get("history"), crop=body.get("crop"),
                      use_llm=llm)
    intent, slots, need, context = u["intent"], u["slots"], u["need"], u["context"]

    if u.get("distress"):
        # A farmer in distress: no crop advice this turn, a gentle answer and the call screen
        ds = importlib.import_module("utils.distress")
        reply = ds.reply(lang)
        logger.info("Voice turn: distress detected, showing helplines")
        return {"intent": "distress", "slots": slots, "reply": reply,
                "audio": _voice_audio(reply, lang if lang in ds.REPLY else "en"), "need": None,
                "card": ds.card(lang), "goto": None, "context": context, "ai": bool(u.get("ai"))}

    card, chat_answer = None, None
    if need is None and intent in VOICE_CARD_TYPES:
        try:
            data = _voice_card(intent, slots, lang, stream_fn, timeout, text)
        except Exception as e:  # noqa: BLE001 - the reply says it could not finish
            logger.error(f"Voice {intent} lookup failed: {e}", exc_info=True)
            data = None
        if data is not None:
            card = {"type": VOICE_CARD_TYPES[intent], "data": jsonable(data)}
        if intent == "diagnose":
            if data is None or _d(_d(data).get("diagnosis")).get("uncertain"):
                need = "photo"  # words were not enough: the app opens the camera
            crop_key = vi.match_crop(_d(data).get("crop")) if not slots.get("crop") else None
            if crop_key:
                slots, context = {**slots, "crop": crop_key}, {**context, "crop": crop_key}
    elif need is None and intent == "chat" and llm:
        history, crop, disease = _followup_context(_voice_history(body.get("history")))
        try:
            answer = _text(genai.conversational_followup(
                question=text, conversation_history=history, crop=slots.get("crop") or crop,
                disease=disease, language=lang))
        except Exception as e:  # noqa: BLE001
            logger.error(f"Voice chat failed: {e}", exc_info=True)
            answer = None
        # conversational_followup's own failure texts are not answers
        if answer and not answer.startswith(("Unable to process", "AI not available")):
            chat_answer = answer

    also = u.get("also")
    two = bool(also and need is None and also in VOICE_CARD_TYPES and intent not in ("unclear", "diagnose"))
    # With two questions, each answer is worded from its own facts (else the first one apologises for the second)
    reply, worded = vr.compose(intent, slots, lang, need=need, data=card["data"] if card else None,
                               question="" if two else text, use_llm=llm, chat_answer=chat_answer)
    if two:
        # "भाव भी बताओ और बारिश भी": answer both, one after the other
        try:
            data2 = _voice_card(also, slots, lang, stream_fn, timeout, text)
            # Worded from its own facts only (the full two-part question would make the wording mix them up)
            reply2, worded2 = vr.compose(also, slots, lang, need=None, data=jsonable(data2) if data2 else None,
                                         question="", use_llm=llm and vr.template_lang(lang) != lang)
            if reply2:
                reply, worded = f"{reply} {reply2}", worded or worded2
        except Exception as e:  # noqa: BLE001 - the first answer still stands
            logger.warning(f"Voice second question ({also}) failed: {e}")
    return {
        "intent": intent,
        "slots": slots,
        "reply": reply,
        "audio": _voice_audio(reply, vr.spoken_lang(lang, worded)),
        "need": need,
        "card": card,
        "goto": VOICE_GOTO.get(intent),
        "context": context,
        "ai": bool(u.get("ai") or worded),
    }


def voice_fallback(body: Any) -> dict[str, Any]:
    """The safe "say it again" answer when anything inside /api/voice fails."""
    body = body if isinstance(body, dict) else {}
    lang = (_text(body.get("lang")) or "en").lower()
    try:
        vr = importlib.import_module("utils.voice_replies")
        reply, voice_lang = vr.safe_reply(lang), vr.spoken_lang(lang, False)
    except Exception:  # noqa: BLE001
        reply, voice_lang = "Sorry, I didn't catch that. Please say it again.", "en"
    try:
        audio = _voice_audio(reply, voice_lang)
    except Exception:  # noqa: BLE001
        audio = None
    context = body.get("context") if isinstance(body.get("context"), dict) else {}
    return {"intent": "unclear", "slots": {"crop": context.get("crop"), "state": _text(body.get("state")),
                                           "district": _text(body.get("district")), "problem": None},
            "reply": reply, "audio": audio, "need": None, "card": None, "goto": None,
            "context": jsonable(context), "ai": False}


class FollowupIn(BaseModel):
    question: str = ""
    lang: str = "en"
    context: Any = None


def _followup_context(ctx: Any) -> tuple[list[dict], str, str]:
    """Accepts the /api/diagnose result data, {crop, disease, summary, history},
    a list of {role, content} messages, or a plain string."""
    history: list[dict] = []
    crop = disease = ""
    if isinstance(ctx, str) and ctx.strip():
        history.append({"role": "system", "content": ctx})
    elif isinstance(ctx, list):
        history = [m for m in ctx if isinstance(m, dict)]
    elif isinstance(ctx, dict):
        crop = str(ctx.get("crop") or "")
        diag = ctx.get("diagnosis")
        if isinstance(diag, dict):
            disease = str(diag.get("name") or diag.get("label") or "")
        disease = str(ctx.get("disease") or disease)
        summary = ctx.get("summary") or ctx.get("final_response")
        if summary:
            history.append({"role": "system", "content": str(summary)})
        history += [m for m in ctx.get("history") or [] if isinstance(m, dict)]
    return history, crop, disease


# ── WhatsApp channel helpers (utils/whatsapp_bot.py does the conversation) ──
class Heard(str):
    """Transcribed text that also carries the language it was spoken in (an app code, or None)."""
    lang: str | None = None


_WHISPER_LANG_NAMES = {"hindi": "hi", "kannada": "kn", "marathi": "mr", "telugu": "te", "tamil": "ta",
                       "english": "en", "bengali": "bn", "gujarati": "gu", "punjabi": "pa", "odia": "or",
                       "oriya": "or", "urdu": "hi", "nepali": "hi"}


def reply_language(body: dict[str, Any]) -> dict[str, Any]:
    """The website's reply language for one turn: a language asked for in the words ("Kannada mein batao"),
    else the language the farmer spoke (heard_lang from speech detection), else the script they typed in.
    Latin-letter typing keeps the page's language (Hinglish typed on a Hindi page stays Hindi)."""
    text = str(body.get("text") or "")
    page = str(body.get("lang") or "en")
    try:
        wa = importlib.import_module("utils.whatsapp_bot")
        allowed = {str(x["code"]) for x in importlib.import_module("utils.i18n").LANGUAGES}
        want = wa.asked_lang(text, allowed) or ((code, True) if (code := wa.language_command(
            text, importlib.import_module("utils.i18n").LANGUAGES)) else None)
        if want:
            return {**body, "lang": want[0], "_once_only": bool(want[1])}
        heard = str(body.get("heard_lang") or "")
        script = wa.script_lang(text)
        if script == "hi":
            code = wa.devanagari_lang(text, heard or None)
            if code == "hi" and page in wa.DEVANAGARI_LANGS:
                code = page  # no Marathi/Chhattisgarhi words either way: the page's Devanagari language stands
        elif script and script != "en":
            code = script
        elif heard in allowed:
            code = heard
        else:
            code = page
        if code in allowed and code != page:
            logger.info(f"/api/voice: reply in {code} (page={page} heard={heard or None} script={script})")
            return {**body, "lang": code}
    except Exception as e:  # noqa: BLE001 - the page's language is always a safe answer
        logger.warning(f"reply_language failed: {e}")
    return body


def detect_spoken_language(data: bytes, content_type: str) -> str | None:
    """Which language a voice note is in (app code), from Whisper's own language detection; None if unsure."""
    import requests

    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key or not data:
        return None
    ctype = (content_type or "audio/ogg").split(";")[0].strip().lower()
    try:
        resp = requests.post(OPENAI_TRANSCRIBE_URL, data={"model": "whisper-1", "response_format": "verbose_json"},
                             files={"file": (f"voice{AUDIO_EXTS.get(ctype, '.ogg')}", data, ctype)},
                             headers={"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT}, timeout=30)
        if resp.status_code != 200:
            logger.warning(f"Spoken-language detection HTTP {resp.status_code}")
            return None
        name = str(resp.json().get("language") or "").strip().lower()
        return _WHISPER_LANG_NAMES.get(name) or (name if len(name) == 2 else None)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Spoken-language detection failed: {type(e).__name__}")
        return None


# Words farmers say that a speech model does not expect (like Wispr's personal dictionary), passed as
# the transcription prompt so "dhan", "mandi bhav" or "PMFBY" are not heard as everyday words.
# FASAL_STT_VOCAB=0 turns it off without a rebuild.
FARM_VOCAB = {
    "en": ("Farmer asking Fasal Clinic about paddy, wheat, maize, cotton, soybean, tomato, onion, potato, "
           "mandi price, MSP, pest, leaf disease, yellow leaves, spray, urea, DAP, rain, weather, irrigation, "
           "crop loss, PMFBY insurance, Raipur, Chhattisgarh."),
    "hi": ("किसान का सवाल: धान, गेहूं, मक्का, कपास, सोयाबीन, टमाटर, प्याज, आलू, मंडी भाव, एमएसपी, कीड़ा, रोग, "
           "पत्ते पीले, दवा का छिड़काव, यूरिया, डीएपी, बारिश, मौसम, सिंचाई, फसल नुकसान, फसल बीमा, रायपुर।"),
}
FARM_VOCAB["auto"] = FARM_VOCAB["hi"] + " " + FARM_VOCAB["en"]
FARM_VOCAB["mr"] = FARM_VOCAB["hne"] = FARM_VOCAB["hi"]


def farm_vocab(lang: str | None) -> str:
    """The farm word list for a transcription language ('' when off or for other languages)."""
    if os.getenv("FASAL_STT_VOCAB", "1").strip() in ("0", "false", "off"):
        return ""
    return FARM_VOCAB.get(lang or "auto", "")


def _echo_of_vocab(text: str, vocab: str) -> bool:
    """Silence can come back as a piece of the word list itself: nothing was said. A short real answer
    ("धान", "paddy") is kept; only a long run copied from the list counts as an echo."""
    t = re.sub(r"[\W_]+", "", text.lower())
    v = re.sub(r"[\W_]+", "", (vocab or "").lower())
    return bool(t) and bool(v) and len(t) >= 15 and t in v


def urdu_script(text: Any) -> bool:
    """True when most of a transcript's letters are Arabic-script (Urdu): the speech model's way of
    writing spoken Hindi when it was not told the language. The app never answers in Urdu script."""
    letters = [ch for ch in str(text or "") if ch.isalpha()]
    arabic = sum(1 for ch in letters if "\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f")
    return bool(letters) and arabic * 2 > len(letters)


def transcribe_audio_bytes(data: bytes, content_type: str, lang: str | None) -> str | None:
    """A voice note -> text with the app's OpenAI speech-to-text; None without a key or on failure.
    lang None lets the model detect the language (a farmer's first voice note)."""
    import requests

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not openai_key or not data:
        return None
    detected = None
    if not lang:
        # No language chosen: transcribe without a hint, then read the language from the script it came out in
        # (Kannada letters = Kannada). Devanagari could be Hindi, Marathi or Chhattisgarhi, so only then ask
        # Whisper which one. A wrong guess never forces the words into another language this way.
        free = transcribe_audio_bytes(data, content_type, "auto")
        if free and urdu_script(free):
            # Spoken Hindi written in Urdu letters ("کب بجے"): write it again in Devanagari ("कब बजे")
            again = transcribe_audio_bytes(data, content_type, "hi")
            logger.info(f"Transcript came out in Urdu script; Hindi retry {'worked' if again and not urdu_script(again) else 'failed'}")
            free = again if again and not urdu_script(again) else None
        if free:
            from utils.whatsapp_bot import script_lang

            code = script_lang(free)
            detected = detect_spoken_language(data, content_type) if code == "hi" else code
            if code == "hi" and detected not in ("hi", "mr"):
                detected = "hi"
            free.lang = detected
            logger.info(f"WhatsApp voice note: script={code} detected={detected} chars={len(free)}")
            return free
        detected = detect_spoken_language(data, content_type)
        lang = detected
    if lang == "auto":
        lang = None
    form = {"model": os.getenv("OPENAI_TRANSCRIBE_MODEL", "").strip() or "gpt-4o-mini-transcribe",
            "response_format": "json"}
    vocab = farm_vocab(lang)
    if lang:
        try:
            info = importlib.import_module("utils.i18n").get_language(lang) or {}
        except Exception:  # noqa: BLE001
            info = {}
        if info.get("whisper"):
            form["language"] = info["whisper"]
        if lang != "en" and info.get("native"):
            form["prompt"] = str(info["native"])
    lang_hint = form.get("prompt")  # the language's own name: silence can come back as just that word
    if vocab:
        form["prompt"] = f"{form['prompt']}. {vocab}" if form.get("prompt") else vocab
    ctype = (content_type or "audio/ogg").split(";")[0].strip().lower()
    try:
        resp = requests.post(OPENAI_TRANSCRIBE_URL, data=form,
                             files={"file": (f"voice{AUDIO_EXTS.get(ctype, '.ogg')}", data, ctype)},
                             headers={"Authorization": f"Bearer {openai_key}", "User-Agent": USER_AGENT},
                             timeout=30)
        if resp.status_code != 200:
            err = ""
            try:
                err = str((resp.json().get("error") or {}).get("message") or "")[:160]
            except Exception:  # noqa: BLE001
                pass
            logger.error(f"WhatsApp transcription HTTP {resp.status_code} (hint={form.get('language')}): {err}")
            if form.get("language"):  # a hint the model refused: try once more without it
                return transcribe_audio_bytes(data, content_type, "auto")
            return None
        heard = str(resp.json().get("text") or "").strip()
        if not heard or _echo_of_hint(heard, lang_hint) or _echo_of_vocab(heard, vocab):
            return None
        out = Heard(heard)
        out.lang = lang
        return out
    except Exception as e:  # noqa: BLE001
        logger.error(f"WhatsApp transcription failed: {type(e).__name__}")
        return None


def _shown_languages(languages: Any, shown: list[str] | None) -> Any:
    """The languages the app offers, in the finale's order (all of them if the list doesn't fit)."""
    try:
        if not shown:
            return languages
        by_code = {l["code"]: l for l in languages}
        picked = [by_code[c] for c in shown if c in by_code]
        return picked or languages
    except (TypeError, KeyError):
        return languages


def _echo_of_hint(text: str, hint: str | None) -> bool:
    """Silence comes back as the language hint itself ("हिंदी"): treat it as nothing heard."""
    t = re.sub(r"[\W_]+", "", text.lower())
    h = re.sub(r"[\W_]+", "", str(hint or "").lower())
    return bool(t) and bool(h) and (t == h or (len(t) <= 12 and t in h))


def _public_base(request: Request) -> str:
    """The https origin Twilio called (Cloud Run terminates TLS in front of us)."""
    configured = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


# ── App factory ──────────────────────────────────────────────────────────────
def create_app(
    stream_fn: Callable[..., Iterator[tuple[str, dict[str, Any]]]] | None = None,
    run_fn: Callable[..., dict[str, Any]] | None = None,
    *,
    mount_classic: bool = True,
    warmup: bool = True,
    pipeline_timeout: float = PIPELINE_TIMEOUT_S,
) -> FastAPI:
    """Build the FastAPI app. stream_fn/run_fn default to main.stream_pipeline/run_pipeline."""
    if stream_fn is None or (mount_classic and run_fn is None):
        import main as _main  # lazy: main imports this module when run as a script

        stream_fn = stream_fn or _main.stream_pipeline
        run_fn = run_fn or _main.run_pipeline

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if warmup:
            threading.Thread(target=_warm_vision_engine, name="agribloom-warmup", daemon=True).start()
        yield

    app = FastAPI(title="Fasal Clinic API", lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json")

    # ── 1. Diagnose (NDJSON stream) ──────────────────────────────────────
    @app.post("/api/diagnose")
    async def diagnose(
        image: UploadFile | None = File(None),
        text: str = Form(""),
        lang: str = Form("en"),
        state: str = Form(""),
        district: str = Form(""),
        offline: str = Form("false"),
        lat: str = Form(""),
        lon: str = Form(""),
        accuracy: str = Form(""),
    ):
        pil_image = None
        raw = b""
        if image is not None:
            raw = await image.read()
            if raw:  # browsers send an empty part when no file is chosen
                if len(raw) > MAX_IMAGE_BYTES:
                    return _single_error_stream("bad_image", "Image is larger than 20 MB.", True)
                try:
                    from PIL import Image, ImageOps

                    pil_image = Image.open(io.BytesIO(raw))
                    pil_image = ImageOps.exif_transpose(pil_image).convert("RGB")
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"Unreadable upload {image.filename!r}: {e}")
                    return _single_error_stream("bad_image", "Could not read the image. Please upload a JPG or PNG photo.", True)

        lang_code = (lang or "en").strip() or "en"
        district_lat, district_lon = _coords_for((district or "").strip())
        device = _device_location(lat, lon, accuracy)
        kwargs = {
            "image": pil_image,
            "image_path": "",
            "user_text": text or "",
            "user_language": lang_code,
            "lang": lang_code,
            "offline": str(offline).strip().lower() in ("true", "1", "yes", "on"),
            "lat": float(district_lat),
            "lon": float(district_lon),
            "image_bytes": raw if pil_image is not None else None,  # EXIF survives for the loss record
            "state_name": (state or "").strip(),
            "district": (district or "").strip(),
            "device_location": device,
        }
        logger.info(
            f"/api/diagnose: lang={lang_code} state={state!r} district={district!r} "
            f"has_image={pil_image is not None} offline={kwargs['offline']} device_gps={device is not None}"
        )
        return StreamingResponse(
            _diagnose_events(stream_fn, kwargs, pil_image is not None, pipeline_timeout),
            media_type=NDJSON_TYPE,
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    # ── 2. Meta ──────────────────────────────────────────────────────────
    @app.get("/api/meta")
    def meta():
        try:
            i18n = importlib.import_module("utils.i18n")
            locations = importlib.import_module("utils.locations")
            payload = {
                "languages": _shown_languages(i18n.LANGUAGES, getattr(locations, "SHOWN_LANGUAGES", None)),
                "more_languages_soon": True,
                "strings": i18n.WEB_STRINGS,
                "states": locations.shown_locations() if hasattr(locations, "shown_locations")
                else locations.INDIAN_LOCATIONS,
                "season": season_info(),
            }
        except (ImportError, AttributeError) as e:
            logger.error(f"/api/meta unavailable: {e}")
            return JSONResponse({"error": "meta_unavailable", "message": str(e)}, status_code=503)
        return jsonable(payload)

    # ── 2b. Market advice (sell or wait), before a diagnosis ────────────
    @app.get("/api/market")
    def market(crop: str = "", state: str = "", district: str = "", offline: str = "false"):
        try:
            market_data = importlib.import_module("utils.market_data")
        except ImportError as e:
            return JSONResponse({"error": "market_unavailable", "message": str(e)}, status_code=503)
        return jsonable(market_data.get_market_advice(
            crop.strip(), state.strip(), district.strip(),
            offline=offline.strip().lower() in ("true", "1", "yes", "on")))

    # ── 2c. Weather advice (risk alerts, rain outlook, when to water) ────
    @app.get("/api/weather-advice")
    def weather_advice(crop: str = "", state: str = "", district: str = "", lat: str = "", lon: str = "",
                       soil: str = "", stage: str = "", lang: str = "en", offline: str = "false"):
        try:
            weather_risk = importlib.import_module("utils.weather_risk")
        except ImportError as e:
            return JSONResponse({"error": "weather_unavailable", "message": str(e)}, status_code=503)
        lat_f, lon_f = _parse_coord(lat), _parse_coord(lon)
        return jsonable(weather_risk.get_weather_advice(
            crop.strip() or None, state.strip() or None, district.strip() or None,
            lat=lat_f if lon_f is not None else None, lon=lon_f if lat_f is not None else None,
            soil=soil.strip().lower() or None, stage=stage.strip().lower() or None,
            offline=offline.strip().lower() in ("true", "1", "yes", "on")))

    # ── 3. Helpline ──────────────────────────────────────────────────────
    @app.get("/api/helpline")
    def helpline(state: str = "", district: str = "", lang: str = "en"):
        try:
            get_helpline_info = importlib.import_module("utils.helpline").get_helpline_info
        except (ImportError, AttributeError) as e:
            return JSONResponse({"error": "helpline_unavailable", "message": str(e)}, status_code=503)
        return jsonable(get_helpline_info(state, district=district, lang=lang))

    # ── 4. Locate (reverse geocode) ──────────────────────────────────────
    @app.get("/api/locate")
    def locate(lat: str = "", lon: str = ""):
        lat_f, lon_f = _parse_coord(lat), _parse_coord(lon)
        source = "gps"
        if lat_f is None or lon_f is None or (abs(lat_f) < 0.1 and abs(lon_f) < 0.1):
            try:
                ip_data = _http_get_json("http://ip-api.com/json/")
                lat_f, lon_f = float(ip_data.get("lat", 0)), float(ip_data.get("lon", 0))
                source = "ip"
            except Exception as e:  # noqa: BLE001
                logger.warning(f"IP geolocation failed: {e}")
                return {"error": "no_location", "message": "Could not detect location. Please select manually."}
        if abs(lat_f) < 0.1 and abs(lon_f) < 0.1:
            return {"error": "no_location", "message": "Location unavailable. Please select manually."}
        try:
            data = _http_get_json(
                "https://nominatim.openstreetmap.org/reverse",
                params={"lat": lat_f, "lon": lon_f, "format": "json",
                        "addressdetails": 1, "accept-language": "en"},
            )
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Reverse geocoding failed: {e}")
            return {"error": "geocode_failed", "message": "Location lookup failed. Please select manually."}
        address = _d(data.get("address"))
        raw_state = str(address.get("state") or "")
        raw_district = str(address.get("state_district") or address.get("county") or "")
        try:
            matched_state, matched_district = _match_location(raw_state, raw_district)
        except (ImportError, AttributeError) as e:
            return {"error": "locations_unavailable", "message": str(e)}
        if not matched_state:
            return {
                "error": "not_in_list",
                "message": f"Detected {raw_state or 'unknown state'}, {raw_district or 'unknown district'} "
                           f"(not in list - select manually)",
            }
        return {"state": matched_state, "district": matched_district, "source": source}

    # ── 5. Follow-up question ────────────────────────────────────────────
    @app.post("/api/followup")
    def followup(body: FollowupIn):
        question = (body.question or "").strip()
        if not question:
            return JSONResponse({"error": "empty_question"}, status_code=400)
        try:
            genai = importlib.import_module("utils.genai_handler")
            available = bool(genai.is_genai_available())
        except Exception as e:  # noqa: BLE001
            logger.warning(f"GenAI unavailable: {e}")
            return {"answer": None, "available": False}
        if not available:
            return {"answer": None, "available": False}
        history, crop, disease = _followup_context(body.context)
        try:
            answer = genai.conversational_followup(
                question=question, conversation_history=history,
                crop=crop, disease=disease, language=(body.lang or "en"),
            )
        except Exception as e:  # noqa: BLE001
            logger.error(f"Follow-up failed: {e}", exc_info=True)
            return {"answer": None, "available": True, "error": "failed"}
        return {"answer": _text(answer), "available": True}

    # ── 6. Transcribe (OpenAI speech-to-text) ────────────────────────────
    @app.post("/api/transcribe")
    async def transcribe(audio: UploadFile = File(...), lang: str = Form("en")):
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not openai_key:
            return {"error": "no_key"}
        stt_model = os.getenv("OPENAI_TRANSCRIBE_MODEL", "").strip() or "gpt-4o-mini-transcribe"
        data = await audio.read()
        if not data:
            return {"error": "empty_audio"}
        if lang == "auto":
            got = await asyncio.to_thread(transcribe_audio_bytes, data, audio.content_type or "audio/webm", None)
            return {"text": str(got or ""), "lang": getattr(got, "lang", None)} if got else {"error": "not_heard"}

        whisper_lang = "en"
        script_hint = ""  # the language's own name in its script: keeps e.g. Kannada out of Telugu letters
        try:
            info = importlib.import_module("utils.i18n").get_language(lang) or {}
            whisper_lang = info.get("whisper") or ""
            if (lang or "en") != "en":
                script_hint = str(info.get("native") or "")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Whisper language lookup failed for {lang!r}: {e}")
            whisper_lang = (lang or "en").split("-")[0]

        content_type = (audio.content_type or "audio/webm").split(";")[0].strip().lower()
        filename = Path(audio.filename or "").name or "audio"
        if Path(filename).suffix.lower() not in set(AUDIO_EXTS.values()):
            filename = f"{Path(filename).stem or 'audio'}{AUDIO_EXTS.get(content_type, '.webm')}"

        def _call_openai() -> dict[str, Any]:
            import requests

            form = {"model": stt_model, "response_format": "json"}
            if whisper_lang:
                form["language"] = whisper_lang
            if script_hint:
                form["prompt"] = script_hint
            resp = requests.post(
                OPENAI_TRANSCRIBE_URL, data=form, files={"file": (filename, data, content_type)},
                headers={"Authorization": f"Bearer {openai_key}", "User-Agent": USER_AGENT,
                         "Accept": "application/json"},
                timeout=30,
            )
            if resp.status_code != 200:
                raise RuntimeError(f"OpenAI HTTP {resp.status_code}: {resp.text[:200]}")
            return resp.json()

        try:
            result = await asyncio.to_thread(_call_openai)
        except Exception as e:  # noqa: BLE001
            logger.error(f"OpenAI transcription failed: {e}")
            return {"error": "failed"}  # details stay in the server log
        text_out = str(result.get("text") or "").strip()
        if text_out and urdu_script(text_out):
            # Hindi heard but written in Urdu letters: transcribe again as Hindi, in Devanagari
            again = await asyncio.to_thread(transcribe_audio_bytes, data, content_type, "hi")
            logger.info(f"Transcript came out in Urdu script; Hindi retry {'worked' if again and not urdu_script(again) else 'failed'}")
            if not again or urdu_script(again):
                return {"error": "empty"}
            return {"text": str(again), "lang": "hi"}
        if not text_out or _echo_of_hint(text_out, script_hint):
            return {"error": "empty"}
        logger.info(f"OpenAI {stt_model} transcribed {len(text_out)} chars (lang={whisper_lang or 'auto'})")
        return {"text": text_out}

    # ── 6b. Voice front door (docs/VOICE_API.md) ─────────────────────────
    @app.get("/api/voice/status")
    def voice_status():
        genai = _genai_module()
        llm = _llm_available(genai)
        llm_model = None
        if llm:
            try:
                llm_model = _text(genai.text_model())
            except Exception:  # noqa: BLE001 - a stubbed or older genai_handler
                llm_model = None
        stt = bool(os.getenv("OPENAI_API_KEY", "").strip())  # read after genai_handler loaded .env
        stt_model = (os.getenv("OPENAI_TRANSCRIBE_MODEL", "").strip() or "gpt-4o-mini-transcribe") if stt else None
        return {"stt": stt, "llm": llm, "tts": True, "stt_model": stt_model, "llm_model": llm_model}

    @app.get("/call/{number}")
    def call_page(number: str):
        """One tap from a WhatsApp message to the phone's call screen with the helpline typed in.
        Only the app's own helplines: never a dialer for any number a link names."""
        from fastapi.responses import HTMLResponse, PlainTextResponse
        num = re.sub(r"[^0-9]", "", number or "")
        name = CALLABLE.get(num)
        if not name:
            return PlainTextResponse("Unknown helpline", status_code=404)
        shown = {"18001801551": "1800-180-1551", "18008914416": "1-800-891-4416"}.get(num, num)
        html = f"""<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Call {shown}</title>
<style>body{{font-family:system-ui,sans-serif;background:#f4f1e8;color:#1d2b1f;display:grid;place-items:center;min-height:100vh;margin:0;text-align:center}}
a{{display:block;background:#1d6b3a;color:#fff;text-decoration:none;font-size:28px;font-weight:700;padding:22px 34px;border-radius:14px;margin:18px}}p{{font-size:18px;margin:6px}}</style>
</head><body><main><p>{name}</p><a href="tel:{num}">📞 {shown}</a><p>कॉल करने के लिए दबाइए · Tap to call</p></main>
<script>location.href="tel:{num}";</script></body></html>"""
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @app.get("/api/fallbacks")
    def fallbacks():
        """Every layer's backup chain and which link is live right now (docs/FALLBACKS.md). No network calls."""
        genai = _genai_module()
        llm = _llm_available(genai)
        openai_key = bool(os.getenv("OPENAI_API_KEY", "").strip())
        live = {}
        try:
            lp = importlib.import_module("utils.live_prices")
            live = {"key": lp.enabled(), "paused": time.time() < getattr(lp, "_down_until", 0.0),
                    "saved_sets": len(list(lp.CACHE_DIR.glob("live_*.json"))) if lp.CACHE_DIR.exists() else 0}
        except Exception:  # noqa: BLE001
            pass
        try:
            from agents import vision_agent as va
            vision = va._ENGINE_TYPE or "loads on first photo"
        except Exception:  # noqa: BLE001
            vision = "unavailable"

        def layer(name: str, chain: list[str], active: str) -> dict[str, Any]:
            return {"layer": name, "chain": chain, "active": active}

        return {"layers": [
            layer("Speech to text", ["OpenAI gpt-4o-mini-transcribe", "Type or Wispr Flow box", "Tap a suggested question"],
                  "OpenAI gpt-4o-mini-transcribe" if openai_key else "Type or Wispr Flow box"),
            layer("Understanding the question", ["LLM intent + slots (JSON, validated)", "Keyword rules in 11 languages"],
                  "LLM intent + slots (JSON, validated)" if llm else "Keyword rules in 11 languages"),
            layer("Safety", ["Distress phrases (rules) OR LLM flag -> fixed helpline script",
                             "Banned-pesticide filter on every answer", "Pesticide dose guardrail"], "all on"),
            layer("Wording the answer", ["LLM rewording, checked: no new numbers, no banned chemicals",
                                         "Fixed templates (en, hi, mr, hne) + translation"],
                  "LLM rewording" if llm else "Fixed templates"),
            layer("Mandi prices", ["Live AGMARKNET (data.gov.in), today", "Last saved live prices",
                                   "All-India live price", "CEDA history + bundled snapshot", "MSP + Kisan Call Centre"],
                  "Live AGMARKNET" if live.get("key") and not live.get("paused") else
                  ("Last saved live prices" if live.get("saved_sets") else "CEDA history + bundled snapshot")),
            layer("Weather", ["Open-Meteo forecast (1 h cache)", "Last saved forecast", "Say it's unavailable + helpline"],
                  "Open-Meteo forecast"),
            layer("Place", ["Picked or spoken district", "Village lookup (Open-Meteo geocoder, 10 states)",
                            "Ask for the district once"], "Picked or spoken district"),
            layer("Leaf check", ["GPT-4o-mini vision: is it a leaf, which crop", "Colour rules"],
                  "GPT-4o-mini vision" if openai_key else "Colour rules"),
            layer("Disease", ["Our fine-tuned ViT (54 crop-disease classes, on our server)",
                              "GPT-4o-mini vision second look (ViT unsure, or the crops disagree)",
                              "Say 'not sure' + send a clearer photo / KVK"],
                  "Our fine-tuned ViT + GPT-4o-mini cross-check" if str(vision) in ("vit", "efficientnet_b4") and openai_key
                  else ("Our fine-tuned ViT" if str(vision) in ("vit", "efficientnet_b4") else str(vision))),
            layer("Voice reply", ["ElevenLabs native voices", "gTTS", "OpenAI speech", "Text on screen"],
                  {"elevenlabs": "ElevenLabs native voices", "gtts": "gTTS", "openai": "OpenAI speech",
                   "text_only": "Text on screen"}.get(_FALLBACK_STATE.get("tts_last", "gtts"), "gTTS")),
            layer("Whole request", ["Answer", "Safe 'please say it again' reply (never an error screen)"], "Answer"),
        ]}

    welcome_audio: dict[str, str] = {}  # one welcome clip per language, made once (not on every page load)

    @app.get("/api/voice/welcome")
    def voice_welcome(lang: str = "en"):
        code = (lang or "en").strip().lower()
        code = code if code in VOICE_WELCOME else "en"
        text = VOICE_WELCOME[code]
        url = welcome_audio.get(code)
        if not url or not (outputs_dir() / url.rsplit("/", 1)[-1]).is_file():
            url = _voice_audio(text, code)
            if url:
                welcome_audio[code] = url
        return {"lang": code, "text": text, "audio": url}

    @app.get("/api/storm-check")
    def storm_check(state: str = "", district: str = "", lang: str = "en"):
        """Hail / storm / very heavy rain in the district in the last 3 days (and the next 2)."""
        try:
            vr = importlib.import_module("utils.voice_replies")
            tl = vr.template_lang(lang)
            out = importlib.import_module("utils.storm_check").check(state or None, district or None, tl)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"/api/storm-check failed: {e}")
            return {"events": [], "past": [], "coming": [], "notice": None, "audio": None}
        notice = out.get("notice")
        out["audio"] = _voice_audio(notice, out.get("notice_lang") or "en") if notice else None
        return jsonable(out)

    @app.post("/api/voice")
    async def voice(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 - not JSON: answered like an unclear question
            body = {}
        if not isinstance(body, dict):
            body = {}
        body = reply_language(body)
        if body.get("_once_only"):  # "reply in Kannada" and nothing else: say OK in Kannada
            lang = body["lang"]
            msg = importlib.import_module("utils.whatsapp_bot").ONCE_TEXT.get(lang) or ""
            return jsonable({"reply": msg, "audio": await asyncio.to_thread(_voice_audio, msg, lang),
                             "intent": "language", "need": None, "card": None, "goto": None, "ai": False,
                             "context": body.get("context") or {}, "slots": {}, "lang": lang})
        try:
            out = await asyncio.to_thread(voice_turn, body, stream_fn,
                                          min(VOICE_DIAGNOSE_TIMEOUT_S, pipeline_timeout))
        except Exception as e:  # noqa: BLE001 - never fail the farmer's question
            logger.error(f"/api/voice failed: {e}", exc_info=True)
            out = await asyncio.to_thread(voice_fallback, body)
        logger.info(f"/api/voice: lang={body.get('lang')!r} intent={out['intent']} need={out['need']} "
                    f"ai={out['ai']} audio={out['audio'] is not None}")
        return jsonable(out)

    # ── 6b2. WhatsApp access gate ("paid members only") ───────────────────
    def gate_text() -> str:
        return importlib.import_module("utils.wa_access").BLOCKED_TEXT

    @app.get("/api/wa-access")
    def wa_access_state():
        gate = importlib.import_module("utils.wa_access").access(outputs_dir() / "wa_access.json")
        return JSONResponse(gate.public_state(), headers={"Cache-Control": "no-store"})

    @app.post("/api/wa-access/admin")
    async def wa_access_admin(request: Request):
        mod = importlib.import_module("utils.wa_access")
        gate = mod.access(outputs_dir() / "wa_access.json")
        pin = mod.admin_pin()
        if not pin:
            return JSONResponse({"error": "admin_not_configured"}, status_code=503)
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = None
        if not isinstance(body, dict):
            return JSONResponse({"error": "bad_request"}, status_code=400)
        verdict = gate.check_pin(str(body.get("pin") or "")[:64], pin)
        if verdict == "locked":
            return JSONResponse({"error": "too_many_attempts"}, status_code=429)
        if verdict != "ok":
            await asyncio.sleep(0.6)
            return JSONResponse({"error": "wrong_pin"}, status_code=403)
        action = str(body.get("action") or "status")
        if action == "toggle":
            gate.set_enabled(bool(body.get("enabled")))
            logger.info(f"WhatsApp gate: members-only {'ON' if gate.enabled else 'OFF'}")
        elif action == "add":
            if not gate.add(str(body.get("number") or "")[:32]):
                return JSONResponse({"error": "bad_number", **gate.admin_state()}, status_code=400)
            logger.info("WhatsApp gate: a number was registered")
        elif action == "remove":
            gate.remove(str(body.get("id") or "")[:32])
        elif action != "status":
            return JSONResponse({"error": "bad_action"}, status_code=400)
        return JSONResponse(gate.admin_state(), headers={"Cache-Control": "no-store"})

    # ── 6c. WhatsApp channel (Twilio webhook) ─────────────────────────────
    @app.post("/api/whatsapp")
    async def whatsapp(request: Request):
        wa = importlib.import_module("utils.whatsapp_bot")
        creds = wa.credentials()
        if not creds:
            return JSONResponse({"error": "whatsapp_not_configured"}, status_code=503)
        form = {k: str(v) for k, v in (await request.form()).items()}
        base = _public_base(request)
        if not wa.valid_signature(base + "/api/whatsapp", form, request.headers.get("x-twilio-signature", ""),
                                  creds[1]):
            logger.warning("WhatsApp webhook: rejected a request with a bad Twilio signature")
            return JSONResponse({"error": "forbidden"}, status_code=403)
        gate = importlib.import_module("utils.wa_access").access(outputs_dir() / "wa_access.json")
        sender = (form.get("From") or "").strip()
        if sender and not gate.allows(sender):
            if gate.should_notify(sender):
                await asyncio.to_thread(wa.send_message, sender, gate_text())
            logger.info("WhatsApp: blocked a number that is not on the members list")
            return Response(content=wa.EMPTY_TWIML, media_type="application/xml")
        i18n = importlib.import_module("utils.i18n")
        timeout = min(VOICE_DIAGNOSE_TIMEOUT_S, pipeline_timeout)

        def answer(body: dict[str, Any]) -> dict[str, Any]:
            try:
                return voice_turn(body, stream_fn, timeout)
            except Exception as e:  # noqa: BLE001
                logger.error(f"WhatsApp answer failed: {e}", exc_info=True)
                return voice_fallback(body)

        def photo(raw: bytes, caption: str, lang: str, user: dict[str, Any]) -> dict[str, Any] | None:
            from PIL import Image, ImageOps

            try:
                img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
            except Exception:  # noqa: BLE001
                return None
            ctx = user.get("context") if isinstance(user.get("context"), dict) else {}
            state, district = _text(ctx.get("state")) or "", _text(ctx.get("district")) or ""
            lat, lon = _coords_for(district)
            kwargs = {"image": img, "image_path": "", "user_text": caption or "", "user_language": lang,
                      "lang": lang, "offline": False, "lat": float(lat), "lon": float(lon),
                      "image_bytes": raw, "state_name": state, "district": district, "device_location": None}
            result = _collect_diagnosis(stream_fn, kwargs, timeout, has_image=True)
            if result is None:
                return None
            vr = importlib.import_module("utils.voice_replies")
            llm = _llm_available(_genai_module())
            need = "photo" if _d(_d(result).get("diagnosis")).get("uncertain") else None
            slots = {"crop": ctx.get("crop"), "state": state or None, "district": district or None, "problem": None}
            reply, worded = vr.compose("diagnose", slots, lang, need=need, data=jsonable(result),
                                       question=caption or "", use_llm=llm, chat_answer=None)
            return {"reply": reply, "audio": _voice_audio(reply, vr.spoken_lang(lang, worded))}

        def storm(ctx: dict[str, Any], lang: str) -> dict[str, Any] | None:
            tl = importlib.import_module("utils.voice_replies").template_lang(lang)
            return importlib.import_module("utils.storm_check").check(ctx.get("state"), ctx.get("district"), tl)

        def save_loss_photo(raw: bytes, claim_id: str, n: int) -> None:
            safe = re.sub(r"[^A-Za-z0-9-]", "", claim_id)[:24]
            (outputs_dir() / f"lossphoto_{safe}_{n}.jpg").write_bytes(raw)  # .jpg is never served

        try:
            out = await asyncio.to_thread(
                wa.handle_message, form, base_url=base, transcribe=transcribe_audio_bytes, answer=answer,
                diagnose_photo=photo, languages=i18n.LANGUAGES, strings=i18n.WEB_STRINGS, storm=storm,
                save_loss_photo=save_loss_photo)
            logger.info(f"WhatsApp: kind={out.get('kind')} lang={out.get('lang')} sent={out.get('sent')} "
                        f"audio={out.get('audio')}")
        except Exception as e:  # noqa: BLE001 - always answer Twilio with 200
            logger.error(f"WhatsApp handler failed: {e}", exc_info=True)
        return Response(content=wa.EMPTY_TWIML, media_type="application/xml")

    # ── 7. Generated files (audio / PDF) ─────────────────────────────────
    @app.get("/files/{name}")
    def files(name: str):
        not_found = JSONResponse({"error": "not_found"}, status_code=404)
        if (
            not name or name != Path(name).name or name.startswith(".")
            or any(ch in name for ch in ("/", "\\", ":", "\x00"))
        ):
            return not_found
        media_type = FILE_TYPES.get(Path(name).suffix.lower())
        if media_type is None or (media_type == "application/json" and not name.startswith(JSON_PREFIX)):
            return not_found
        base = outputs_dir()
        try:
            target = (base / name).resolve()
        except (OSError, ValueError):
            return not_found
        if target.parent != base or not target.is_file():
            return not_found
        return FileResponse(target, media_type=media_type)

    # ── 8. Frontend ──────────────────────────────────────────────────────
    @app.get("/", response_class=HTMLResponse)
    def index():
        page = STATIC_DIR / "index.html"
        if page.is_file():
            return FileResponse(page, media_type="text/html", headers={"Cache-Control": "no-store"})
        return HTMLResponse(PLACEHOLDER_HTML, headers={"Cache-Control": "no-store"})

    # Installable app (PWA): the manifest and the service worker live at the root so the app's scope is "/".
    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        f = STATIC_DIR / "manifest.webmanifest"
        if not f.is_file():
            return JSONResponse({"error": "not_found"}, status_code=404)
        return FileResponse(f, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @app.get("/sw.js", include_in_schema=False)
    def service_worker():
        f = STATIC_DIR / "sw.js"
        if not f.is_file():
            return JSONResponse({"error": "not_found"}, status_code=404)
        return FileResponse(f, media_type="text/javascript",
                            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR), check_dir=False), name="static")

    # ── Classic Gradio UI at /classic ────────────────────────────────────
    if mount_classic:
        try:
            from ui.app import build_app
        except ImportError as e:
            logger.warning(f"Classic UI not mounted at /classic (ui.app.build_app unavailable: {e})")
        else:
            try:
                import gradio as gr

                gr.mount_gradio_app(app, build_app(run_fn), path="/classic")
                logger.info("Classic Gradio UI mounted at /classic")
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Classic UI not mounted at /classic: {e}", exc_info=True)

    return app


__all__ = ["create_app", "build_result", "stage_data", "jsonable", "season_info", "current_season_key",
           "voice_turn"]
