"""Hugging Face Space（Gradio SDK）入口：把 english-lens 的 FastAPI 後端掛在 Gradio 底下。

Docker Space 要付費，免費的只有 Gradio SDK，所以用 Gradio 當外殼：
- /api/... 是原本的後端 API（前端在 Render，從那裡呼叫）
- / 是一個簡單的說明頁
程式碼在 ml/src、backend/src（由 deploy/build_hf_space.py 複製過來），不另外安裝成套件。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "ml" / "src"), str(HERE / "backend" / "src")]

# 和 deploy/hf-space/Dockerfile 一樣的設定；ELENS_CORS_ORIGINS 在 Space 的 Settings → Variables 設定
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("ELENS_MODEL_PATH", str(HERE / "models" / "crnn-bmod.keras"))
os.environ.setdefault("ELENS_TRANSLATE_MODEL", str(HERE / "models" / "opus-mt-en-zh-ct2"))
os.environ.setdefault("ELENS_RATE_LIMIT", "1")
os.environ.setdefault("ELENS_TRUSTED_PROXY_HOPS", "1")
# HF 預設開 Gradio 的伺服器端渲染（SSR），會另起一個 Node 伺服器佔用 7860；這裡只需要 API
os.environ["GRADIO_SSR_MODE"] = "false"

import gradio as gr  # noqa: E402
import uvicorn  # noqa: E402

from elens_backend.app import create_app  # noqa: E402

try:  # ZeroGPU 硬體要求至少有一個 @spaces.GPU 函式；辨識只用 CPU，這個函式不會被呼叫
    import spaces

    @spaces.GPU
    def _unused_gpu_task() -> None:
        return None
except ImportError:
    pass

api = create_app()

with gr.Blocks(title="English Lens API") as demo:
    gr.Markdown(
        "# English Lens API\n"
        "這是 [english-lens](https://github.com/WanWanHsieh/english-lens) 的後端，"
        "請從前端網站使用。健康檢查：`/api/health`。"
    )

app = gr.mount_gradio_app(api, demo, path="/", ssr_mode=False)

if __name__ == "__main__":
    host = os.environ.get("GRADIO_SERVER_NAME", "0.0.0.0")  # noqa: S104
    port = int(os.environ.get("GRADIO_SERVER_PORT", "7860"))
    print(f"english-lens API listening on {host}:{port}", flush=True)
    uvicorn.run(app, host=host, port=port)
