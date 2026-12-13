"""Run the bundled ViT on the outside (non-PlantVillage) leaf photos in web/static/samples.

Usage (from the repo root):  python scripts/eval_vit_outside.py
Prints the raw model's top-3 for each photo. This is the model alone, before the
second-opinion check and the "not sure" rule that the live app adds (see docs/MODEL.md).
"""
import sys
from pathlib import Path

import torch
from PIL import Image
from transformers import ViTForImageClassification, ViTImageProcessor

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "checkpoints" / "vit_crop_disease"
IMAGES = ROOT / "web" / "static" / "samples"
TRUTH = {
    "apple_cedar_rust": "apple_cedar_apple_rust",
    "maize_northern_blight": "maize_(maize)_northern_leaf_blight",
    "pepper_bacterial_spot": "pepper,_bell_bacterial_spot",
    "potato_late_blight": "potato_late_blight",
    "tomato_late_blight": "tomato_late_blight",
}


def norm(label: str) -> str:
    # The label map has a few duplicate spellings (e.g. potato__late_blight / potato_late_blight).
    return label.replace("__", "_").replace("(maize)_", "").replace(",", "").lower()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    proc = ViTImageProcessor.from_pretrained(MODEL)
    model = ViTForImageClassification.from_pretrained(MODEL).eval()
    right = 0
    for stem, truth in TRUTH.items():
        image = Image.open(IMAGES / f"{stem}.jpg").convert("RGB")
        with torch.no_grad():
            probs = model(**proc(images=image, return_tensors="pt")).logits.softmax(-1)[0]
        conf, idx = probs.topk(3)
        top = [(model.config.id2label[int(i)], round(float(c), 3)) for c, i in zip(conf, idx)]
        ok = norm(top[0][0]) == norm(truth)
        right += ok
        print(f"{'OK  ' if ok else 'MISS'} {stem:24s} truth={truth:38s} top3={top}")
    print(f"\nRaw model top-1 on outside photos: {right}/{len(TRUTH)}")


if __name__ == "__main__":
    main()
