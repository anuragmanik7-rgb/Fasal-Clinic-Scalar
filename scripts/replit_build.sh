#!/usr/bin/env bash
# Replit build step for Fasal Clinic (called from .replit). Safe to re-run.
#   1. CPU-only torch (~200 MB wheel instead of the ~2.5 GB CUDA one)
#   2. the trimmed app dependencies (requirements-local.txt, not requirements.txt)
#   3. check the crop-disease model that ships in the repo (two fp16 shards, no Git LFS) by SHA-256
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

echo "ERROR: the model files in models/checkpoints/vit_crop_disease/ are missing or changed."
echo "They are plain files in this repo (no Git LFS): clone it again, or use GitHub's \"Download ZIP\"."
exit 1
