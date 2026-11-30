# Fasal Clinic: hosting on Replit

How to put the FastAPI web app (`web/server.py`: the React page at `/`, the API at `/api`, the classic Gradio UI at
`/classic`) on a public Replit URL. Prices and limits checked on 2026-10-31; see section 7 for sources.

## 1. Before you import

- **The code is on GitHub** at `anuragmanik7-rgb/fasal-clinic` (private). Push changes there, never to `Sak3th2004/...`.
- **The model comes with the import.** It is in the repo as two fp16 shards (`model-0000{1,2}-of-00002.safetensors`,
  each under 95 MB, no Git LFS), so GitHub and ZIP imports both get it; the build checks their SHA-256.
- Older checkouts kept a single `models/checkpoints/vit_crop_disease/model.safetensors` (343 MB) in Git LFS. If the
  shards are missing and that file arrives as a ~130-byte pointer, or not at all, the build downloads it and checks
  its SHA-256. It tries, in order: a `MODEL_URL` Secret, this repo if public, then the original public AgriBloom repo,
  which has the identical file.
- **Frontend is prebuilt.** `web/static/index.html` (one 550 KB file) is served as is. Replit needs no Node build;
  rebuild it locally (see README) and push when the UI changes.

## 2. Import and install

1. Import one of two ways:
   - **ZIP:** replit.com/import → **ZIP**, upload `fasal-clinic-replit.zip` (about 1.3 MB, no model inside; the limit
     is 200 MB). It is the repo's files from `git archive`, without `.git`.
   - **GitHub:** replit.com/import → **GitHub**, connect your account, pick the repo. Rapid import
     (`https://replit.com/github.com/<you>/<repo>`) only works for public repos.
2. **Press Run.** The first run calls `scripts/replit_build.sh`, which takes a few minutes:
   - CPU-only torch + torchvision (`--index-url https://download.pytorch.org/whl/cpu`)
   - `requirements-local.txt` (not `requirements.txt`: that one pulls CUDA torch, whisper and onnxruntime-gpu)
   - the model: `git lfs pull` if there is a `.git`, else a download; it stops with an error if the SHA-256 is wrong
3. The Webview shows the farm page. `/api/meta` should return JSON.

## 3. Secrets

Add them in the **Secrets** tool. Then check them under **Publishing → Adjust settings → Production app secrets**:
Replit's docs say production secrets live there and don't promise that the workspace values carry over.

| Secret | Needed | What for |
|---|---|---|
| `OPENAI_API_KEY` | yes | AI advice and speech-to-text (`/api/transcribe`) |
| `OPENAI_MODEL` | no | default `gpt-4.1-nano` |
| `OPENAI_TRANSCRIBE_MODEL` | no | default `gpt-4o-mini-transcribe` |
| `NVIDIA_API_KEY` (`_2`, `_3`) | no | NVIDIA fallback models |
| `OPENWEATHER_API_KEY` | no | optional; weather uses Open-Meteo without a key |
| `AGRIBLOOM_OFFLINE_DEFAULT` | no | `true` starts in offline mode |
| `MODEL_URL` | no | direct link to `model.safetensors`, if you host your own copy |

- **Don't set `AGRIBLOOM_VISION_MODEL_DIR`.** The value in `.env.example` points to an EfficientNet folder that
  doesn't exist, so the app uses the ViT checkpoint anyway.
- **No key needed:** CEDA mandi prices and Open-Meteo weather.
- **Not imported:** `.env` stays on your laptop.

## 4. Pick a plan and a deployment

**Recommended: Core plan + Reserved VM, Shared 0.5 vCPU / 2 GB ($15/month).**

- **Why a Reserved VM:** it never sleeps. On this laptop the app took ~4 s to bind the port, then ~16 s more to load
  the ViT model in the background, and sat at ~750 MB RAM after loading. Autoscale scales to zero when idle, so a
  farmer's first photo after a quiet spell waits for that whole cold start.
- **When to size up:** if diagnoses feel slow or the app restarts under load (out of memory), move to Dedicated
  1 vCPU / 4 GB ($35/month).
- **Cost:** Core is $20/month ($18 billed yearly). Publishing costs come out of the plan's monthly credits first, so
  expect about **$20–35/month** in total. Unused credits don't roll over.
- **Free option (demo only):** Starter (free) gets 1 published app, and the link goes down after 30 days (you can
  publish again). It covers Autoscale, not a Reserved VM, so expect cold starts.

| Deployment | Fits Fasal Clinic? | Price (Replit docs) |
|---|---|---|
| Reserved VM | **yes**: always on, no cold start | $15 (0.5 vCPU/2 GB), $35 (1/4), $50 (2/8), $130 (4/16) per month |
| Autoscale | works, but cold starts with torch | $2/month + $0.60 per million compute units + $0.40 per million requests |
| Static | no: there's a Python backend | free + $0.05/GB |
| Scheduled | no: it's for jobs, not web servers | $2/month + compute |

## 5. Publish and get the URL

1. Open **Publishing**, choose **Reserved VM**, pick the machine size and **Web server**.
2. The build and run commands come from `.replit`:
   - build: `bash scripts/replit_build.sh`
   - run: `python -m uvicorn web.server:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}`
3. Check the production secrets (section 3), then **Publish**.
4. The public URL is `https://<name>.replit.app`. It's shown in the Publishing pane, and you can set a custom domain
   there.

## 6. Gotchas

- **Use `uvicorn`, not `python main.py`.** `main.py` binds `127.0.0.1`, which Replit can't reach. The `.replit`
  commands bind `0.0.0.0` and use `$PORT` if Replit sets it, else 8000. `[[ports]]` maps 8000 to external port 80.
  Deployments allow **one** external port, so don't add more.
- **No package guessing.** `.replit` turns off Replit's package guessing. Otherwise it may install CUDA torch (~2.5 GB)
  from PyPI. If you install by hand, always add `--index-url https://download.pytorch.org/whl/cpu`.
- **Wrong diagnoses = missing model.** If the checkpoint is missing, the app quietly falls back to the generic
  `google/vit-base-patch16-224` (ImageNet labels). The build script stops the deploy to prevent that.
- **The first request after a (re)deploy is slower:** the model loads in a background thread after startup.
- **Files don't last.** PDFs and audio (`models/outputs/`) and the weather and mandi caches are written to the
  deployment's disk and are lost on every redeploy. That's fine for this app.
- **Indian-script PDFs.** `utils/pdf_audit.py` looks for the Windows Nirmala font. On Replit (Linux) PDFs fall back to
  Helvetica, so Hindi and other scripts may print as boxes. The on-screen advice is not affected.
- **Disk:** CPU torch + deps + model come to roughly 1.5–2 GB. Replit's docs don't list per-app storage limits, and
  third-party sources give 50 GiB per app on Core, so this should fit.
- **Unverified:** `deploymentTarget = "gce"` (Reserved VM) and the `python-3.12` module / `stable-24_05` Nix channel in
  `.replit` aren't in Replit's English docs. If Replit rejects them, pick the type in the Publishing pane (it rewrites
  the line) and pick Python in the **Dependencies** tool.

## 7. Sources

- **Replit docs:**
  - [Publishing costs](https://docs.replit.com/billing/deployment-pricing): Reserved VM sizes and prices, Autoscale
    rates, Starter's 30-day free app, credits
  - [Starter plan](https://docs.replit.com/billing/plans/starter-plan): 1 free published app
  - [Ports](https://docs.replit.com/pt/references/configuration/ports): bind `0.0.0.0`, one external port, first port
    goes to 80
  - [Secrets](https://docs.replit.com/core-concepts/project-editor/app-setup/secrets): production app secrets, not for
    Static
  - [`.replit` file](https://docs.replit.com/replit-workspace/configuring-repl): `modules`, `[nix]`, `[deployment]`,
    `[[ports]]`, packager
  - [Import from GitHub](https://docs.replit.com/build/import-from-github): secrets aren't imported, ZIP limit 200 MB,
    no word on LFS
  - [Reserved VM](https://docs.replit.com/cloud-services/deployments/reserved-vm-deployments) and
    [Autoscale](https://docs.replit.com/cloud-services/deployments/autoscale-deployments): always on vs scale to zero
- **Replit site:** [replit.com/pricing](https://replit.com/pricing) gives Core at $20/month ($18 yearly) and Pro at
  $100/month. Some 2026 blogs still say $25 for Core.
- **Third party only:** Core storage of 50 GiB per app, and cold start times. Not on Replit's docs.
