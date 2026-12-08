# english-lens 後端：FastAPI + CRNN（TensorFlow）+ Tesseract + 離線翻譯（CTranslate2）
# build context 是專案根目錄（uv workspace 需要根目錄的 pyproject.toml 與 uv.lock）

FROM ghcr.io/astral-sh/uv:0.10.2 AS uv

FROM python:3.14-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# 先只裝依賴：程式碼改動時不用重新下載 TensorFlow
COPY pyproject.toml uv.lock ./
COPY ml/pyproject.toml ml/pyproject.toml
COPY backend/pyproject.toml backend/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package elens-backend --no-install-workspace
COPY ml/src ml/src
COPY backend/src backend/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package elens-backend --no-editable

FROM python:3.14-slim
# Tesseract 是可切換的比較基準；只裝英文語言包
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 elens
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    TF_CPP_MIN_LOG_LEVEL=2 \
    ELENS_HOST=0.0.0.0 \
    ELENS_PORT=8000 \
    ELENS_MODEL_PATH=/app/models/crnn-hand2.keras \
    ELENS_TRANSLATE_MODEL=/app/translate-model \
    ELENS_DETECT_MODEL=/app/models/ppocrv3-det/text_detection_en_ppocrv3_2023may.onnx
USER elens
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"
CMD ["elens-backend"]
