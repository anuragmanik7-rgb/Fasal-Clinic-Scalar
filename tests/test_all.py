"""
AgriBloom Agentic — Full Integration Test Suite
Tests every feature end-to-end before hackathon submission.
"""
import pytest
import json
import os
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 1: MODEL & ONNX
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.skipif(not (ROOT / "models/checkpoints/efficientnet_b4_indian").exists(),
                    reason="EfficientNet training outputs are not shipped; the app uses the bundled ViT model")
class TestModel:
    """Verify trained model files exist and are valid."""

    def test_model_checkpoint_exists(self):
        path = ROOT / "models/checkpoints/efficientnet_b4_indian/best_model.pth"
        assert path.exists(), "Trained model checkpoint not found!"
        assert path.stat().st_size > 1_000_000, "Model file too small — likely corrupt"

    def test_class_labels_exist(self):
        path = ROOT / "models/checkpoints/efficientnet_b4_indian/class_labels.json"
        assert path.exists()
        labels = json.loads(path.read_text(encoding="utf-8"))
        assert len(labels) == 92, f"Expected 92 classes, got {len(labels)}"

    def test_onnx_model_exists(self):
        path = ROOT / "models/checkpoints/efficientnet_b4_indian/model.onnx"
        assert path.exists(), "ONNX model not found — run export_onnx.py"

    def test_training_curves_exist(self):
        path = ROOT / "models/checkpoints/efficientnet_b4_indian/training_curves.png"
        assert path.exists(), "Training curves not saved"

    def test_model_loads_on_gpu(self):
        import torch
        if not torch.cuda.is_available():
            pytest.skip("No GPU available")
        checkpoint = torch.load(
            str(ROOT / "models/checkpoints/efficientnet_b4_indian/best_model.pth"),
            map_location="cuda:0"
        )
        assert checkpoint["val_acc"] > 90.0, f"Model accuracy too low: {checkpoint['val_acc']}"
        assert checkpoint["num_classes"] == 92


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 2: COMPLIANCE ENGINE (CRITICAL)
# ═══════════════════════════════════════════════════════════════════════════════
class TestComplianceFull:
    """Exhaustive compliance testing — judges will probe this."""

    def test_endosulfan_blocked(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Apply Endosulfan 35% EC", "crop_type": "cotton", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        assert result["compliance"]["allowed"] is False

    def test_monocrotophos_blocked(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Spray Monocrotophos 36% SL", "crop_type": "tomato", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        assert len(result["compliance"]["violations"]) > 0

    def test_methyl_parathion_blocked(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Use Methyl Parathion", "crop_type": "rice", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        assert result["compliance"]["allowed"] is False

    def test_neem_oil_safe(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Neem oil 5ml/L spray", "crop_type": "tomato", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        assert result["compliance"]["allowed"] is True
        assert result["compliance"]["risk_level"] == "low"

    def test_trichoderma_safe(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Trichoderma viride soil application", "crop_type": "wheat", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        assert result["compliance"]["allowed"] is True

    def test_safe_alternatives_provided(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Use Endosulfan for pest control", "crop_type": "cotton", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        assert len(result["compliance"]["safe_alternatives"]) > 0

    def test_audit_trail_complete(self):
        from agents.compliance_agent import run_compliance
        state = {"treatment": "Apply Mancozeb 75% WP", "crop_type": "tomato", "lang": "en", "user_text": "", "recommendations": []}
        result = run_compliance(state)
        audit = result["compliance"]["audit_log"]
        assert len(audit) >= 3

    def test_multilingual_disclaimers(self):
        from agents.compliance_agent import run_compliance
        for lang in ["en", "hi", "kn", "te", "ta"]:
            state = {"treatment": "Neem oil spray", "crop_type": "rice", "lang": lang, "user_text": "", "recommendations": []}
            result = run_compliance(state)
            assert len(result["compliance"]["disclaimers"]) > 0

    def test_banned_db_has_46_entries(self):
        path = ROOT / "compliance/banned_pesticides.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data["banned_for_manufacture_import_use"]) >= 46

    def test_mrl_limits_present(self):
        path = ROOT / "compliance/mrl_limits.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data["mrl_limits"]) >= 10


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 3: MULTILINGUAL & LANGUAGE DETECTION
# ═══════════════════════════════════════════════════════════════════════════════
class TestMultilingual:
    """Test all 10 language support."""

    def test_kannada_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("ನನ್ನ ಬೆಳೆ ಹಾನಿಯಾಗಿದೆ") == "kn"

    def test_hindi_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("मेरी फसल खराब हो रही है") == "hi"

    def test_telugu_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("నా పంట దెబ్బతిన్నది") == "te"

    def test_tamil_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("என் பயிர் பாதிக்கப்பட்டது") == "ta"

    def test_bengali_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("আমার ফসল নষ্ট হচ্ছে") == "bn"

    def test_punjabi_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("ਮੇਰੀ ਫਸਲ ਖਰਾਬ ਹੋ ਰਹੀ ਹੈ") == "pa"

    def test_gujarati_detection(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("મારો પાક બગડી રહ્યો છે") == "gu"

    def test_english_default(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("My crop is damaged") == "en"

    def test_empty_text_default(self):
        from agents.orchestrator_agent import _detect_language
        assert _detect_language("") == "en"


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 4: IMAGE VALIDATION
# ═══════════════════════════════════════════════════════════════════════════════
class TestImageValidation:
    """Test image validator edge cases."""

    def test_none_rejected(self):
        from utils.image_validator import validate_image
        assert validate_image(None)["is_valid"] is False

    def test_tiny_image_rejected(self):
        from utils.image_validator import validate_image
        tiny = Image.new("RGB", (30, 30), (0, 128, 0))
        assert validate_image(tiny)["is_valid"] is False

    def test_valid_green_image_accepted(self):
        from utils.image_validator import validate_image
        # Create a green leaf-like image
        img = Image.new("RGB", (300, 300), (34, 139, 34))
        result = validate_image(img)
        assert result["is_valid"] is True


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 5: ORCHESTRATOR ROUTING
# ═══════════════════════════════════════════════════════════════════════════════
class TestRouting:
    """Test request routing logic."""

    def test_image_routes_to_vision(self):
        from agents.orchestrator_agent import run_orchestrator
        state = {"image": Image.new("RGB", (224, 224)), "user_text": ""}
        result = run_orchestrator(state)
        assert result["route"] == "vision_first"

    def test_text_routes_to_knowledge(self):
        from agents.orchestrator_agent import run_orchestrator
        state = {"image": None, "user_text": "What is the price of rice?"}
        result = run_orchestrator(state)
        assert result["route"] == "knowledge_first"

    def test_crop_detection_cotton(self):
        from agents.orchestrator_agent import _detect_crop_from_text
        assert _detect_crop_from_text("My cotton leaves have spots") == "cotton"

    def test_crop_detection_rice(self):
        from agents.orchestrator_agent import _detect_crop_from_text
        assert _detect_crop_from_text("paddy field disease") == "rice"

    def test_crop_detection_hindi(self):
        from agents.orchestrator_agent import _detect_crop_from_text
        assert _detect_crop_from_text("मेरे कापूस में कीड़े") == "cotton"


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 6: KNOWLEDGE BASE
# ═══════════════════════════════════════════════════════════════════════════════
class TestKnowledgeBase:
    """Test knowledge base integrity."""

    def test_diseases_complete(self):
        path = ROOT / "knowledge_base/crop_diseases.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data["diseases"]) >= 8

    def test_every_disease_has_treatment(self):
        path = ROOT / "knowledge_base/crop_diseases.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for name, disease in data["diseases"].items():
            assert "treatment" in disease or "organic_treatment" in disease, f"{name} missing treatment"


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 7: UNIQUE FEATURES
# ═══════════════════════════════════════════════════════════════════════════════
class TestUniqueFeatures:
    """Test crop calendar, fertilizer calculator, helpline."""

    def test_fertilizer_calculator(self):
        from utils.fertilizer_calc import calculate_fertilizer
        result = calculate_fertilizer("rice", 2.0, "medium")
        assert result["available"] is True
        assert result["products"]["urea_kg"] > 0
        assert result["estimated_cost_rs"] > 0

    def test_fertilizer_unknown_crop(self):
        from utils.fertilizer_calc import calculate_fertilizer
        result = calculate_fertilizer("dragon_fruit", 1.0)
        assert result["available"] is False

    def test_crop_calendar(self):
        from utils.crop_calendar import get_crop_advisory
        result = get_crop_advisory("rice")
        assert result["available"] is True
        assert result["sowing_period"] != ""

    def test_seasonal_warning(self):
        from utils.crop_calendar import get_seasonal_warning
        result = get_seasonal_warning("cotton")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_helpline_numbers(self):
        from utils.helpline import get_helplines
        lines = get_helplines("en")
        assert len(lines) >= 3
        assert any("1800" in h["number"] for h in lines)

    def test_nearest_kvk(self):
        from utils.helpline import get_nearest_kvk
        result = get_nearest_kvk("Karnataka", "Davangere")
        assert result["found"] is True


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 8: GENAI HANDLER
# ═══════════════════════════════════════════════════════════════════════════════
class TestGenAI:
    """Test LLM backend integration (NVIDIA / OpenAI / Ollama)."""

    def test_genai_availability(self):
        from utils.genai_handler import is_genai_available
        result = is_genai_available()
        assert isinstance(result, bool)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GROUP 9: CHHATTISGARHI (hne) + LANGUAGE REGISTRY
# ═══════════════════════════════════════════════════════════════════════════════
def _has_devanagari(text: str) -> bool:
    return any(0x0900 <= ord(ch) <= 0x097F for ch in text)


class TestChhattisgarhi:
    """Chhattisgarhi is a first-class language across registry, agents and helpers."""

    def test_registry_order_and_shape(self):
        from utils.i18n import LANGUAGES, get_language, lang_name
        assert [l["code"] for l in LANGUAGES] == ["en", "hi", "hne", "mr", "bn", "or", "pa", "gu", "kn", "te", "ta"]
        for lang in LANGUAGES:
            assert set(lang) == {"code", "name", "native", "script", "tts", "whisper", "translate"}
        hne = get_language("hne")
        assert (hne["name"], hne["native"], hne["script"]) == ("Chhattisgarhi", "छत्तीसगढ़ी", "Devanagari")
        assert (hne["tts"], hne["whisper"], hne["translate"]) == ("hi", "hi", "hi")
        assert get_language("xx")["code"] == "en"
        assert "Chhattisgarhi" in lang_name("hne") and "Devanagari" in lang_name("hne")
        assert lang_name("unknown") == "English"

    def test_web_strings_complete(self):
        import re
        from utils.i18n import LANGUAGES, WEB_STRINGS
        en = WEB_STRINGS["en"]
        placeholders = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
        assert set(WEB_STRINGS) == {l["code"] for l in LANGUAGES}
        for code, strings in WEB_STRINGS.items():
            assert set(strings) == set(en), f"{code}: key mismatch {set(en) ^ set(strings)}"
            for key, text in strings.items():
                assert text.strip(), f"{code}.{key} is empty"
                assert placeholders(text) == placeholders(en[key]), f"{code}.{key} placeholders differ"
        assert _has_devanagari(WEB_STRINGS["hne"]["hero_title"])

    def test_orchestrator_keeps_hne(self):
        from agents.orchestrator_agent import SUPPORTED_LANGUAGES, run_orchestrator
        assert "hne" in SUPPORTED_LANGUAGES
        result = run_orchestrator({"user_text": "मोर धान के पाना म भूरा दाग हवय", "user_language": "hne"})
        assert result["lang"] == "hne"
        assert result["detected_crop"] == "rice"
        # Devanagari auto-detection still gives Hindi when nothing was chosen
        assert run_orchestrator({"user_text": "मेरी फसल", "user_language": "en"})["lang"] == "hi"

    def test_output_formats_chhattisgarhi(self):
        from agents.output_agent import DISEASE_NAMES, RESPONSE_TEMPLATES, _format_response
        assert set(RESPONSE_TEMPLATES["hne"]) == set(RESPONSE_TEMPLATES["en"])
        assert all("hne" in names for names in DISEASE_NAMES.values())
        state = {
            "disease_prediction": {"label": "tomato_late_blight", "confidence": 0.91},
            "knowledge": {"weather": {"temp_c": 30, "rain_mm": 2}, "market": {"modal_price": 1800, "mandi": "Raipur"},
                          "agronomy": {"severity": "critical", "yield_loss_range": "70-100%"}},
            "recommendations": [], "treatment": "", "compliance": {"allowed": True, "disclaimers": []},
        }
        text = _format_response(state, "hne")
        assert _has_devanagari(text) and "कतका पक्का" in text and "पताल" in text
        uncertain = _format_response({"disease_prediction": {"label": "unknown"}}, "hne")
        assert _has_devanagari(uncertain) and "पाना" in uncertain

    def test_tts_maps_hne_to_hi(self, tmp_path, monkeypatch):
        import agents.output_agent as out
        assert out.LANGUAGE_MAP["hne"] == "hi"
        used = {}

        class FakeTTS:
            def __init__(self, text, lang, slow=False):
                used["lang"] = lang

            def save(self, path):
                Path(path).write_bytes(b"ID3")

        monkeypatch.setattr(out, "gTTS", FakeTTS)
        path = out._generate_voice("मोर फसल बने हवय", "hne", tmp_path)
        assert used["lang"] == "hi" and path.suffix == ".mp3"

    def test_language_tables_have_hne(self):
        from agents.compliance_agent import DISCLAIMERS
        from agents.knowledge_agent import WEATHER_RECOMMENDATIONS
        from agents.vision_agent import DISEASE_TREATMENTS
        from utils.helpline import HELPLINES
        from utils.image_validator import VALIDATION_MESSAGES
        assert all("hne" in msgs for msgs in WEATHER_RECOMMENDATIONS.values())
        assert all("hne" in msgs for msgs in VALIDATION_MESSAGES.values())
        assert all("hne" in msgs for msgs in DISEASE_TREATMENTS.values())
        assert len(DISCLAIMERS["hne"]) == len(DISCLAIMERS["en"])
        assert set(HELPLINES["hne"]) == set(HELPLINES["en"])

    def test_helpline_info_chhattisgarh(self):
        from utils.helpline import format_helpline_card, get_helpline_info
        info = get_helpline_info("Chhattisgarh", "Jagdalpur", "hne")
        assert info["kvk"]["district"] == "Jagdalpur"
        assert set(info["kvk"]) == {"name", "district", "phone", "lat", "lon"}
        kcc = next(h for h in info["national"] if h["key"] == "kisan_call_center")
        assert kcc["number"] == "1800-180-1551" and _has_devanagari(kcc["desc"])
        # State match is case-insensitive; a district without its own KVK gets the closest one
        assert get_helpline_info("chhattisgarh", "Raipur")["kvk"]["name"].startswith("KVK Raipur")
        assert get_helpline_info("Karnataka", "Tumkur")["kvk"]["district"] == "Bengaluru"
        # Unknown state -> no KVK; untranslated language -> English descriptions
        assert get_helpline_info("Atlantis", "", "ta")["kvk"] is None
        assert get_helpline_info("Kerala", "", "ta")["national"][0]["desc"].startswith("Kisan")
        assert "1800-180-1551" in format_helpline_card("Chhattisgarh", "Durg", "hne")

    def test_locations_include_chhattisgarh(self):
        from utils.locations import DISTRICT_COORDS, INDIAN_LOCATIONS, get_coords
        districts = INDIAN_LOCATIONS["Chhattisgarh"]
        assert {"Raipur", "Bilaspur", "Durg", "Jagdalpur", "Ambikapur", "Janjgir-Champa", "Kanker"} <= set(districts)
        for state, names in INDIAN_LOCATIONS.items():
            for name in names:
                assert name in DISTRICT_COORDS, f"{state}/{name} has no coordinates"
                lat, lon = DISTRICT_COORDS[name]
                assert 6 < lat < 37 and 68 < lon < 98, f"{name} outside India"
        assert get_coords("Raipur") == (21.25, 81.63)
        assert get_coords("raipur") == (21.25, 81.63)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])


class TestBlockedChemicalResponse:
    """A banned chemical must produce a compliance alert, not a crash (violations are dicts)."""

    def test_blocked_response_names_the_chemical(self):
        from agents.output_agent import _format_response
        state = {
            "compliance": {"allowed": False, "violations": [{"chemical": "Endosulfan", "status": "banned"}]},
            "lang": "en",
        }
        text = _format_response(state, "en")
        assert "Endosulfan" in text
