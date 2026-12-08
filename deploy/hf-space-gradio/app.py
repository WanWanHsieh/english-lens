"""Hugging Face Space（Gradio SDK）入口：用 uvicorn 跑 english-lens 的 FastAPI 後端。

Docker Space 要付費，免費的只有 Gradio SDK；HF 只負責執行 app.py：
- /api/... 是原本的後端 API（前端在 Render，從那裡呼叫）
- / 是一個簡單的說明頁
Gradio 只為了 ZeroGPU 而掛：ZeroGPU 在 Gradio 應用啟動時檢查 @spaces.GPU 函式（實測不掛會被關掉），
所以掛在 /gradio，但它底下的請求一律回 404：Gradio 自帶的上傳等端點不受後端的限流與檔案大小限制。
程式碼在 ml/src、backend/src（由 deploy/build_hf_space.py 複製過來），不另外安裝成套件。
"""

from __future__ import annotations

import os
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "ml" / "src"), str(HERE / "backend" / "src")]

# 和 deploy/hf-space/Dockerfile 一樣的設定；ELENS_CORS_ORIGINS 在 Space 的 Settings → Variables 設定
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("ELENS_MODEL_PATH", str(HERE / "models" / "crnn-hand2.keras"))
os.environ.setdefault("ELENS_TRANSLATE_MODEL", str(HERE / "models" / "opus-mt-en-zh-ct2"))
os.environ.setdefault(
    "ELENS_DETECT_MODEL",
    str(HERE / "models" / "ppocrv3-det" / "text_detection_en_ppocrv3_2023may.onnx"),
)
os.environ.setdefault("ELENS_RATE_LIMIT", "1")
os.environ.setdefault("ELENS_TRUSTED_PROXY_HOPS", "1")

# HF 預設開 Gradio 的伺服器端渲染（SSR），會另起 Node 伺服器佔用 7860；這裡只需要 API
os.environ["GRADIO_SSR_MODE"] = "false"

import gradio as gr  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import Request, Response  # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402

from elens_backend.app import create_app  # noqa: E402

try:  # ZeroGPU 硬體要求至少有一個 @spaces.GPU 函式；辨識只用 CPU，這個函式不會被呼叫
    import spaces

    @spaces.GPU
    def _unused_gpu_task() -> None:
        return None
except ImportError:
    pass

app = create_app()

_HOME = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<title>English Lens API</title><h1>English Lens API</h1>
<p>這是 <a href="https://github.com/WanWanHsieh/english-lens">english-lens</a> 的後端，
請從前端網站使用：<a href="https://english-lens.onrender.com">english-lens.onrender.com</a>。
健康檢查：<code>/api/health</code>。</p></html>"""


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> str:
    return _HOME


GRADIO_PATH = "/gradio"


@app.middleware("http")
async def hide_gradio(request: Request, call_next):  # type: ignore[no-untyped-def]
    path = request.url.path
    if path == GRADIO_PATH or path.startswith(GRADIO_PATH + "/"):
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    response: Response = await call_next(request)
    return response


with gr.Blocks(title="English Lens API") as _demo:
    gr.Markdown("English Lens API")

app = gr.mount_gradio_app(app, _demo, path=GRADIO_PATH, ssr_mode=False)


# 每次啟動把實際裝到的版本印進 log：HF 換環境時對照 requirements.txt 用
_VERSIONED = (
    "tensorflow-cpu",
    "keras",
    "numpy",
    "ctranslate2",
    "opencv-python-headless",
    "pillow",
    "sentencepiece",
    "opencc-python-reimplemented",
    "python-multipart",
    "fastapi",
    "uvicorn",
)


def _log_versions() -> None:
    found = []
    for name in _VERSIONED:
        try:
            found.append(f"{name}=={version(name)}")
        except PackageNotFoundError:
            found.append(f"{name}=missing")
    print(f"english-lens versions: python {sys.version.split()[0]}; {' '.join(found)}", flush=True)


if __name__ == "__main__":
    host = os.environ.get("GRADIO_SERVER_NAME", "0.0.0.0")  # noqa: S104
    port = int(os.environ.get("GRADIO_SERVER_PORT", "7860"))
    _log_versions()
    print(f"english-lens API listening on {host}:{port}", flush=True)
    uvicorn.run(app, host=host, port=port)
