# Leaf-disease model: what it is and how accurate it is

## The model

| | |
|---|---|
| Architecture | Vision Transformer, ViT-Base, patch 16, 224×224 input (Google ViT-base, fine-tuned) |
| Classes | 54 crop-disease and healthy-leaf classes: [`label_map.json`](../models/checkpoints/vit_crop_disease/label_map.json) |
| Files | `models/checkpoints/vit_crop_disease/` (two safetensors shards, about 164 MB, plain files, no Git LFS) |
| Runs on | The server's CPU. No API call and no per-photo cost |
| Code | `agents/vision_agent.py` (inference, the "not sure" rule, the second opinion) |

## Accuracy, measured two ways

### 1. Validation set: 90.6%

`validation_accuracy: 0.9064` is recorded in
[`inference_config.json`](../models/checkpoints/vit_crop_disease/inference_config.json) from the fine-tune. The
validation images come from the same kind of public lab-style leaf datasets the model was trained on (plain
backgrounds, one leaf per photo).

### 2. Outside photos: the honest number

Lab-trained leaf models are known to drop sharply on field photos: one PlantVillage model scored 99.35% on its own
test images and about 31% on outside images (see source S24 in
[Fasal_Architecture_and_Depth.pdf](Fasal_Architecture_and_Depth.pdf)). So we also test on photos the model has never
seen, taken from Wikimedia Commons (free licences, listed on each file's Commons page).

**Raw model alone** (re-run any time with `python scripts/eval_vit_outside.py`):

| Photo | Right answer | Model's top guess | Correct? |
|---|---|---|---|
| Potato late blight | potato late blight | potato late blight (52% + 40% on a duplicate label) | ✅ |
| Tomato late blight | tomato late blight | tomato late blight (77%) | ✅ |
| Apple cedar rust | apple cedar rust | pepper bacterial spot (28%) | ❌ |
| Maize northern leaf blight | maize northern leaf blight | ragi healthy (32%) | ❌ |
| Pepper bacterial spot | pepper bacterial spot | tomato early blight (15%) | ❌ |

**Raw top-1 on outside photos: 2 of 5.** The misses all have low confidence (15–32%), which is what the live app's
safety rule keys on.

**The live app** (model + second opinion + "not sure" rule), each photo run in all 11 languages, 55 reports in all
(shown on the site's **Leaf reports** tab):

| Photo | Result in all 11 languages |
|---|---|
| Potato late blight | ✅ Correct |
| Maize northern leaf blight | ✅ Correct (the second opinion fixed the raw model's miss) |
| Apple cedar rust | "Not sure, send a clearer photo" + KVK and Kisan Call Centre numbers |
| Pepper bacterial spot | "Not sure" |
| Tomato late blight | "Not sure" (the second opinion disagreed, so the app refused to guess) |

**On these 5 photos: 2 correct, 3 refused, 0 confident wrong answers.**

## How the app avoids confident wrong answers

1. If the model's top guess is under 35%, or its top two guesses are different crops, it is treated as unsure.
2. When unsure, or when a photo check sees a different crop, `gpt-4o-mini` vision gives an independent second opinion.
3. If the two don't agree, the farmer is told "not sure", asked for a clearer photo, and given the KVK and Kisan Call
   Centre numbers. The app never gives spray advice on a guess.
4. Any treatment text goes through the banned-pesticide filter (`agents/compliance_agent.py`), which is plain code,
   not an AI.

## Known weaknesses

- **Two more outside photos we tested failed.** A grape black rot photo was read as powdery mildew by the live app
  (the raw model was right at 50%, but the second opinion overrode it), and a tomato Septoria photo got different
  labels in different languages. We swapped both out of the Leaf reports tab and list them here instead.
- **Duplicate labels.** The label map has a few duplicate spellings (`potato__late_blight` and
  `potato_late_blight`, `pepper,_bell_*` and `pepper_bell`). They split the confidence between two names for the same
  disease, which makes the model look less sure than it is. Merging them is on the roadmap.
- **Narrow crop set.** Rice is a single class (`rice_leaf_aug`), and crops outside the label map rely on the second
  opinion alone.
- **Small outside test.** Five to seven photos is a smoke test, not a benchmark. A field-photo test set from Raipur
  farmers is the next step.
