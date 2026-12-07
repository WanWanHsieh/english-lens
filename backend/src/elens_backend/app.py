"""FastAPI 應用：

- POST /api/recognize：上傳一頁照片，回傳段落與每一行的位置和文字。
- GET /api/lookup/{word}：查單字的音標、KK 與中文意思。
"""

from __future__ import annotations

import os
import subprocess
import threading
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Path, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from elens_backend.dictionary import MAX_WORD_LENGTH, Dictionary
from elens_backend.engines import EngineName, Engines, EngineUnavailableError, default_engines
from elens_backend.pipeline import (
    ImageTooLargeError,
    InvalidImageError,
    load_page,
    recognize_page,
)
from elens_backend.segment import PageTooComplexError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_FORM_OVERHEAD = 64 * 1024  # multipart 表單本身的欄位與分隔線
MAX_CONCURRENT_PAGES = 2  # 同時辨識的頁數上限：每頁切行要數百 MB 記憶體，CPU 也只有幾核
_TOO_LARGE_UPLOAD = "檔案太大，請上傳 10 MB 以內的圖片"


class Box(BaseModel):
    left: int
    top: int
    width: int
    height: int


class Line(BaseModel):
    box: Box
    text: str
    paragraph: int


class RecognizeResponse(BaseModel):
    engine: EngineName
    width: int
    height: int
    text: str
    paragraphs: list[str]
    lines: list[Line]


class LookupResponse(BaseModel):
    word: str
    lemma: str
    ipa: str | None
    ipa_accent: Literal["uk", "us"]
    kk: str | None
    kk_approx: bool
    meanings: list[str]
    source: Literal["ecdict", "toeic-app"]


def _open_default_dictionary() -> Dictionary | None:
    try:
        return Dictionary()
    except FileNotFoundError:
        return None  # 字典檔還沒建：查字回 503，辨識照常可用


def create_app(engines: Engines | None = None, dictionary: Dictionary | None = None) -> FastAPI:
    registry = engines or default_engines()
    words = dictionary or _open_default_dictionary()
    slots = threading.BoundedSemaphore(MAX_CONCURRENT_PAGES)
    app = FastAPI(title="english-lens", version="0.2.0")

    # Starlette 會先收完整個上傳檔才進到端點；先看 Content-Length，明顯太大就直接拒絕
    @app.middleware("http")
    async def reject_large_body(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_UPLOAD_BYTES + _FORM_OVERHEAD:
            return JSONResponse(status_code=413, content={"detail": _TOO_LARGE_UPLOAD})
        return await call_next(request)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # 用一般 def（不是 async）：辨識是吃 CPU 的工作，FastAPI 會放到執行緒池跑，不會卡住其他請求
    @app.post("/api/recognize")
    def recognize(
        file: Annotated[UploadFile, File(description="整頁照片（JPG／PNG）")],
        engine: Annotated[EngineName, Form()] = "crnn",
    ) -> RecognizeResponse:
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=_TOO_LARGE_UPLOAD)
        try:
            recognizer = registry.get(engine)
            with slots:  # 解碼大圖也很吃記憶體，一起限制
                result = recognize_page(load_page(data), recognizer)
        except ImageTooLargeError as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        except (InvalidImageError, PageTooComplexError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except EngineUnavailableError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except subprocess.TimeoutExpired as error:
            raise HTTPException(status_code=504, detail="辨識逾時，請再試一次") from error
        except subprocess.CalledProcessError as error:
            raise HTTPException(status_code=502, detail="辨識引擎執行失敗") from error

        return RecognizeResponse(
            engine=engine,
            width=result.width,
            height=result.height,
            text=result.text,
            paragraphs=result.paragraphs,
            lines=[
                Line(
                    box=Box(
                        left=line.box.left,
                        top=line.box.top,
                        width=line.box.width,
                        height=line.box.height,
                    ),
                    text=line.text,
                    paragraph=line.paragraph,
                )
                for line in result.lines
            ],
        )

    @app.get("/api/lookup/{word}")
    def lookup(
        word: Annotated[str, Path(max_length=MAX_WORD_LENGTH + 10)],
    ) -> LookupResponse:
        if words is None:
            raise HTTPException(status_code=503, detail="字典還沒建立，請先執行 elens-build-dict")
        found = words.lookup(word)
        if found is None:
            raise HTTPException(status_code=404, detail="字典裡查不到這個字")
        return LookupResponse(
            word=found.word,
            lemma=found.lemma,
            ipa=found.ipa,
            ipa_accent=found.ipa_accent,  # type: ignore[arg-type]
            kk=found.kk,
            kk_approx=found.kk_approx,
            meanings=found.meanings,
            source=found.source,  # type: ignore[arg-type]
        )

    return app


def main() -> None:
    import uvicorn

    host = os.environ.get("ELENS_HOST", "127.0.0.1")
    port = int(os.environ.get("ELENS_PORT", "8000"))
    uvicorn.run(create_app(), host=host, port=port)
