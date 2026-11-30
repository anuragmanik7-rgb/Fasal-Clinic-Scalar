# Fasal Clinic: FastAPI app + crop-disease model, CPU only. No API keys needed to start.
#   docker compose up --build      then open http://localhost:8000
# First build downloads ~1 GB of Python packages (5-10 min); later builds reuse the cached layers.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GRADIO_ANALYTICS_ENABLED=False \
    ANONYMIZED_TELEMETRY=False \
    HF_HUB_DISABLE_TELEMETRY=1

WORKDIR /app

# 1. CPU-only PyTorch from the PyTorch index (the default PyPI build pulls ~2.5 GB of CUDA libraries)
RUN pip install --no-cache-dir torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu

# 2. App dependencies: the trimmed CPU set (requirements.txt is the GPU/training set; don't use it here)
COPY requirements-local.txt .
RUN pip install --no-cache-dir -r requirements-local.txt

# 3. App code, prebuilt web page (web/static/index.html) and the model (fp16 shards, no Git LFS).
#    .dockerignore keeps out .env, .venv, node_modules, logs and generated files.
COPY . .
RUN mkdir -p models/outputs

EXPOSE 8000

# /api/meta answers as soon as the server is up (the model keeps loading in the background)
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/meta', timeout=8)" || exit 1

CMD ["python", "-m", "uvicorn", "web.server:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
