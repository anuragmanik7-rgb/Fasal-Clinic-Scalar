"""
Fasal Clinic - Main Entry Point
Multi-Agent Agricultural Advisory System using LangGraph

This module orchestrates the 5-agent pipeline:
1. Orchestrator - Routes requests and manages session
2. Vision - Crop disease detection using ViT
3. Knowledge - Weather, market, and agronomic data
4. Compliance - FSSAI/ICAR regulatory checks
5. Output - Multilingual voice and visual response
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterator, TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, StateGraph

# Add project root to path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Import agents
from agents.compliance_agent import run_compliance
from agents.knowledge_agent import run_knowledge
from agents.orchestrator_agent import run_orchestrator
from agents.output_agent import run_output
from agents.vision_agent import run_vision

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("agribloom.log", mode="a", encoding="utf-8"),
    ],
)
logger = logging.getLogger("agribloom")


# Use plain dict for state — avoids Gradio schema parser issues with TypedDict
AgriState = dict


def _route_after_orchestrator(state: AgriState) -> str:
    """
    Determines which agent to invoke after orchestration.

    Routes to:
    - "vision" if an image is provided
    - "knowledge" for text-only queries
    """
    route = state.get("route", "vision")
    logger.debug(f"Routing decision: {route}")
    return route


def build_graph() -> Any:
    """
    Build the LangGraph state machine for the agent pipeline.

    Pipeline flow:
    orchestrator -> (vision | knowledge) -> knowledge -> compliance -> output -> END
    """
    logger.info("Building Fasal Clinic agent graph...")

    graph = StateGraph(AgriState)

    # Add all agent nodes
    graph.add_node("orchestrator", run_orchestrator)
    graph.add_node("vision", run_vision)
    graph.add_node("knowledge", run_knowledge)
    graph.add_node("compliance", run_compliance)
    graph.add_node("output", run_output)

    # Set entry point
    graph.set_entry_point("orchestrator")

    # Add conditional routing from orchestrator
    graph.add_conditional_edges(
        "orchestrator",
        _route_after_orchestrator,
        {
            "vision_first": "vision",
            "vision": "vision",
            "knowledge_first": "knowledge",
            "knowledge": "knowledge",
        },
    )

    # Linear flow for remaining agents
    graph.add_edge("vision", "knowledge")
    graph.add_edge("knowledge", "compliance")
    graph.add_edge("compliance", "output")
    graph.add_edge("output", END)

    compiled = graph.compile()
    logger.info("Agent graph compiled successfully")

    return compiled


# Build graph at module load time
GRAPH = build_graph()


def _build_initial_state(
    image: Any = None,
    image_path: str | None = None,
    user_text: str = "",
    user_language: str = "en",
    lang: str | None = None,
    offline: bool = False,
    lat: float = 17.3850,
    lon: float = 78.4867,
    allow_path_hints: bool = False,
    model_dir: str | None = None,
    image_bytes: bytes | None = None,
    state_name: str = "",
    district: str = "",
    device_location: dict[str, float] | None = None,
) -> AgriState:
    """Initial graph state shared by run_pipeline and stream_pipeline."""
    # Normalize language code
    effective_lang = lang or user_language or "en"

    initial_state: AgriState = {
        "image": image,
        "image_path": image_path or "",
        "user_text": user_text,
        "user_language": effective_lang,
        "lang": effective_lang,
        "offline": offline,
        "lat": lat,
        "lon": lon,
        "chat_history": [],
        "status": "received",
        "allow_path_hints": allow_path_hints,
        "model_dir": model_dir or "",
        # Raw upload bytes (EXIF GPS/time for the crop-loss record), farm location, device GPS
        "image_bytes": image_bytes,
        "state_name": state_name or "",
        "district": district or "",
        "device_location": device_location,
    }

    logger.info(
        f"Pipeline started: lang={effective_lang}, offline={offline}, "
        f"has_image={image is not None}, text_len={len(user_text)}"
    )
    return initial_state


def run_pipeline(
    image: Any = None,
    image_path: str | None = None,
    user_text: str = "",
    user_language: str = "en",
    lang: str | None = None,
    offline: bool = False,
    lat: float = 17.3850,
    lon: float = 78.4867,
    allow_path_hints: bool = False,
    model_dir: str | None = None,
    image_bytes: bytes | None = None,
    state_name: str = "",
    district: str = "",
    device_location: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    Run the Fasal Clinic multi-agent pipeline.

    Args:
        image: PIL Image of crop leaf (optional)
        image_path: Path to image file (optional)
        user_text: User's text query
        user_language: Language code (en, hi, kn, te, ta)
        lang: Alternative language code parameter
        offline: Use offline mode (ONNX + cached data)
        lat: Latitude for location-based services
        lon: Longitude for location-based services
        allow_path_hints: Allow filename-based class hints (for demos)
        model_dir: Custom model directory path
        image_bytes: Raw uploaded photo (keeps EXIF for the crop-loss record)
        state_name: Farm state (utils/locations.py name), for mandi prices
        district: Farm district, for mandi prices and the loss record's fallback location
        device_location: {"lat", "lon", "accuracy"} from the farmer's phone, if shared

    Returns:
        Final state dictionary with all outputs
    """
    start_time = time.time()

    initial_state = _build_initial_state(
        image=image,
        image_path=image_path,
        user_text=user_text,
        user_language=user_language,
        lang=lang,
        offline=offline,
        lat=lat,
        lon=lon,
        allow_path_hints=allow_path_hints,
        model_dir=model_dir,
        image_bytes=image_bytes,
        state_name=state_name,
        district=district,
        device_location=device_location,
    )

    try:
        # Invoke the graph
        final_state = GRAPH.invoke(initial_state)

        elapsed = time.time() - start_time
        final_status = final_state.get("status", "unknown")

        logger.info(
            f"Pipeline completed: status={final_status}, "
            f"elapsed={elapsed:.2f}s"
        )

        # Add timing to state
        final_state["elapsed_seconds"] = elapsed

        return final_state

    except Exception as e:
        elapsed = time.time() - start_time
        logger.error(f"Pipeline failed after {elapsed:.2f}s: {e}", exc_info=True)

        # Return error state
        return {
            **initial_state,
            "status": "error",
            "error": str(e),
            "elapsed_seconds": elapsed,
            "final_response": f"Error: {str(e)}",
        }


def stream_pipeline(
    image: Any = None,
    image_path: str | None = None,
    user_text: str = "",
    user_language: str = "en",
    lang: str | None = None,
    offline: bool = False,
    lat: float = 17.3850,
    lon: float = 78.4867,
    allow_path_hints: bool = False,
    model_dir: str | None = None,
    image_bytes: bytes | None = None,
    state_name: str = "",
    district: str = "",
    device_location: dict[str, float] | None = None,
) -> Iterator[tuple[str, dict[str, Any]]]:
    """
    Run the pipeline node by node (same arguments as run_pipeline).

    Yields (node_name, state_so_far) as each LangGraph node finishes; the
    last state yielded (after "output") is the final state. Unlike
    run_pipeline, exceptions propagate to the caller instead of being turned
    into an error state.
    """
    start_time = time.time()
    state = _build_initial_state(
        image=image,
        image_path=image_path,
        user_text=user_text,
        user_language=user_language,
        lang=lang,
        offline=offline,
        lat=lat,
        lon=lon,
        allow_path_hints=allow_path_hints,
        model_dir=model_dir,
        image_bytes=image_bytes,
        state_name=state_name,
        district=district,
        device_location=device_location,
    )
    try:
        for chunk in GRAPH.stream(state, stream_mode="updates"):
            for node, update in chunk.items():
                if node.startswith("__"):  # e.g. __interrupt__
                    continue
                if isinstance(update, dict):
                    # Nodes return the whole state; merging also tolerates partial updates.
                    state = {**state, **update}
                yield node, state
    except Exception as e:
        logger.error(
            f"Pipeline stream failed after {time.time() - start_time:.2f}s: {e}",
            exc_info=True,
        )
        raise
    logger.info(
        f"Pipeline stream completed: status={state.get('status', 'unknown')}, "
        f"elapsed={time.time() - start_time:.2f}s"
    )


def main(argv: list[str] | None = None) -> None:
    """Main entry point.

    python main.py            -> FastAPI server (new UI at /, classic UI at /classic)
    python main.py --classic  -> classic Gradio UI only (honours AGRIBLOOM_SHARE)
    """
    import argparse

    parser = argparse.ArgumentParser(description="Fasal Clinic")
    parser.add_argument(
        "--classic", action="store_true",
        help="launch only the classic Gradio UI (old behaviour)",
    )
    args = parser.parse_args(argv)

    logger.info("=" * 60)
    logger.info("Fasal Clinic - Starting Application")
    logger.info("=" * 60)

    # Check GPU availability
    try:
        import torch
        if torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
            gpu_mem = torch.cuda.get_device_properties(0).total_memory / 1e9
            logger.info(f"GPU detected: {gpu_name} ({gpu_mem:.1f} GB)")
        else:
            logger.warning("No GPU detected - running on CPU")
    except ImportError:
        logger.warning("PyTorch not available")

    if args.classic:
        # Launch the classic Gradio UI on its own
        from ui.app import launch_app
        launch_app(run_pipeline)
        return

    import uvicorn

    from web.server import create_app

    port = int(os.getenv("PORT", "7860"))
    app = create_app(stream_fn=stream_pipeline, run_fn=run_pipeline)
    logger.info(f"Serving Fasal Clinic on http://127.0.0.1:{port}/  (classic UI: /classic/)")
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
