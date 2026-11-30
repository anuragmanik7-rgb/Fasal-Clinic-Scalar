#!/usr/bin/env bash
# Replit build step for Fasal Clinic (called from .replit). Safe to re-run.
#   1. CPU-only torch (~200 MB wheel instead of the ~2.5 GB CUDA one)
#   2. the trimmed app dependencies (requirements-local.txt, not requirements.txt)
#   3. make sure the 343 MB ViT checkpoint is the real file: git lfs pull, or download it
#      (a ZIP import has no model and no .git), then check its SHA-256
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Installing CPU-only torch + torchvision"
python -m pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

echo "==> Installing requirements-local.txt"
python -m pip install --no-cache-dir -r requirements-local.txt

# The repo now ships the model as two fp16 shards (no LFS). If they are present and intact, we're done.
SHARDS_OK=1
while read -r sum file; do
  f="models/checkpoints/vit_crop_disease/$file"
  [ -f "$f" ] && [ "$(python -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$f")" = "$sum" ] || SHARDS_OK=0
done <<'EOF'
9bed14a958c2e0411acb07e614bb647756e04bf7f538933f4f494085efe8befc model-00001-of-00002.safetensors
d1b1ee8778fc68d60184d042fefbf5a5006a3d172b71bb31add24a43b048184e model-00002-of-00002.safetensors
2783fa2c1b43078d45abc76dc5fb413d9d3de2e43b27f820c9668187b8614474 model.safetensors.index.json
EOF
if [ "$SHARDS_OK" = 1 ]; then
  echo "==> Build OK (model: fp16 shards in the repo, SHA-256 checked)"
  exit 0
fi

# Fallback: the original single fp32 file (older checkouts kept it in Git LFS)
MODEL="models/checkpoints/vit_crop_disease/model.safetensors"
MODEL_SHA256="a43ab40ade23cf3d5f76a22b9ade6822addd8f123b39de51c489605d74b0362d"
# MODEL_URL (a Secret) wins; then this repo if it is public; then the original public AgriBloom repo (same file).
SOURCES=(
  "${MODEL_URL:-}"
  "https://media.githubusercontent.com/media/anuragmanik7-rgb/fasal-clinic/main/$MODEL"
  "https://media.githubusercontent.com/media/Sak3th2004/AgriBloom-Agentic-ET2026/main/$MODEL"
)
model_ok() {
  [ -f "$MODEL" ] && [ "$(python -c "import hashlib,sys; h=hashlib.sha256(); f=open(sys.argv[1],'rb'); [h.update(b) for b in iter(lambda: f.read(1<<20), b'')]; print(h.hexdigest())" "$MODEL")" = "$MODEL_SHA256" ]
}

if ! model_ok && command -v git-lfs >/dev/null 2>&1 && [ -d .git ]; then
  echo "==> $MODEL is missing or an LFS pointer; trying git lfs pull"
  git lfs install --local >/dev/null
  git lfs pull --include="$MODEL" || true
fi

for url in "${SOURCES[@]}"; do
  model_ok && break
  [ -n "$url" ] || continue
  echo "==> Downloading the model from ${url%%\?*}"
  mkdir -p "$(dirname "$MODEL")"
  if curl -fL --retry 3 -o "$MODEL.part" "$url"; then
    mv "$MODEL.part" "$MODEL"
  else
    rm -f "$MODEL.part"
  fi
done

if ! model_ok; then
  echo "ERROR: $MODEL is missing or not the right file (SHA-256 must be $MODEL_SHA256)."
  echo "Without it the app falls back to a generic ImageNet ViT and gives wrong diagnoses."
  echo "Fix: set a MODEL_URL Secret to a direct download link, or upload the file there. See docs/DEPLOY_REPLIT.md."
  exit 1
fi

echo "==> Build OK (model $(wc -c < "$MODEL" | tr -d ' ') bytes, SHA-256 checked)"
