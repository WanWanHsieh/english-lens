# english-lens 後端：Hugging Face Spaces（Docker SDK）用
# 由 deploy/build_hf_space.py 組好 Space 資料夾後，在那個資料夾裡建置；
# 和 backend/Dockerfile 的差別：模型直接放進映像（Space 不能掛載）、port 7860、uid 1000、開啟限流

FROM ghcr.io/astral-sh/uv:0.10.2 AS uv

FROM python:3.14-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY ml/pyproject.toml ml/pyproject.toml
COPY backend/pyproject.toml backend/pyproject.toml
RUN uv sync --frozen --no-dev --package elens-backend --no-install-workspace
COPY ml/src ml/src
COPY backend/src backend/src
RUN uv sync --frozen --no-dev --package elens-backend --no-editable

FROM python:3.14-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
# Spaces 用 uid 1000 執行容器
RUN useradd --create-home --uid 1000 elens
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY models/crnn-hand2.keras /app/models/crnn-hand2.keras
COPY models/opus-mt-en-zh-ct2 /app/translate-model
COPY models/ppocrv3-det /app/models/ppocrv3-det
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    TF_CPP_MIN_LOG_LEVEL=2 \
    ELENS_HOST=0.0.0.0 \
    ELENS_PORT=7860 \
    ELENS_MODEL_PATH=/app/models/crnn-hand2.keras \
    ELENS_TRANSLATE_MODEL=/app/translate-model \
    ELENS_DETECT_MODEL=/app/models/ppocrv3-det/text_detection_en_ppocrv3_2023may.onnx \
    ELENS_RATE_LIMIT=1 \
    ELENS_TRUSTED_PROXY_HOPS=1
# ELENS_CORS_ORIGINS（前端網址）在 Space 的 Settings → Variables 設定，不寫死在這裡
USER elens
EXPOSE 7860
CMD ["elens-backend"]
