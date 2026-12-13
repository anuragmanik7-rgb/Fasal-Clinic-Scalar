"""
Tests for the FastAPI web backend (web/server.py).

The pipeline, i18n/locations/helpline/genai modules and the network are all
stubbed, so these run in a few seconds without models or API keys.
"""
from __future__ import annotations

import io
import json
import sys
import time
import types
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from web import server  # noqa: E402

STAGES = ["orchestrator", "vision", "knowledge", "compliance", "output"]


# ── Stubs ────────────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def stub_modules(monkeypatch):
    """Fake utils.i18n / utils.locations / utils.helpline / utils.genai_handler."""
    i18n = types.ModuleType("utils.i18n")
    i18n.LANGUAGES = [
        {"code": "en", "name": "English", "native": "English", "script": "Latn",
         "tts": "en", "whisper": "en", "translate": "en"},
        {"code": "hne", "name": "Chhattisgarhi", "native": "छत्तीसगढ़ी", "script": "Deva",
         "tts": "hi", "whisper": "hi", "translate": "hi"},
    ]
    i18n.WEB_STRINGS = {"en": {"title": "AgriBloom"}, "hne": {"title": "एग्रीब्लूम"}}
    i18n.get_language = lambda code: next(
        (l for l in i18n.LANGUAGES if l["code"] == code), i18n.LANGUAGES[0]
    )

    locations = types.ModuleType("utils.locations")
    locations.INDIAN_LOCATIONS = {"Karnataka": ["Bengaluru", "Mysuru"], "Chhattisgarh": ["Raipur"]}
    locations.DISTRICT_COORDS = {"Mysuru": (12.2958, 76.6394), "Raipur": (21.2514, 81.6296)}
    locations.get_coords = lambda d: locations.DISTRICT_COORDS.get(d, (17.385, 78.4867))

    helpline = types.ModuleType("utils.helpline")
    helpline.get_helpline_info = lambda state, district="", lang="en": {
        "national": [{"key": "kisan", "number": "1800-180-1551", "desc": f"{state}/{district}/{lang}"}],
        "kvk": None,
    }

    genai = types.ModuleType("utils.genai_handler")
    genai.calls = []
    genai.is_genai_available = lambda: False

    def conversational_followup(**kw):
        genai.calls.append(kw)
        return "Spray neem oil."

    genai.conversational_followup = conversational_followup

    for name, mod in {"utils.i18n": i18n, "utils.locations": locations,
                      "utils.helpline": helpline, "utils.genai_handler": genai}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    return types.SimpleNamespace(i18n=i18n, locations=locations, helpline=helpline, genai=genai)


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    out = tmp_path / "outputs"
    out.mkdir()
    monkeypatch.setattr(server, "outputs_dir", lambda: out.resolve())
    return out


MARKET_ADVICE = {
    "crop": "tomato", "commodity": "Tomato", "state": "Karnataka", "district": "Mysuru", "unit": "quintal",
    "current": {"price": np.int64(1650), "as_of": "2025-10-30", "level": "district", "source": "ceda"},
    "msp": None, "history": [{"month": "2025-10", "modal": 1600}],
    "season_band": [{"month": 10, "p25": 0.9, "median": 1.0, "p75": 1.1}], "usual_now": 1700,
    "outlook": {"best_month": 11, "typical_change_pct": np.float64(-11.9), "changes": []},
    "advice": "sell_soon", "wait_weeks": None,
    "reasons": [{"key": "reason_below_usual", "vars": {"pct": "3", "month": "10"}}],
    "best_mandi": {"district": "Kolar", "price": 1800}, "data_as_of": "2025-10-30",
    "sources": [{"name": "CEDA Agri Market Data (Ashoka University), from AGMARKNET",
                 "url": "https://agmarknet.ceda.ashoka.edu.in"}],
}
WEATHER_ADVICE = {
    "available": True, "crop": "tomato", "as_of": "2026-10-27T12:44+05:30", "age_hours": 0.2,
    "location": {"district": "Mysuru", "lat": 12.3, "lon": 76.64}, "days": [],
    "alerts": [
        {"id": "tomato-late_blight-2026-10-28", "crop": "tomato", "threat": "late_blight", "type": "disease",
         "level": "high", "from": "2026-10-28", "to": "2026-10-30",
         "reasons": [{"key": "why_humid_days", "vars": {"days": "3", "from": "2026-10-28", "to": "2026-10-30"}}],
         "action": {"key": "act_late_blight", "vars": {"date": "2026-10-28"}}},
        {"id": "tomato-heavy_rain-2026-10-29", "crop": "tomato", "threat": "heavy_rain", "type": "weather",
         "level": "medium", "from": "2026-10-29", "to": "2026-10-29",
         "reasons": [{"key": "why_heavy_rain", "vars": {"mm": "70", "date": "2026-10-29"}}],
         "action": {"key": "act_heavy_rain", "vars": {"date": "2026-10-30"}}},
    ],
    "rain": {"past30_mm": 40.0, "normal30_mm": 100.0, "departure_pct": -60, "category": "large_deficient",
             "dry_spell": False, "advice": []},
    "irrigation": {"soil": "loam", "stage": "mid", "plan": [], "next": None,
                   "summary": {"key": "no_water_needed", "vars": {}}, "paddy": False},
    "sources": [{"name": "Open-Meteo", "url": "https://open-meteo.com"}],
}
LOSS_RECORD = {
    "record_id": "FC-20261027-8F3A2C", "created_at": "2026-10-27T10:00:00+05:30",
    "location": {"lat": 12.3, "lon": 76.64, "source": "device", "accuracy_m": 30.0},
    "state": "Karnataka", "district": "Mysuru", "crop": "tomato", "season": "kharif",
    "cause": {"type": "disease", "name": "Tomato Early Blight"}, "damage_pct": {"low": 58, "high": 72},
    "ai_confidence": 0.91, "photo": {"sha256": "ab" * 32, "taken_at": None, "width": 64, "height": 64},
    "report_by": "2026-10-30T10:00:00+05:30", "helpline": "14447",
}


def make_fake_stream(outputs_dir: Path, fail_at: str | None = None, delay: float = 0.0, calls=None):
    """Mimics main.stream_pipeline: yields (node, whole_state) per node."""

    def fake_stream(**kw):
        if calls is not None:
            calls.append(kw)
        state = {**kw, "status": "received"}
        has_image = kw.get("image") is not None
        order = ["orchestrator"] + (["vision"] if has_image else []) + ["knowledge", "compliance", "output"]
        for node in order:
            if delay:
                time.sleep(delay)
            if node == fail_at:
                raise RuntimeError(f"{node} exploded")
            if node == "orchestrator":
                state = {**state, "route": "vision_first" if has_image else "knowledge_first",
                         "detected_intent": "disease_diagnosis", "detected_crop": "tomato",
                         "status": "orchestrated"}
            elif node == "vision":
                state = {**state, "crop_type": "tomato", "treatment": "Apply Mancozeb 75% WP at 2.5g/L.",
                         "disease_prediction": {
                             "label": "tomato_early_blight", "confidence": np.float32(0.91),
                             "source": "efficientnet_b4_cpu", "is_ood": np.bool_(False),
                             "top3": [{"label": "tomato_early_blight", "confidence": np.float64(0.91)},
                                      {"label": "tomato_late_blight", "confidence": np.float32(0.05)}],
                         }, "status": "vision_complete"}
            elif node == "knowledge":
                state = {**state, "knowledge": {
                    "weather": {"temp_c": np.float64(29.46), "rain_mm": 1.25, "humidity": np.int64(70),
                                "wind_speed": 3.2, "weather_desc": "Light Rain", "source": "openweathermap"},
                    "market": {"crop": "tomato", "modal_price": np.int64(1650), "msp": 1500, "mandi": "Kolar",
                               "distance_km": 61.27, "price_trend": "up"},
                    "market_advice": MARKET_ADVICE,
                    "weather_advice": WEATHER_ADVICE,
                    "agronomy": {"severity": "high", "yield_loss_range": "30-50%"},
                    "rag_context": "",
                }, "recommendations": ["Remove infected leaves", "Avoid overhead irrigation"],
                    "status": "knowledge_complete"}
            elif node == "compliance":
                state = {**state, "compliance": {
                    "allowed": True, "risk_level": "low", "disclaimers": ["Consult your KVK."],
                    "violations": [{"chemical": "Endosulfan", "status": "BANNED", "ban_date": "2011",
                                    "regulation": "Supreme Court order"}],
                    "safe_alternatives": {"Endosulfan": [{"name": "Neem oil 5% spray", "type": "botanical",
                                                          "dosage": "5ml/L water", "source": "ICAR-NBAIR"}]},
                }, "status": "compliance_complete"}
            elif node == "output":
                audio = outputs_dir / "response_en_120000.mp3"
                audio.write_bytes(b"ID3fake")
                pdf = outputs_dir / "audit_20260101_120000.pdf"
                pdf.write_bytes(b"%PDF-1.4 fake")
                loss = None
                if has_image:
                    claim_pdf = outputs_dir / "claim_FC-20261027-8F3A2C.pdf"
                    claim_pdf.write_bytes(b"%PDF-1.4 claim")
                    claim_json = outputs_dir / "claim_FC-20261027-8F3A2C.json"
                    claim_json.write_text('{"record_id": "FC-20261027-8F3A2C"}', encoding="utf-8")
                    loss = {**LOSS_RECORD, "files": {"pdf": str(claim_pdf), "json": str(claim_json)}}
                state = {**state, "final_response": "AgriBloom Advisory Report", "voice_output_path": str(audio),
                         "audit_pdf_path": str(pdf), "bloom_figure": object(), "loss_record": loss,
                         "status": "output_complete"}
            yield node, state

    return fake_stream


def make_client(stream_fn, **kw) -> TestClient:
    return TestClient(server.create_app(stream_fn=stream_fn, mount_classic=False, warmup=False, **kw))


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (64, 64), (30, 160, 60, 255)).save(buf, format="PNG")
    return buf.getvalue()


def read_events(resp) -> list[dict]:
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


# ── /api/meta ────────────────────────────────────────────────────────────────
def test_meta_shape(outputs):
    client = make_client(make_fake_stream(outputs))
    body = client.get("/api/meta").json()
    assert set(body) == {"languages", "strings", "states", "season", "more_languages_soon"}
    assert body["languages"][1]["code"] == "hne"
    assert body["strings"]["en"]["title"] == "AgriBloom"
    assert body["states"]["Karnataka"] == ["Bengaluru", "Mysuru"]
    season = body["season"]
    assert season["key"] in ("kharif", "rabi", "spring") and season["name"]
    assert season["crops"], "current season should list crops"
    for crop in season["crops"]:
        assert {"crop", "sowing", "watch"} <= set(crop) and isinstance(crop["watch"], list)


def test_season_mapping():
    assert server.current_season_key(7) == "kharif"
    assert server.current_season_key(10) == "rabi"
    assert server.current_season_key(1) == "rabi"
    assert server.current_season_key(4) == "spring"
    rabi = {c["crop"] for c in server.season_info(11)["crops"]}
    assert {"wheat", "potato"} <= rabi


# ── /api/diagnose ────────────────────────────────────────────────────────────
def test_diagnose_with_image(outputs):
    calls = []
    client = make_client(make_fake_stream(outputs, calls=calls))
    resp = client.post(
        "/api/diagnose",
        data={"text": "spots on leaves", "lang": "en", "state": "Karnataka", "district": "Mysuru", "offline": "false",
              "lat": "12.3051", "lon": "76.6551", "accuracy": "30"},
        files={"image": ("leaf.png", png_bytes(), "image/png")},
    )
    events = read_events(resp)

    assert events[0] == {"type": "start", "stages": STAGES, "has_image": True}
    stages = [e for e in events if e["type"] == "stage"]
    assert [e["stage"] for e in stages] == STAGES
    assert all(e["state"] == "done" and isinstance(e["t"], (int, float)) for e in stages)
    assert [e["t"] for e in stages] == sorted(e["t"] for e in stages)

    data_by_stage = {e["stage"]: e["data"] for e in stages}
    assert data_by_stage["orchestrator"] == {"route": "vision_first", "lang": "en",
                                             "intent": "disease_diagnosis", "crop": "tomato"}
    assert data_by_stage["vision"] == {"label": "tomato_early_blight", "name": "Tomato Early Blight",
                                       "confidence": pytest.approx(0.91, abs=1e-3),
                                       "source": "efficientnet_b4_cpu", "uncertain": False,
                                       "invalid_image": False}
    assert data_by_stage["knowledge"] == {"temp_c": 29.5, "rain_mm": 1.2,
                                          "market": {"advice": "sell_soon", "price": 1650.0, "change_pct": -11.9},
                                          "alerts": {"high": 1, "medium": 1}}
    assert data_by_stage["compliance"] == {"allowed": True, "violations": 1, "risk_level": "low"}
    assert data_by_stage["output"] == {}

    assert events[-1]["type"] == "result"
    data = events[-1]["data"]
    assert set(data) == {
        "status", "lang", "elapsed", "has_image", "diagnosis", "crop", "severity", "yield_loss",
        "treatment", "recommendations", "compliance", "weather", "market", "health",
        "final_response", "audio_url", "pdf_url", "market_advice", "weather_advice", "loss_record",
    }
    assert data["has_image"] is True and data["status"] == "output_complete"
    assert data["diagnosis"]["label"] == "tomato_early_blight"
    assert isinstance(data["diagnosis"]["confidence"], float)
    assert data["diagnosis"]["top3"][1] == {"label": "tomato_late_blight", "name": "Tomato Late Blight",
                                            "confidence": pytest.approx(0.05, abs=1e-3)}
    assert data["crop"] == "tomato" and data["severity"] == "high" and data["yield_loss"] == "30-50%"
    assert data["compliance"]["violations"] == [
        {"name": "Endosulfan", "status": "BANNED", "reason": "Banned since 2011 (Supreme Court order)"}]
    assert data["compliance"]["alternatives"][0]["name"] == "Neem oil 5% spray"
    assert data["weather"] == {"temp_c": 29.5, "rain_mm": 1.2, "humidity": 70.0, "wind_speed": 3.2,
                               "desc": "Light Rain", "source": "openweathermap"}
    assert data["market"]["modal_price"] == 1650 and data["market"]["trend"] == "up"
    assert 0 < data["health"]["before"] < data["health"]["after"] <= 95
    assert data["audio_url"] == "/files/response_en_120000.mp3"
    assert data["pdf_url"] == "/files/audit_20260101_120000.pdf"
    assert "bloom_figure" not in json.dumps(data)

    advice = data["market_advice"]
    assert advice["advice"] == "sell_soon" and advice["current"]["price"] == 1650
    assert advice["best_mandi"] == {"district": "Kolar", "price": 1800} and advice["outlook"]["best_month"] == 11
    weather = data["weather_advice"]
    assert weather["available"] is True and weather["alerts"][0]["threat"] == "late_blight"
    assert weather["irrigation"]["summary"]["key"] == "no_water_needed"
    record = data["loss_record"]
    assert "files" not in record and record["record_id"] == "FC-20261027-8F3A2C"
    assert record["evidence_pdf_url"] == "/files/claim_FC-20261027-8F3A2C.pdf"
    assert record["cropic_json_url"] == "/files/claim_FC-20261027-8F3A2C.json"
    assert record["location"]["source"] == "device" and record["report_by"] and record["helpline"] == "14447"

    # The pipeline got an RGB PIL image, the raw upload (EXIF intact), the place and the device GPS
    kw = calls[0]
    assert isinstance(kw["image"], Image.Image) and kw["image"].mode == "RGB"
    assert kw["image_bytes"] == png_bytes()
    assert (kw["lat"], kw["lon"]) == (12.2958, 76.6394)
    assert (kw["state_name"], kw["district"]) == ("Karnataka", "Mysuru")
    assert kw["device_location"] == {"lat": 12.3051, "lon": 76.6551, "accuracy": 30.0}
    assert kw["lang"] == kw["user_language"] == "en" and kw["offline"] is False

    # The claim files are servable
    assert client.get(record["evidence_pdf_url"]).headers["content-type"] == "application/pdf"
    claim = client.get(record["cropic_json_url"])
    assert claim.status_code == 200 and claim.json() == {"record_id": "FC-20261027-8F3A2C"}

    # The URLs it returned are servable
    audio = client.get(data["audio_url"])
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/mpeg"
    assert client.get(data["pdf_url"]).headers["content-type"] == "application/pdf"


def test_diagnose_text_only_skips_vision(outputs):
    calls = []
    client = make_client(make_fake_stream(outputs, calls=calls))
    resp = client.post("/api/diagnose", data={"text": "leaves turning yellow", "lang": "hne",
                                              "district": "Raipur", "offline": "true"})
    events = read_events(resp)
    assert events[0]["has_image"] is False
    stages = [(e["stage"], e["state"]) for e in events if e["type"] == "stage"]
    assert stages == [("orchestrator", "done"), ("vision", "skipped"), ("knowledge", "done"),
                      ("compliance", "done"), ("output", "done")]
    data = events[-1]["data"]
    assert events[-1]["type"] == "result" and data["has_image"] is False
    assert data["diagnosis"]["label"] == "unknown" and data["diagnosis"]["uncertain"] is True
    assert data["diagnosis"]["top3"] == [] and data["diagnosis"]["source"] is None
    assert data["severity"] is None and data["yield_loss"] is None
    assert data["market"] is None  # the agent priced a default crop; hidden like output_agent does
    assert data["weather"]["temp_c"] == 29.5
    assert data["crop"] == "tomato"  # falls back to the crop detected in the text
    assert calls[0]["image"] is None and calls[0]["offline"] is True and calls[0]["lang"] == "hne"
    assert (calls[0]["lat"], calls[0]["lon"]) == (21.2514, 81.6296)
    assert calls[0]["image_bytes"] is None and calls[0]["device_location"] is None
    assert data["loss_record"] is None  # text only: no record
    assert data["market_advice"]["crop"] == "tomato"  # the crop named in the text is priced
    assert data["weather_advice"]["crop"] == "tomato"


def test_diagnose_empty_file_part_is_text_only(outputs):
    client = make_client(make_fake_stream(outputs))
    resp = client.post("/api/diagnose", data={"text": "hi"}, files={"image": ("", b"", "application/octet-stream")})
    assert read_events(resp)[0]["has_image"] is False


def test_diagnose_pipeline_exception_emits_error(outputs):
    client = make_client(make_fake_stream(outputs, fail_at="knowledge"))
    events = read_events(client.post("/api/diagnose", data={"text": "x"}))
    assert [e.get("stage") for e in events if e["type"] == "stage"] == ["orchestrator", "vision"]
    assert events[-1]["type"] == "error" and events[-1]["code"] == "failed"
    assert "knowledge exploded" in events[-1]["message"]
    assert not any(e["type"] == "result" for e in events)


def test_diagnose_timeout_emits_error(outputs):
    client = make_client(make_fake_stream(outputs, delay=0.4), pipeline_timeout=0.6)
    events = read_events(client.post("/api/diagnose", data={"text": "x"}))
    assert events[-1]["type"] == "error" and events[-1]["code"] == "timeout"


def test_diagnose_bad_image(outputs):
    client = make_client(make_fake_stream(outputs))
    resp = client.post("/api/diagnose", data={"text": "x"}, files={"image": ("leaf.jpg", b"not an image", "image/jpeg")})
    events = read_events(resp)
    assert events[0]["type"] == "start" and events[-1] == {
        "type": "error", "code": "bad_image", "message": events[-1]["message"]}


def test_uncertain_vision_does_not_report_label_as_crop():
    state = {"crop_type": "uncertain", "detected_crop": None,
             "disease_prediction": {"label": "uncertain_detection", "confidence": 0.11, "source": "vit"},
             "knowledge": {"market": {"crop": "uncertain", "modal_price": 2252}}}
    data = server.build_result(state, elapsed=1.0, has_image=True)
    assert data["crop"] is None and data["market"] is None and data["diagnosis"]["uncertain"] is True
    assert data["market_advice"] is None


def test_market_advice_hidden_for_another_crop():
    state = {"crop_type": "rice", "disease_prediction": {"label": "rice_blast", "confidence": 0.9},
             "knowledge": {"market_advice": {"crop": "maize", "advice": "sell"}}}
    assert server.build_result(state, elapsed=0.0, has_image=True)["market_advice"] is None
    assert server.stage_data("knowledge", state)["market"] == {"advice": "no_data", "price": None, "change_pct": None}
    state["knowledge"]["weather_advice"] = {**WEATHER_ADVICE, "crop": "maize"}
    assert server.build_result(state, elapsed=0.0, has_image=True)["weather_advice"] is None
    assert server.stage_data("knowledge", state)["alerts"] == {"high": 0, "medium": 0}


def test_device_location_parsing():
    assert server._device_location("21.25", "81.63", "15.5") == {"lat": 21.25, "lon": 81.63, "accuracy": 15.5}
    assert server._device_location("21.25", "81.63", "") == {"lat": 21.25, "lon": 81.63}
    for lat, lon in [("", ""), ("abc", "81"), ("95", "81"), ("0", "0"), ("nan", "81")]:
        assert server._device_location(lat, lon, "10") is None


def test_build_result_tolerates_empty_state():
    data = server.build_result({}, elapsed=0.0, has_image=False)
    json.dumps(data, allow_nan=False)
    assert data["weather"] is None and data["market"] is None and data["audio_url"] is None
    assert data["market_advice"] is None and data["loss_record"] is None and data["weather_advice"] is None
    assert data["compliance"]["allowed"] is True and data["compliance"]["violations"] == []
    assert server.stage_data("compliance", {}) == {"allowed": None, "violations": 0, "risk_level": None}
    assert server.jsonable({"x": float("nan"), "y": np.float32(1.5), "z": np.arange(2)}) == {
        "x": None, "y": 1.5, "z": [0, 1]}


# ── /files ───────────────────────────────────────────────────────────────────
def test_files_blocks_traversal(outputs, tmp_path):
    (outputs / "ok.mp3").write_bytes(b"ID3")
    (outputs / "notes.txt").write_text("nope")
    (tmp_path / "secret.pdf").write_bytes(b"%PDF secret")
    (outputs / "label_index.json").write_text('{"secret": 1}')
    (outputs / "claim_FC-1.json").write_text('{"ok": 1}')
    client = make_client(make_fake_stream(outputs))

    assert client.get("/files/ok.mp3").status_code == 200
    assert client.get("/files/claim_FC-1.json").json() == {"ok": 1}
    assert client.get("/files/label_index.json").status_code == 404  # only claim_*.json is served
    for bad in ["/files/..%2Fsecret.pdf", "/files/..%5Csecret.pdf", "/files/..%5C..%5Cmain.py",
                "/files/%2E%2E%2Fsecret.pdf", "/files/notes.txt", "/files/missing.mp3",
                "/files/C:%5Cwindows%5Cwin.ini", "/files/.env"]:
        resp = client.get(bad)
        assert resp.status_code == 404, bad
        assert b"secret" not in resp.content


# ── Other endpoints ──────────────────────────────────────────────────────────
def test_followup_when_genai_unavailable(outputs, stub_modules):
    client = make_client(make_fake_stream(outputs))
    resp = client.post("/api/followup", json={"question": "How often to spray?", "lang": "hi", "context": {}})
    assert resp.status_code == 200 and resp.json() == {"answer": None, "available": False}
    assert stub_modules.genai.calls == []
    assert client.post("/api/followup", json={"question": "  "}).status_code == 400


def test_followup_when_genai_available(outputs, stub_modules):
    stub_modules.genai.is_genai_available = lambda: True
    client = make_client(make_fake_stream(outputs))
    context = {"crop": "tomato", "diagnosis": {"name": "Tomato Early Blight"}, "final_response": "Report"}
    resp = client.post("/api/followup", json={"question": "Dose?", "lang": "hi", "context": context})
    assert resp.json() == {"answer": "Spray neem oil.", "available": True}
    call = stub_modules.genai.calls[0]
    assert call["crop"] == "tomato" and call["disease"] == "Tomato Early Blight" and call["language"] == "hi"
    assert call["conversation_history"] == [{"role": "system", "content": "Report"}]


def test_locate_with_network_mocked(outputs, monkeypatch):
    seen = []

    def fake_get_json(url, params=None):
        seen.append(url)
        if "ip-api.com" in url:
            return {"status": "success", "lat": 12.30, "lon": 76.64}
        if params and params["lat"] > 20:
            return {"address": {"state": "Goa", "state_district": "North Goa"}}
        return {"address": {"state": "Karnataka", "state_district": "Mysuru District"}}

    monkeypatch.setattr(server, "_http_get_json", fake_get_json)
    client = make_client(make_fake_stream(outputs))

    assert client.get("/api/locate?lat=12.3&lon=76.6").json() == {
        "state": "Karnataka", "district": "Mysuru", "source": "gps"}
    assert not any("ip-api" in u for u in seen)
    assert client.get("/api/locate?lat=&lon=").json() == {"state": "Karnataka", "district": "Mysuru", "source": "ip"}
    assert client.get("/api/locate").json()["source"] == "ip"
    assert client.get("/api/locate?lat=25.1&lon=74.2").json()["error"] == "not_in_list"

    def offline(url, params=None):
        raise OSError("network down")

    monkeypatch.setattr(server, "_http_get_json", offline)
    assert client.get("/api/locate").json()["error"] == "no_location"
    assert client.get("/api/locate?lat=12.3&lon=76.6").json()["error"] == "geocode_failed"


def test_market_endpoint(outputs, monkeypatch):
    seen = []
    market_data = types.ModuleType("utils.market_data")

    def get_market_advice(crop, state=None, district=None, *, offline=False):
        seen.append((crop, state, district, offline))
        return {**MARKET_ADVICE, "crop": crop, "state": state, "district": district}

    market_data.get_market_advice = get_market_advice
    monkeypatch.setitem(sys.modules, "utils.market_data", market_data)
    client = make_client(make_fake_stream(outputs))
    body = client.get("/api/market?crop=rice&state=Chhattisgarh&district=Raipur").json()
    assert seen == [("rice", "Chhattisgarh", "Raipur", False)]
    assert body["crop"] == "rice" and body["current"]["price"] == 1650 and body["advice"] == "sell_soon"
    client.get("/api/market?crop=wheat&state=Punjab&offline=true")
    assert seen[-1] == ("wheat", "Punjab", "", True)


def test_weather_advice_endpoint_params(outputs, monkeypatch):
    seen = []
    weather_risk = types.ModuleType("utils.weather_risk")

    def get_weather_advice(crop=None, state=None, district=None, lat=None, lon=None, soil=None, stage=None,
                           *, offline=False):
        seen.append((crop, state, district, lat, lon, soil, stage, offline))
        return {**WEATHER_ADVICE, "crop": crop}

    weather_risk.get_weather_advice = get_weather_advice
    monkeypatch.setitem(sys.modules, "utils.weather_risk", weather_risk)
    client = make_client(make_fake_stream(outputs))
    body = client.get("/api/weather-advice?crop=rice&state=Chhattisgarh&district=Raipur&soil=Clay&stage=EARLY").json()
    assert body["crop"] == "rice" and body["alerts"][0]["level"] == "high"
    assert seen[-1] == ("rice", "Chhattisgarh", "Raipur", None, None, "clay", "early", False)
    client.get("/api/weather-advice?crop=wheat&lat=30.9&lon=75.86&offline=true")
    assert seen[-1] == ("wheat", None, None, 30.9, 75.86, None, None, True)
    client.get("/api/weather-advice?crop=wheat&lat=30.9&lon=abc")  # half a coordinate is ignored
    assert seen[-1][3:5] == (None, None)


def test_helpline_passthrough(outputs):
    client = make_client(make_fake_stream(outputs))
    body = client.get("/api/helpline?state=Karnataka&district=Mysuru&lang=kn").json()
    assert body["national"][0]["desc"] == "Karnataka/Mysuru/kn" and body["kvk"] is None


def test_transcribe_without_key(outputs, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = make_client(make_fake_stream(outputs))
    resp = client.post("/api/transcribe", data={"lang": "hi"}, files={"audio": ("blob", b"webm", "audio/webm")})
    assert resp.json() == {"error": "no_key"}


def test_index_placeholder_and_frontend(outputs, tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    monkeypatch.setattr(server, "STATIC_DIR", static)
    client = make_client(make_fake_stream(outputs))
    resp = client.get("/")
    assert resp.status_code == 200 and "/classic" in resp.text
    assert resp.headers["cache-control"] == "no-store"

    (static / "index.html").write_text("<!doctype html><title>New UI</title>", encoding="utf-8")
    resp = client.get("/")
    assert "New UI" in resp.text and resp.headers["cache-control"] == "no-store"


# ── main.stream_pipeline ─────────────────────────────────────────────────────
def test_stream_pipeline_merges_updates(monkeypatch):
    import main

    class FakeGraph:
        def stream(self, state, stream_mode):
            assert stream_mode == "updates"
            self.initial = dict(state)
            yield {"orchestrator": {**state, "route": "knowledge_first"}}
            yield {"knowledge": {"knowledge": {"weather": {}}}}  # partial update is merged
            yield {"__interrupt__": ()}

    fake = FakeGraph()
    monkeypatch.setattr(main, "GRAPH", fake)
    out = list(main.stream_pipeline(user_text="hello", user_language="hi", lat=1.0, lon=2.0))
    assert [node for node, _ in out] == ["orchestrator", "knowledge"]
    final = out[-1][1]
    assert final["route"] == "knowledge_first" and final["knowledge"] == {"weather": {}}
    assert final["user_text"] == "hello" and final["lang"] == "hi" and (final["lat"], final["lon"]) == (1.0, 2.0)
    assert fake.initial == main._build_initial_state(user_text="hello", user_language="hi", lat=1.0, lon=2.0)


def test_call_page_opens_only_our_helplines(outputs):
    client = make_client(make_fake_stream(outputs))
    r = client.get("/call/14416")
    assert r.status_code == 200 and 'href="tel:14416"' in r.text and 'location.href="tel:14416"' in r.text
    assert client.get("/call/18001801551").status_code == 200
    assert client.get("/call/9876543210").status_code == 404

