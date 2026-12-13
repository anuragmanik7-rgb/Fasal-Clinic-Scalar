"""
Tests for the voice front door: utils/voice_intent.py, utils/voice_replies.py and
GET /api/voice/status, POST /api/voice in web/server.py (docs/VOICE_API.md).

The pipeline, the market/weather/helpline lookups, gTTS and the LLM are all stubbed,
so these run in a few seconds with no network and no API keys.
"""
from __future__ import annotations

import sys
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import utils.genai_handler as genai  # noqa: E402
from utils import voice_intent as vi  # noqa: E402
from utils import voice_replies as vr  # noqa: E402
from web import server  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
TODAY = datetime.now(IST).date()
TOMORROW = (TODAY + timedelta(days=1)).isoformat()


# ── Stubs ────────────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    """No LLM backend unless a test turns one on; nothing reaches the network."""
    monkeypatch.setitem(sys.modules, "utils.genai_handler", genai)
    monkeypatch.setattr(genai, "_OPENAI_API_KEY", "")
    monkeypatch.setattr(genai, "_NVIDIA_API_KEYS", [])
    monkeypatch.setattr(genai, "is_genai_available", lambda: False)
    monkeypatch.setattr(genai, "_openai_generate", lambda prompt, image=None: "")
    monkeypatch.setattr(genai, "_ollama_generate", lambda prompt: "")


def use_llm(monkeypatch, fake):
    """Turn the LLM on with `fake(prompt) -> str` standing in for gpt-4o-mini."""
    calls = []

    def openai_generate(prompt, image=None):
        calls.append(prompt)
        return fake(prompt)

    monkeypatch.setattr(genai, "_OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(genai, "is_genai_available", lambda: True)
    monkeypatch.setattr(genai, "_openai_generate", openai_generate)
    return calls


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """models/outputs/ in a temp dir; gTTS writes a fake mp3."""
    out = tmp_path / "outputs"
    out.mkdir()
    monkeypatch.setattr(server, "outputs_dir", lambda: out.resolve())
    spoken = []

    def fake_tts(text, tts_lang, path):
        spoken.append((text, tts_lang))
        Path(path).write_bytes(b"ID3fake")

    monkeypatch.setattr(server, "_tts_save", fake_tts)
    return types.SimpleNamespace(dir=out, spoken=spoken)


MARKET = {
    "crop": "rice", "commodity": "Paddy(Dhan)(Common)", "state": "Chhattisgarh", "district": "Raipur",
    "unit": "quintal", "current": {"price": 2150, "as_of": "2026-11-20", "level": "district", "source": "ceda"},
    "msp": 2369, "history": [], "season_band": [], "usual_now": 2200,
    "outlook": {"best_month": None, "typical_change_pct": None, "changes": []},
    "advice": "sell_at_msp", "wait_weeks": None,
    "reasons": [{"key": "reason_below_msp", "vars": {"msp": "2369"}}],
    "best_mandi": {"district": "Durg", "price": 2280}, "data_as_of": "2026-11-20", "sources": [],
}


def weather_payload(crop="rice"):
    return {
        "available": True, "crop": crop, "as_of": "2026-11-30T10:00+05:30", "age_hours": 0.5,
        "location": {"district": "Raipur", "lat": 21.25, "lon": 81.63},
        "days": [{"date": (TODAY + timedelta(days=i)).isoformat(), "rain_mm": mm, "rain_chance": ch,
                  "tmax": 29.0, "tmin": 15.0}
                 for i, (mm, ch) in enumerate([(0, 5), (12.4, 70), (3.0, 40), (0, 10), (0, 0), (0, 0), (0, 0)])],
        "alerts": [{"id": f"{crop}-blast-{TOMORROW}", "crop": crop, "threat": "blast", "type": "disease",
                    "level": "high", "from": TOMORROW, "to": TOMORROW,
                    "reasons": [{"key": "why_humid_nights", "vars": {"days": "2", "from": TOMORROW, "to": TOMORROW}}],
                    "action": {"key": "act_blast", "vars": {"date": TOMORROW}}}],
        "rain": {"past30_mm": 10.0, "normal30_mm": 20.0, "departure_pct": -50, "category": "deficient",
                 "dry_spell": False, "advice": []},
        "irrigation": {"soil": "loam", "stage": "mid", "plan": [], "paddy": False,
                       "next": {"date": TOMORROW, "amount_mm": 32, "litres_per_acre": 129504},
                       "summary": {"key": "irrigate_on", "vars": {"day": TOMORROW, "mm": "32", "litres": "129504"}}},
        "sources": [],
    }


@pytest.fixture
def domain(monkeypatch):
    """Fake utils.market_data / utils.weather_risk / utils.helpline that record their calls."""
    calls = types.SimpleNamespace(market=[], weather=[], helpline=[])
    market_data = types.ModuleType("utils.market_data")

    def get_market_advice(crop, state=None, district=None, *, offline=False):
        calls.market.append((crop, state, district, offline))
        return {**MARKET, "crop": crop, "state": state, "district": district}

    market_data.get_market_advice = get_market_advice
    weather_risk = types.ModuleType("utils.weather_risk")

    def get_weather_advice(crop=None, state=None, district=None, lat=None, lon=None, soil=None, stage=None,
                           *, offline=False):
        calls.weather.append((crop, state, district, offline))
        return weather_payload(crop or "any")

    weather_risk.get_weather_advice = get_weather_advice
    helpline = types.ModuleType("utils.helpline")

    def get_helpline_info(state, district="", lang="en"):
        calls.helpline.append((state, district, lang))
        return {"national": [{"key": "kisan_call_center", "number": "1800-180-1551", "desc": "Kisan Call Center"}],
                "kvk": {"name": "KVK Raipur (IGKV)", "district": "Raipur", "phone": None, "lat": 21.25, "lon": 81.63}}

    helpline.get_helpline_info = get_helpline_info
    for name, mod in {"utils.market_data": market_data, "utils.weather_risk": weather_risk,
                      "utils.helpline": helpline}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    return calls


def make_stream(*, uncertain=False, delay=0.0, calls=None):
    """Mimics main.stream_pipeline for a text-only question: (node, whole_state) per node."""

    def fake_stream(**kw):
        if calls is not None:
            calls.append(kw)
        state = {**kw, "status": "received"}
        for node in ("orchestrator", "knowledge", "compliance", "output"):
            if delay:
                time.sleep(delay)
            if node == "orchestrator":
                state = {**state, "route": "knowledge_first", "detected_crop": "rice"}
            elif node == "knowledge":
                state = {**state, "crop_type": "rice", "disease_prediction": {
                    "label": "unknown" if uncertain else "Rice___Brown_Spot", "confidence": 0.0 if uncertain else 0.8,
                    "source": "text", "top3": []},
                    "treatment": "Spray Endosulfan now. Use mancozeb.",
                    "recommendations": ["रोगी पत्तियों को तोड़कर नष्ट करें", "खेत में पानी भरा न रहने दें"]}
            elif node == "compliance":
                state = {**state, "compliance": {"allowed": True, "violations": [], "disclaimers": []}}
            yield node, state

    return fake_stream


def make_client(stream_fn=None, **kw) -> TestClient:
    return TestClient(server.create_app(stream_fn=stream_fn or make_stream(), mount_classic=False, warmup=False,
                                        **kw))


def ask(client, text, lang="hi", **extra):
    resp = client.post("/api/voice", json={"text": text, "lang": lang, **extra})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"intent", "slots", "reply", "audio", "need", "card", "goto", "context", "ai"}
    return body


RAIPUR = {"state": "Chhattisgarh", "district": "Raipur"}


# ── /api/voice/status ────────────────────────────────────────────────────────
def test_status_without_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    body = make_client().get("/api/voice/status").json()
    assert body == {"stt": False, "llm": False, "tts": True, "stt_model": None, "llm_model": None}


def test_status_with_openai_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_TRANSCRIBE_MODEL", raising=False)
    use_llm(monkeypatch, lambda p: "")
    body = make_client().get("/api/voice/status").json()
    assert body["stt"] is True and body["llm"] is True and body["tts"] is True
    assert body["stt_model"] == "gpt-4o-mini-transcribe"
    assert body["llm_model"] == genai._OPENAI_MODEL


# ── Rules: intents, crops, places ────────────────────────────────────────────
@pytest.mark.parametrize("text,intent", [
    # Hindi (Devanagari)
    ("धान बेचूं या रुकूं?", "market"), ("सोयाबीन का भाव क्या है", "market"), ("कल बारिश होगी क्या", "weather"),
    ("खेत में पानी कब दूं", "water"), ("पत्ते पीले हो रहे हैं", "diagnose"), ("पत्तों की फ़ोटो देखो", "photo"),
    ("फसल बीमा कैसे मिलेगा", "loss"), ("KVK का नंबर बताओ", "helpline"), ("कीड़े से बहुत नुकसान हो रहा है", "diagnose"),
    ("बारिश के बाद पानी दूं क्या", "water"), ("गेहूं में कौन सी खाद डालें", "chat"),
    # Hinglish
    ("dhaan ka bhav kya hai", "market"), ("kal barish hogi kya", "weather"), ("pani kab dena hai", "water"),
    ("patte peele ho rahe hain", "diagnose"),
    # Marathi
    ("कापूस विकू की थांबू", "market"), ("kapus vikava ki thambava", "market"), ("पाऊस कधी पडेल", "weather"),
    ("पिकाला पाणी कधी द्यायचे", "water"), ("पाने पिवळी पडली आहेत", "diagnose"), ("पीक विमा कसा मिळेल", "loss"),
    # Chhattisgarhi
    ("धान ल बेचव कि अगोरव", "market"), ("काली पानी गिरही का", "weather"), ("पाना पिंवरा होवत हे", "diagnose"),
    # English
    ("should I sell my cotton now", "market"), ("will it rain tomorrow", "weather"),
    ("when should I irrigate", "water"), ("brown spots on the leaves", "diagnose"),
    ("check my crop photo", "photo"), ("crop insurance claim", "loss"), ("helpline number please", "helpline"),
    # a few words in the other app languages
    ("நெல் விற்கலாமா", "market"), ("আজ বৃষ্টি হবে?", "weather"), ("ਕਣਕ ਦਾ ਭਾਅ ਕੀ ਹੈ", "market"),
])
def test_rule_intents(text, intent):
    assert vi.rule_parse(text)["intent"] == intent


@pytest.mark.parametrize("text,crop,state,district", [
    ("धान बेचूं", "rice", None, None),
    ("dhaan ka bhav raipur me", "rice", "Chhattisgarh", "Raipur"),
    ("नागपूरला कापसाचा दर", "cotton", "Maharashtra", "Nagpur"),
    ("कांद्याला भाव काय", "onion", None, None),
    ("गेहूँ का भाव पंजाब में", "wheat", "Punjab", None),
    ("दुर्ग में टमाटर", "tomato", "Chhattisgarh", "Durg"),
    ("should I sell my wheat in Nagpur", "wheat", "Maharashtra", "Nagpur"),
    ("भावनगर में बारिश", None, "Gujarat", "Bhavnagar"),  # a place, not "भाव" (price)
    ("मुझे पता नहीं ho gaya", None, None, None),        # "gaya" is not Gaya, Bihar
    ("छत्तीसगढ़ में मक्का", "maize", "Chhattisgarh", None),
    ("நெல் விற்கலாமா", "rice", None, None),
])
def test_crop_and_place_extraction(text, crop, state, district):
    r = vi.rule_parse(text)
    assert (r["crop"], r["state"], r["district"]) == (crop, state, district)
    if text == "भावनगर में बारिश":
        assert r["intent"] == "weather"


def test_match_crop_and_normalisation():
    assert vi.match_crop("Paddy") == "rice" and vi.match_crop("कापूस") == "cotton"
    assert vi.match_crop("gram") is None
    assert vi.tokens("फ़ोटो") == vi.tokens("फोटो") and vi.tokens("DHAAN") == ["dhan"]


# ── Needs and context ────────────────────────────────────────────────────────
def test_need_prompts(outputs, domain):
    client = make_client()
    body = ask(client, "भाव क्या चल रहा है", **RAIPUR)
    assert body["intent"] == "market" and body["need"] == "crop" and body["card"] is None
    assert body["reply"] == vr.PHRASES["hi"]["need_crop"] and domain.market == []
    body = ask(client, "धान बेचूं या रुकूं")
    assert body["need"] == "place" and body["reply"] == vr.PHRASES["hi"]["need_place"]
    assert ask(client, "will it rain", lang="en")["need"] == "place"
    body = ask(client, "फोटो देखो", **RAIPUR)
    assert body["intent"] == "photo" and body["need"] == "photo" and body["goto"] == "check"
    body = ask(client, "पानी कब दूं", lang="mr", **RAIPUR)
    assert body["intent"] == "water" and body["need"] == "crop" and body["reply"] == vr.PHRASES["mr"]["need_crop"]


def test_context_carries_crop_and_place(outputs, domain):
    client = make_client()
    first = ask(client, "धान बेचूं या रुकूं")
    assert first["need"] == "place" and first["context"]["last_intent"] == "market"
    second = ask(client, "रायपुर", context=first["context"])
    assert second["intent"] == "market" and second["need"] is None
    assert domain.market == [("rice", "Chhattisgarh", "Raipur", False)]
    assert second["slots"] == {"crop": "rice", "state": "Chhattisgarh", "district": "Raipur", "problem": None}
    third = ask(client, "और बारिश?", context=second["context"])  # crop and place carried
    assert third["intent"] == "weather" and domain.weather[-1] == ("rice", "Chhattisgarh", "Raipur", False)


def test_place_from_conversation_vs_picker():
    ctx = {"crop": "cotton", "state": "Maharashtra", "district": "Nagpur", "last_intent": "market",
           "picked": {"state": "Chhattisgarh", "district": "Raipur"}}
    same = vi.understand("और बारिश", "hi", context=ctx, **RAIPUR)
    assert (same["slots"]["state"], same["slots"]["district"]) == ("Maharashtra", "Nagpur")
    moved = vi.understand("और बारिश", "hi", context=ctx, state="Chhattisgarh", district="Durg")
    assert (moved["slots"]["state"], moved["slots"]["district"]) == ("Chhattisgarh", "Durg")


# ── Routing to the existing features ─────────────────────────────────────────
def test_market_routed(outputs, domain):
    client = make_client()
    body = ask(client, "धान बेचूं या रुकूं?", **RAIPUR)
    assert body["intent"] == "market" and body["need"] is None and body["goto"] == "market" and body["ai"] is False
    assert domain.market == [("rice", "Chhattisgarh", "Raipur", False)]
    assert body["card"]["type"] == "market" and body["card"]["data"]["current"]["price"] == 2150
    assert "2150" in body["reply"] and "2369" in body["reply"] and "2280" in body["reply"]
    assert "रायपुर" in body["reply"] and "धान" in body["reply"]
    assert len(body["reply"].split()) <= 70
    assert body["context"]["crop"] == "rice" and body["context"]["last_intent"] == "market"
    # the spoken reply is served from /files
    assert body["audio"].startswith("/files/voice_") and body["audio"].endswith(".mp3")
    audio = client.get(body["audio"])
    assert audio.status_code == 200 and audio.headers["content-type"] == "audio/mpeg"
    assert outputs.spoken[-1] == (body["reply"], "hi")


def test_market_marathi_and_chhattisgarhi_voices(outputs, domain):
    client = make_client()
    mr = ask(client, "कापूस विकू की थांबू", lang="mr", state="Maharashtra", district="Nagpur")
    assert domain.market[-1][:3] == ("cotton", "Maharashtra", "Nagpur") and "कापूस" in mr["reply"]
    hne = ask(client, "धान ल बेचव कि अगोरव", lang="hne", **RAIPUR)
    assert hne["intent"] == "market" and "रुपिया" in hne["reply"]
    assert outputs.spoken[-1][1] == "hi"  # Chhattisgarhi is read with the Hindi voice


def test_weather_and_water_routed(outputs, domain):
    client = make_client()
    body = ask(client, "कल बारिश होगी क्या", context={"crop": "rice"}, **RAIPUR)
    assert body["intent"] == "weather" and body["card"]["type"] == "weather" and body["goto"] == "weather"
    assert domain.weather[-1] == ("rice", "Chhattisgarh", "Raipur", False)
    assert body["reply"].startswith("अगले 7 दिन") and "चेतावनी" in body["reply"] and "15" in body["reply"] and "70%" in body["reply"]
    body = ask(client, "when should I water my wheat", lang="en", **RAIPUR)
    assert body["intent"] == "water" and body["card"]["type"] == "weather"
    assert body["reply"].startswith("Wheat: Water tomorrow: about 32 mm")


def test_helpline_and_loss(outputs, domain):
    client = make_client()
    body = ask(client, "KVK का नंबर बताओ", **RAIPUR)
    assert body["intent"] == "helpline" and body["card"]["type"] == "helpline" and body["goto"] == "help"
    assert "1800-180-1551" in body["reply"] and "KVK Raipur" in body["reply"]
    assert domain.helpline == [("Chhattisgarh", "Raipur", "hi")]
    body = ask(client, "फसल बीमा का क्लेम कैसे करें", **RAIPUR)
    assert body["intent"] == "loss" and body["goto"] == "loss" and "14447" in body["reply"]


def test_diagnose_runs_pipeline_text_only(outputs, domain):
    calls = []
    client = make_client(make_stream(calls=calls))
    body = ask(client, "पत्तों पर भूरे धब्बे हैं", context={"crop": "rice"}, **RAIPUR)
    assert body["intent"] == "diagnose" and body["need"] is None and body["goto"] == "check"
    kw = calls[0]
    assert kw["image"] is None and kw["image_bytes"] is None and kw["lang"] == "hi"
    assert kw["user_text"] == "पत्तों पर भूरे धब्बे हैं (rice)" and kw["district"] == "Raipur"
    data = body["card"]["data"]
    assert body["card"]["type"] == "diagnose" and data["diagnosis"]["label"] == "Rice___Brown_Spot"
    assert data["has_image"] is False and data["crop"] == "rice"
    assert "रोगी पत्तियों को तोड़कर नष्ट करें" in body["reply"]  # first safe action, in Hindi
    assert "endosulfan" not in body["reply"].lower()
    assert body["slots"]["problem"]


def test_diagnose_uncertain_asks_for_photo(outputs, domain):
    client = make_client(make_stream(uncertain=True))
    body = ask(client, "my paddy leaves are turning yellow", lang="en", **RAIPUR)
    assert body["intent"] == "diagnose" and body["need"] == "photo"
    assert body["card"]["data"]["diagnosis"]["uncertain"] is True
    assert "photo" in body["reply"].lower()


def test_diagnose_timeout(outputs, domain):
    client = make_client(make_stream(delay=0.5), pipeline_timeout=0.3)
    body = ask(client, "पत्ते पीले हो रहे हैं", **RAIPUR)
    assert body["intent"] == "diagnose" and body["card"] is None and body["need"] == "photo"
    assert body["reply"] == vr.PHRASES["hi"]["diag_failed"]


# ── Unclear, chat, failures ──────────────────────────────────────────────────
def test_unclear_and_bad_bodies(outputs, domain):
    client = make_client()
    body = ask(client, "मेरा नाम राम है")
    assert body["intent"] == "unclear" and body["reply"] == vr.PHRASES["hi"]["unclear"] and body["card"] is None
    assert ask(client, "", lang="mr")["reply"] == vr.PHRASES["mr"]["unclear"]
    resp = client.post("/api/voice", content=b"not json", headers={"content-type": "application/json"})
    assert resp.status_code == 200 and resp.json()["intent"] == "unclear"
    # other languages get the English template, read with the English voice
    assert ask(client, "will it rain", lang="ta")["reply"] == vr.PHRASES["en"]["need_place"]
    assert outputs.spoken[-1][1] == "en"


def test_chat_without_llm(outputs, domain):
    body = ask(make_client(), "गेहूं में कौन सी खाद डालें")
    assert body["intent"] == "chat" and body["reply"] == vr.PHRASES["hi"]["chat_nokey"] and body["ai"] is False


def test_internal_failure_is_a_safe_reply(outputs, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("broken")

    monkeypatch.setattr(vi, "understand", boom)
    body = ask(make_client(), "धान बेचूं", lang="hne", context={"crop": "rice"})
    assert body["intent"] == "unclear" and body["reply"] == vr.PHRASES["hne"]["unclear"]
    assert body["slots"]["crop"] == "rice" and body["audio"]


def test_audio_null_when_tts_fails(outputs, domain, monkeypatch):
    def fail(text, tts_lang, path):
        raise OSError("no network")

    monkeypatch.setattr(server, "_tts_save", fail)
    body = ask(make_client(), "धान बेचूं", **RAIPUR)
    assert body["intent"] == "market" and body["audio"] is None
    assert not list(outputs.dir.glob("voice_*"))


# ── LLM path ─────────────────────────────────────────────────────────────────
def test_llm_json_intent_and_worded_reply(outputs, domain, monkeypatch):
    def fake(prompt):
        if "Return ONLY one JSON object" in prompt:
            return ('```json\n{"intent": "market", "crop": "Paddy", "state": "Chhattisgarh", '
                    '"district": "Raipur", "problem": null}\n```')
        return "रायपुर में धान 2150 रुपये है, MSP 2369 है। सरकारी खरीदी केंद्र पर बेचें।"

    calls = use_llm(monkeypatch, fake)
    body = ask(make_client(), "हमारा माल अभी निकालें या नहीं")  # no keyword the rules know
    assert body["intent"] == "market" and body["ai"] is True
    assert body["slots"] == {"crop": "rice", "state": "Chhattisgarh", "district": "Raipur", "problem": None}
    assert body["reply"] == "रायपुर में धान 2150 रुपये है, MSP 2369 है। सरकारी खरीदी केंद्र पर बेचें।"
    assert len(calls) == 2 and "Facts:" in calls[1] and "2150" in calls[1]


def test_llm_malformed_json_falls_back_to_rules(outputs, domain, monkeypatch):
    use_llm(monkeypatch, lambda p: "Sure! The farmer wants to sell." if "JSON" in p else "")
    body = ask(make_client(), "धान बेचूं या रुकूं", **RAIPUR)
    assert body["intent"] == "market" and body["slots"]["crop"] == "rice"
    assert body["ai"] is False and "2150" in body["reply"]  # template reply


def test_llm_invalid_values_and_invented_numbers(outputs, domain, monkeypatch):
    def fake(prompt):
        if "Return ONLY one JSON object" in prompt:
            return '{"intent": "sell_stuff", "crop": "rice"}'  # not an intent: rules decide
        return "धान का भाव 9999 रुपये है।"  # a number that is not in the facts: rejected

    use_llm(monkeypatch, fake)
    body = ask(make_client(), "धान बेचूं या रुकूं", **RAIPUR)
    assert body["intent"] == "market" and "9999" not in body["reply"] and "2150" in body["reply"]
    assert body["ai"] is False


def test_llm_chat_uses_followup(outputs, monkeypatch):
    use_llm(monkeypatch, lambda p: "")
    seen = []

    def followup(**kw):
        seen.append(kw)
        return "गेहूं में बुवाई के समय DAP डालें।"

    monkeypatch.setattr(genai, "conversational_followup", followup)
    body = ask(make_client(), "गेहूं में कौन सी खाद डालें",
               history=[{"role": "farmer", "content": "नमस्ते"}, {"role": "assistant", "content": "नमस्ते जी"}])
    assert body["intent"] == "chat" and body["ai"] is True and body["reply"] == "गेहूं में बुवाई के समय DAP डालें।"
    assert seen[0]["crop"] == "wheat" and seen[0]["language"] == "hi"
    assert seen[0]["conversation_history"][0] == {"role": "user", "content": "नमस्ते"}


def test_parse_llm_json_repairs():
    assert vi.parse_llm_json('Here:\n```json\n{"intent": "weather",}\n```')["intent"] == "weather"
    assert vi.parse_llm_json("{'intent': 'water'}") == {"intent": "water"}
    assert vi.parse_llm_json("no json at all") is None and vi.parse_llm_json(None) is None
    locs = {"Chhattisgarh": ["Raipur", "Durg"], "Punjab": ["Ludhiana"]}
    v = vi.validate_llm({"intent": "market", "crop": "धान", "state": "Punjab", "district": "Raipur"}, locs)
    assert v["crop"] == "rice" and v["state"] == "Punjab" and v["district"] is None
    assert vi.validate_llm({"intent": "weather", "crop": "gram"}, locs)["crop"] is None


def test_reply_guard():
    assert vr.reply_is_safe("भाव 2150 रुपये", '{"price": 2150}')
    assert not vr.reply_is_safe("भाव 2,999 रुपये", '{"price": 2150}')
    assert not vr.reply_is_safe("Spray endosulfan today", "")
    assert vr.spoken_date(TOMORROW, "hi") == "कल" and vr.spoken_date("2025-10", "en") == "October 2025"


def test_state_named_keeps_picked_district():
    u = vi.understand("छत्तीसगढ़ में धान का भाव", "hi", **RAIPUR)
    assert (u["slots"]["state"], u["slots"]["district"]) == ("Chhattisgarh", "Raipur")
    u = vi.understand("पंजाब में गेहूं का भाव", "hi", **RAIPUR)
    assert (u["slots"]["state"], u["slots"]["district"]) == ("Punjab", None) and u["need"] is None


def test_weather_without_days_is_never_silent():
    empty = {"available": True, "days": [], "alerts": [], "irrigation": {}}
    assert vr.draft_reply("weather", {}, "hi", data=empty)[0] == vr.PHRASES["hi"]["weather_unavailable"]
    assert vr.draft_reply("water", {"crop": "wheat"}, "mr", data=empty)[0] == vr.PHRASES["mr"]["weather_unavailable"]


def test_dose_guard_and_repeat(outputs, domain):
    from utils import voice_replies as vr
    assert vr.asks_dose_up("दवा डबल डाल दूं तो जल्दी असर करेगा?")
    assert vr.asks_dose_up("can I spray double dose of pesticide")
    assert not vr.asks_dose_up("double the price?")
    reply, _ = vr.compose("chat", {}, "hi", question="दवा डबल डाल दूं तो जल्दी असर करेगा?")
    assert "लेबल" in reply and "1800-180-1551" in reply
    client = make_client()
    body = client.post("/api/voice", json={"text": "फिर से बोलो", "lang": "hi", "history": [
        {"role": "farmer", "content": "धान का भाव"}, {"role": "assistant", "content": "रायपुर में धान 2430 रुपये।"}]}).json()
    assert body["intent"] == "repeat" and body["reply"] == "रायपुर में धान 2430 रुपये।"


def test_photo_check_crop_disagreement():
    from agents.vision_agent import _crop_disagrees, _extract_crop_type
    assert _extract_crop_type("pepper,_bell_bacterial_spot") == "pepper"
    assert _crop_disagrees("pepper", "rose") and _crop_disagrees("tomato", "potato")
    assert not _crop_disagrees("pepper", "chilli") and not _crop_disagrees("corn", "maize")
    assert not _crop_disagrees("rice", "paddy") and not _crop_disagrees("tomato", "unknown")


def test_claim_intimation_prefills_what_is_known():
    from datetime import datetime, timedelta, timezone
    from utils.claim_intimation import BLANK, build
    now = datetime(2026, 12, 13, 2, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    m = build(lang="hi", crop="rice", cause="hail", loss_at="2026-12-12", state="Chhattisgarh",
              district="Raipur", lat=21.25, lon=81.63, record_id="FC-1", now=now)
    assert "धान (खरीफ 2026)" in m["text"] and "ओलावृष्टि, 12/12/2026" in m["text"] and "FC-1" in m["text"]
    assert "Hailstorm on 12 Dec 2026" in m["text_en"] and m["text_en"].count(BLANK) == 5
    assert "Crop: Wheat (Rabi 2026-27)" in build(lang="en", crop="wheat", cause="hail", now=now)["text_en"]
    assert build(lang="kn", now=now)["lang"] == "en"


def test_claim_cause_from_farmer_words():
    from utils.claim_intimation import cause_from_words
    assert cause_from_words("ओले से धान खराब") == "hail" and cause_from_words("बाढ़ आ गई") == "heavy_rain"
    assert cause_from_words("कीड़े लग गए") == "pest" and cause_from_words("price?") is None
