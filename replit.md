# Fasal Clinic on Replit — instructions for the Replit Agent and the owner

Fasal Clinic is complete and tested. **Do not regenerate the app, rewrite the UI, change the AI prompts, or retrain/replace the model.**
Replit work is limited to: import, secrets, startup, publishing and verification. The full guide is `docs/DEPLOY_REPLIT.md`.

## What this is
- FastAPI app `web/server.py`: the React page at `/` (prebuilt in `web/static/index.html`, no Node build needed), the API at `/api`, the classic Gradio UI at `/classic`.
- Crop-disease model: `models/checkpoints/vit_crop_disease/` (ViT, 54 classes). The weights are two fp16 shards in the repo (`model-0000{1,2}-of-00002.safetensors` + `model.safetensors.index.json`, each under 95 MB, no Git LFS); the loader converts them to fp32. Tested: same top-1 answer as the original fp32 model on 49/49 test images. Do not delete or "fix" them.
- AI: OpenAI `gpt-4.1-nano` (advice, follow-ups, photo fallback) and `gpt-4o-mini-transcribe` (voice notes). Weather (Open-Meteo) and mandi prices (CEDA) need no key.

## Run
- Run button: installs once via `scripts/replit_build.sh` (CPU-only torch, then `requirements-local.txt`; it never uses `requirements.txt`, which pulls CUDA torch), then serves on port 8000.
- First start takes a few minutes for the install; each later start loads the model in about 20 s.
- `.replit` turns off the package guesser on purpose: it would install the 2.5 GB CUDA torch. Don't re-enable it.

## Secrets (Tools → Secrets, and again under Publishing → Adjust settings → Production app secrets)
| Key | Value |
| --- | --- |
| `OPENAI_API_KEY` | **required**: owner's OpenAI key. Without it the app still diagnoses photos with its own model but gives no AI advice and no voice input |
| `OPENAI_MODEL` | optional; default `gpt-4.1-nano` |
| `OPENAI_TRANSCRIBE_MODEL` | optional; default `gpt-4o-mini-transcribe` |
| `NVIDIA_API_KEY`, `NVIDIA_API_KEY_2`, `NVIDIA_API_KEY_3` | optional: if set, NVIDIA's API is tried before OpenAI |
| `OPENWEATHER_API_KEY` | optional; Open-Meteo works without a key |
| `AGRIBLOOM_OFFLINE_DEFAULT` | optional: `false` (default) |

Do **not** set `AGRIBLOOM_VISION_MODEL_DIR` (that folder doesn't exist; the app finds the ViT model by itself).

## Publish checklist
1. Deploy as a **Reserved VM** (`.replit` sets `deploymentTarget = "gce"`), Shared 0.5 vCPU / 2 GB or larger, not Autoscale: Autoscale sleeps and every wake-up reloads torch and the model.
2. Build: `bash scripts/replit_build.sh`. Run: `python -m uvicorn web.server:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}` (both already in `.replit`).
3. Check the deploy log shows `Uvicorn running on http://0.0.0.0:8000` and `ViT loaded: 54 classes`.
4. Open the public URL once and wait ~30 s before judges arrive.
5. Check: `/api/meta` returns JSON; on the page, upload a leaf photo (Check crop), open Weather & water and Sell or wait for Chhattisgarh → Raipur, and try the mic button (needs `OPENAI_API_KEY`).
6. Known limit: crop-loss PDFs use a Windows font; on Linux, Hindi/Marathi text in the PDF may show as boxes. The web page itself is fine.

Do not run deletion or reset commands, and do not commit `.env` or any key.
