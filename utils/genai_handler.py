"""
GenAI Handler — Multi-backend LLM Integration
Priority: NVIDIA API (free) → OpenAI → Local Ollama

Backends:
1. NVIDIA API (build.nvidia.com) — FREE, 1000 calls/day, powerful 70B+ models
2. OpenAI (gpt-4.1-nano by default, OPENAI_MODEL to change) — paid, cheap, text + vision
3. Ollama (local) — Zero rate limits, runs on GPU, good fallback
"""
from __future__ import annotations

import json
import logging
import os
import base64
import io
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

from utils.i18n import lang_name as _lang_name, lang_style_hint as _lang_style_hint

load_dotenv()

logger = logging.getLogger(__name__)

# ═════════════════════════════════════════════════════════════════════════════
# NVIDIA API (PRIMARY — free, powerful, reliable)
# Smart key segregation: Key1=Vision, Key2=Treatment, Key3=General/Followup
# Each task gets a dedicated key → 3000 total calls/day, no interference
# ═════════════════════════════════════════════════════════════════════════════
_NVIDIA_API_KEYS = [
    k.strip() for k in [
        os.getenv("NVIDIA_API_KEY", ""),
        os.getenv("NVIDIA_API_KEY_2", ""),
        os.getenv("NVIDIA_API_KEY_3", ""),
    ] if k.strip()
]
_NVIDIA_KEY_IDX = 0
_NVIDIA_API_KEY = _NVIDIA_API_KEYS[0] if _NVIDIA_API_KEYS else ""
_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

# Task-to-key mapping (segregates load across keys)
_NVIDIA_TASK_KEY = {
    "vision": 0,       # Key 1: Vision identification (90B model)
    "treatment": 1,    # Key 2: Treatment advice (70B model)
    "general": 2,      # Key 3: Follow-up, chat, other
}

logger.info(f"NVIDIA API: {len(_NVIDIA_API_KEYS)} keys loaded for smart rotation")


def _nvidia_generate(prompt: str, image=None, model: str = None, task: str = "general") -> str:
    """Call NVIDIA's free API with smart key segregation. Supports text AND vision."""
    global _NVIDIA_KEY_IDX
    if not _NVIDIA_API_KEYS:
        return ""
    
    # Start with the dedicated key for this task type
    n_keys = len(_NVIDIA_API_KEYS)
    start_idx = _NVIDIA_TASK_KEY.get(task, 2) % n_keys
    
    # Try each key once, starting from the task-dedicated key
    for attempt in range(n_keys):
        key_idx = (start_idx + attempt) % n_keys
        key = _NVIDIA_API_KEYS[key_idx]
        try:
            import urllib.request
            import json as _json

            if model is None:
                model = "meta/llama-3.2-90b-vision-instruct" if image is not None else "meta/llama-3.3-70b-instruct"
            
            if image is not None:
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
                content = [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}}
                ]
            else:
                content = prompt

            payload = _json.dumps({
                "model": model,
                "messages": [{"role": "user", "content": content}],
                "max_tokens": 2048,
                "temperature": 0.4,
            }).encode("utf-8")

            req = urllib.request.Request(
                _NVIDIA_BASE_URL,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                },
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = _json.loads(resp.read().decode())
                text = data["choices"][0]["message"]["content"].strip()
                if text:
                    logger.info(f"NVIDIA API response ({len(text)} chars, model={model.split('/')[-1]}, key={key_idx}, task={task})")
                return text
        except Exception as e:
            logger.warning(f"NVIDIA key {key_idx} failed ({task}): {e}")
            if attempt < n_keys - 1:
                logger.info(f"Rotating to NVIDIA key {(start_idx + attempt + 1) % n_keys}")
                continue
    
    logger.warning(f"All NVIDIA API keys failed for task={task}")
    return ""


# ═════════════════════════════════════════════════════════════════════════════
# OpenAI (SECONDARY — paid per use; gpt-4.1-nano reads images too)
# ═════════════════════════════════════════════════════════════════════════════
_OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
_OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip() or "gpt-4.1-nano"
_OPENAI_BASE_URL = "https://api.openai.com/v1/chat/completions"
_OPENAI_COOLDOWN_UNTIL = 0


def _openai_generate(prompt: str, image=None) -> str:
    """Call OpenAI chat completions. Supports text AND vision. Returns "" on any failure."""
    global _OPENAI_COOLDOWN_UNTIL
    import time
    import urllib.error
    import urllib.request
    import json as _json

    if not _OPENAI_API_KEY or time.time() < _OPENAI_COOLDOWN_UNTIL:
        return ""

    if image is not None:
        buf = io.BytesIO()
        image.convert("RGB").save(buf, format="JPEG", quality=90)
        img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
        ]
    else:
        content = prompt

    payload = _json.dumps({
        "model": _OPENAI_MODEL,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": 2048,
        "temperature": 0.4,
    }).encode("utf-8")
    req = urllib.request.Request(
        _OPENAI_BASE_URL,
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {_OPENAI_API_KEY}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = _json.loads(resp.read().decode())
        text = (data["choices"][0]["message"]["content"] or "").strip()
        if text:
            logger.info(f"OpenAI response ({len(text)} chars, model={_OPENAI_MODEL})")
        return text
    except urllib.error.HTTPError as e:
        if e.code == 429:
            _OPENAI_COOLDOWN_UNTIL = time.time() + 60
            logger.warning("OpenAI rate limited — cooldown 60s")
        else:
            logger.warning(f"OpenAI HTTP {e.code}: {e.read()[:200]!r}")
        return ""
    except Exception as e:
        logger.warning(f"OpenAI generation failed: {e}")
        return ""


# ═════════════════════════════════════════════════════════════════════════════
# Ollama (LOCAL FALLBACK — zero rate limits)
# ═════════════════════════════════════════════════════════════════════════════
def _ollama_generate(prompt: str) -> str:
    """Fallback: use local Ollama for text generation. Zero rate limits."""
    try:
        import urllib.request
        import json as _json

        payload = _json.dumps({
            "model": "llama3.2:3b",
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.7, "num_predict": 500},
        }).encode("utf-8")

        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = _json.loads(resp.read().decode())
            text = data.get("response", "").strip()
            if text:
                logger.info(f"Ollama generated response ({len(text)} chars)")
            return text
    except Exception as e:
        logger.warning(f"Ollama fallback failed: {e}")
        return ""


def _generate(prompt: str, image=None, task: str = "general") -> str:
    """Unified LLM call: NVIDIA → OpenAI → Ollama."""
    # ── 1. Try NVIDIA API first (powerful, free, supports vision) ──────
    if _NVIDIA_API_KEYS:
        result = _nvidia_generate(prompt, image, task=task)
        if result:
            return result

    # ── 2. Try OpenAI (supports images) ────────────────────────────────
    result = _openai_generate(prompt, image)
    if result:
        return result

    # ── 3. Fallback to local Ollama (text only, no images) ─────────────
    if image is None:
        result = _ollama_generate(prompt)
        if result:
            return result

    logger.error("All LLM backends failed (NVIDIA + OpenAI + Ollama)")
    return ""


def generate_text(prompt: str) -> str:
    """One short text completion (voice intent JSON, spoken replies): OpenAI first (gpt-4.1-nano is
    fast, cheap and good at JSON), then NVIDIA, then Ollama. Returns "" on failure."""
    result = _openai_generate(prompt)  # "" without a key
    if result:
        return result
    if _NVIDIA_API_KEYS:
        result = _nvidia_generate(prompt, task="general")
        if result:
            return result
    return _ollama_generate(prompt)


def text_model() -> str:
    """The model generate_text() tries first (the local Ollama one when no key is set)."""
    if _OPENAI_API_KEY:
        return _OPENAI_MODEL
    if _NVIDIA_API_KEYS:
        return "meta/llama-3.3-70b-instruct"
    return "llama3.2:3b"


def is_genai_available() -> bool:
    """Check if any LLM backend is available (NVIDIA, OpenAI, or Ollama)."""
    if _NVIDIA_API_KEYS or _OPENAI_API_KEY:
        return True
    # Check Ollama
    try:
        import urllib.request
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=3)
        return True
    except Exception:
        return False


def generate_treatment_advice(
    disease: str,
    crop: str,
    region: str = "India",
    season: str = "Kharif",
    language: str = "en",
    context: str = "",
) -> str:
    """
    Generate farmer-friendly treatment explanation using the LLM backends.

    Args:
        disease: Detected disease name
        crop: Crop type
        region: Farmer's region
        season: Current crop season
        language: Target language for response
        context: Additional RAG context from knowledge base

    Returns:
        Natural language treatment advice in farmer's language
    """
    if not is_genai_available():
        return ""

    lang_name = _lang_name(language)
    style_hint = _lang_style_hint(language)

    context_section = ""
    if context:
        context_section = f"""
    Reference knowledge from ICAR advisories:
    {context}

    Use the above reference knowledge to provide accurate, specific advice.
    """

    prompt = f"""You are an expert Indian agricultural scientist (Krishi Vigyan Kendra advisor).
    You MUST respond ENTIRELY in {lang_name} language. Every single word must be in {lang_name}.
    {style_hint}

    A farmer in {region}, India has {crop} affected by {disease}.
    Current season: {season}.
    {context_section}
    Give DETAILED advice that a farmer can act on immediately:
    1. 🌿 What disease is this? (explain in simple words, no English jargon)
    2. ⚡ Immediate action to take TODAY
    3. 💊 Exact treatment: Name the specific pesticide/fungicide, dosage per liter of water, spray interval
       - Give 2 options: one chemical, one organic (Neem oil, Trichoderma, Pseudomonas)
    4. 🧪 Exact fertilizer to apply: NPK ratio, urea amount per acre
    5. 🛡️ Prevention for next season
    6. ⏰ When to harvest after treatment (waiting period in days)

    IMPORTANT: Do NOT recommend banned pesticides (Endosulfan, Monocrotophos, Methyl Parathion, Phorate).
    Use ICAR-approved treatments only.

    CRITICAL: Write your ENTIRE response in {lang_name}. NOT in English. Every word in {lang_name}."""

    try:
        result = _generate(prompt, task="treatment")
        if result:
            logger.info(f"Treatment advice generated ({len(result)} chars)")
        return result
    except Exception as e:
        logger.error(f"Treatment advice failed: {e}")
        return ""


def analyze_unknown_crop(image_path: str, language: str = "en") -> dict[str, Any]:
    """
    GenAI Vision fallback for crops not in the trained model.
    Uses a vision LLM (NVIDIA or OpenAI) to analyze any plant disease.

    Args:
        image_path: Path to the crop image
        language: Target language

    Returns:
        Dict with crop, disease, confidence, treatment, is_fallback flag
    """
    if not (_NVIDIA_API_KEYS or _OPENAI_API_KEY):
        return {
            "crop": "unknown",
            "disease": "unknown",
            "confidence": "low",
            "treatment": "Please visit your nearest KVK for diagnosis.",
            "is_fallback": True,
            "source": "genai_unavailable",
        }

    try:
        from PIL import Image as PILImage
        image = PILImage.open(image_path)

        prompt = """You are an expert Indian agricultural scientist.
    Analyze this crop leaf image:
    1. What crop is this?
    2. Is it diseased? If yes, what disease?
    3. How confident are you? (high/medium/low)
    4. What treatment do you recommend for Indian farmers?
    5. What is the severity? (mild/moderate/severe)

    If you cannot identify the crop or disease clearly, say so honestly.
    DO NOT guess if unsure. Recommend the farmer visit their nearest
    KVK (Krishi Vigyan Kendra).

    DO NOT recommend banned pesticides in India (Endosulfan, Monocrotophos, etc.)

    Respond in JSON format ONLY (no markdown):
    {"crop": "...", "disease": "...", "confidence": "high/medium/low", "severity": "mild/moderate/severe", "treatment": "...", "prevention": "..."}"""

        text = _generate(prompt, image=image)

        # Parse JSON from response
        # Handle case where response has markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        result = json.loads(text)
        result["is_fallback"] = True
        result["source"] = "openai_vision"

        logger.info(f"Vision LLM fallback: crop={result.get('crop')}, disease={result.get('disease')}")
        return result

    except json.JSONDecodeError:
        logger.warning("Vision LLM returned non-JSON response, extracting text")
        return {
            "crop": "unknown",
            "disease": "unknown",
            "confidence": "low",
            "treatment": text.strip() or "Visit nearest KVK",
            "is_fallback": True,
            "source": "openai_vision_text",
        }
    except Exception as e:
        logger.error(f"Vision LLM fallback failed: {e}")
        return {
            "crop": "unknown",
            "disease": "analysis_failed",
            "confidence": "low",
            "treatment": "Please visit your nearest Krishi Vigyan Kendra (KVK) for expert diagnosis.",
            "is_fallback": True,
            "source": "genai_error",
            "error": str(e),
        }


def _ollama_vision_analyze(image, prompt: str) -> str:
    """Analyze crop image using vision AI. 
    Priority: NVIDIA 90B Vision → Ollama LLaVA (local).
    
    This is the KEY self-learning feature: the vision model can SEE any image
    and diagnose any crop disease, even crops EfficientNet was never trained on.
    """
    # ── Try NVIDIA Vision first (90B model, extremely accurate) ────────
    if _NVIDIA_API_KEYS:
        result = _nvidia_generate(prompt, image, model="meta/llama-3.2-90b-vision-instruct", task="vision")
        if result:
            logger.info(f"NVIDIA Vision diagnosed ({len(result)} chars)")
            return result

    # ── Fallback to Ollama LLaVA (local, works offline) ────────────────
    try:
        import urllib.request
        import json as _json

        buf = io.BytesIO()
        image.save(buf, format="PNG")
        img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

        payload = _json.dumps({
            "model": "llava:7b",
            "prompt": prompt,
            "images": [img_b64],
            "stream": False,
            "options": {"temperature": 0.3, "num_predict": 500},
        }).encode("utf-8")

        req = urllib.request.Request(
            "http://localhost:11434/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = _json.loads(resp.read().decode())
            text = data.get("response", "").strip()
            if text:
                logger.info(f"Ollama LLaVA vision response ({len(text)} chars)")
            return text
    except Exception as e:
        logger.warning(f"Ollama LLaVA vision failed: {e}")
        return ""


def analyze_unknown_crop_pil(image, language: str = "en") -> dict[str, Any]:
    """
    Vision fallback using PIL Image directly.
    Priority: OpenAI Vision → Ollama LLaVA (local vision) → error fallback.
    """
    vision_prompt = """You are an expert Indian agricultural scientist.
Analyze this crop leaf image:
1. What crop is this?
2. Is it diseased? If yes, what disease?
3. How confident are you? (high/medium/low)
4. What treatment do you recommend for Indian farmers?

If unsure, say so honestly. Recommend visiting nearest KVK.
DO NOT recommend banned pesticides (Endosulfan, Monocrotophos, etc.)

Respond in JSON format ONLY:
{"crop": "...", "disease": "...", "confidence": "high/medium/low", "treatment": "...", "prevention": "..."}"""

    # ── Try OpenAI Vision first ────────────────────────────────────────
    if _OPENAI_API_KEY:
        try:
            text = _openai_generate(vision_prompt, image=image)
            if text:
                if "```json" in text:
                    text = text.split("```json")[1].split("```")[0].strip()
                elif "```" in text:
                    text = text.split("```")[1].split("```")[0].strip()
                result = json.loads(text)
                result["is_fallback"] = True
                result["source"] = "openai_vision"
                logger.info(f"OpenAI Vision: crop={result.get('crop')}, disease={result.get('disease')}")
                return result
        except Exception as e:
            logger.warning(f"OpenAI Vision failed: {e}")

    # ── Fallback: Ollama LLaVA (local vision — can SEE any image) ──────
    try:
        text = _ollama_vision_analyze(image, vision_prompt)
        if text:
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()
            # Try to parse as JSON
            try:
                result = json.loads(text)
            except json.JSONDecodeError:
                # LLaVA sometimes returns plain text — extract key info
                import re
                crop_m = re.search(r'crop["\s:]+([a-zA-Z]+)', text, re.IGNORECASE)
                disease_m = re.search(r'disease["\s:]+([^",}\n]+)', text, re.IGNORECASE)
                result = {
                    "crop": crop_m.group(1).strip() if crop_m else "unknown",
                    "disease": disease_m.group(1).strip() if disease_m else "unknown",
                    "confidence": "medium",
                    "treatment": text[:300],
                }
            result["is_fallback"] = True
            result["source"] = "ollama_llava_vision"
            logger.info(f"LLaVA Vision: crop={result.get('crop')}, disease={result.get('disease')}")
            return result
    except Exception as e:
        logger.warning(f"LLaVA Vision fallback failed: {e}")

    return {
        "crop": "unknown", "disease": "analysis_failed", "confidence": "low",
        "treatment": "Visit nearest KVK.", "is_fallback": True,
        "source": "all_vision_failed",
    }


def generate_audit_narrative(agent_trace: dict, language: str = "en") -> str:
    """
    Generate a professional audit report narrative using LLM.

    Args:
        agent_trace: Dict with all agent results
        language: Target language

    Returns:
        Natural language audit narrative
    """
    if not is_genai_available():
        return ""

    prompt = f"""Write a professional but simple agricultural advisory report based on this analysis:
    {json.dumps(agent_trace, indent=2, default=str)}

    Include:
    - What disease was found and how confident the system is
    - What compliance checks were performed
    - What treatments were recommended and why
    - What was blocked and why (if any)
    - Disclaimer about consulting local KVK

    Keep it under 200 words. Language: {_lang_name(language)}.
    {_lang_style_hint(language)}
    Write in simple language a farmer can understand."""

    try:
        return _generate(prompt)
    except Exception as e:
        logger.error(f"Audit narrative generation failed: {e}")
        return ""


def conversational_followup(
    question: str,
    conversation_history: list[dict],
    crop: str = "",
    disease: str = "",
    language: str = "en",
) -> str:
    """
    Handle follow-up questions with conversation context.

    Args:
        question: Farmer's follow-up question
        conversation_history: List of previous messages
        crop: Current crop context
        disease: Current disease context
        language: Target language

    Returns:
        Contextual follow-up response
    """
    if not is_genai_available():
        return "AI not available. Please consult your local KVK."

    # Build conversation context
    context_lines = []
    for msg in conversation_history[-5:]:  # Last 5 messages
        role = msg.get("role", "system")
        content = msg.get("content", "")
        context_lines.append(f"{role}: {content}")

    context = "\n".join(context_lines)

    prompt = f"""You are an agricultural advisor helping an Indian farmer.
    Current context:
    - Crop: {crop}
    - Disease detected: {disease}

    Previous conversation:
    {context}

    Farmer's new question: {question}

    Give a helpful, simple answer in {_lang_name(language)}.
    {_lang_style_hint(language)}
    Keep it under 100 words.
    Do NOT recommend banned pesticides.
    If unsure, suggest visiting nearest KVK."""

    try:
        result = _generate(prompt)
        return result or "Unable to process. Please consult your local KVK."
    except Exception as e:
        logger.error(f"Conversational followup failed: {e}")
        return "Unable to process question. Please consult your local KVK."


# Export
__all__ = [
    "is_genai_available",
    "generate_text",
    "text_model",
    "generate_treatment_advice",
    "analyze_unknown_crop",
    "analyze_unknown_crop_pil",
    "generate_audit_narrative",
    "conversational_followup",
]
