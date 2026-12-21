"""FastAPI 應用：

- POST /api/recognize：上傳一頁照片（可附框選範圍），回傳段落與每一行的位置和文字。
- GET /api/lookup/{word}：查單字的音標、KK 與中文意思。
- POST /api/flatten：找出照片裡的書頁並拉正，回傳 JPEG；找不到書頁回 204。
- POST /api/translate：一段英文翻成一段繁體中文（離線模型）。
"""

from __future__ import annotations

import io
import os
import subprocess
import threading
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Path, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from elens_backend.detect import TextMasker, default_masker
from elens_backend.dictionary import MAX_WORD_LENGTH, Dictionary
from elens_backend.engines import EngineName, Engines, EngineUnavailableError, default_engines
from elens_backend.flatten import find_page, flatten
from elens_backend.pipeline import (
    ImageTooLargeError,
    InvalidImageError,
    InvalidRegionError,
    LineEngine,
    load_page,
    recognize_page,
)
from elens_backend.ratelimit import RateLimiter, client_ip, env_rate_limit, retry_after_header
from elens_backend.segment import LineBox, PageTooComplexError
from elens_backend.textfilter import looks_english
from elens_backend.translate import (
    ParagraphTranslator,
    TranslatorBusyError,
    TranslatorUnavailableError,
    default_translator,
    first_gloss,
    replace_leftover_english,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_FORM_OVERHEAD = 64 * 1024  # multipart 表單本身的欄位與分隔線
MAX_CONCURRENT_PAGES = 2  # 同時辨識的頁數上限：每頁切行要數百 MB 記憶體，CPU 也只有幾核
_TOO_LARGE_UPLOAD = "檔案太大，請上傳 10 MB 以內的圖片"


class Box(BaseModel):
    left: int
    top: int
    width: int
    height: int


_Pixel = Annotated[int, Field(ge=0, le=100_000)]
_Size = Annotated[int, Field(gt=0, le=100_000)]


class Region(BaseModel):
    """使用者在照片上框的範圍（原圖像素座標，已依 EXIF 轉正）。"""

    left: _Pixel
    top: _Pixel
    width: _Size
    height: _Size


MAX_REGIONS = 20
_REGIONS = TypeAdapter(list[Region])


def _parse_regions(raw: str | None) -> list[LineBox]:
    if not raw:
        return []
    try:
        regions = _REGIONS.validate_json(raw)
    except ValidationError as error:
        raise HTTPException(status_code=400, detail="框選範圍的格式不正確") from error
    if len(regions) > MAX_REGIONS:
        raise HTTPException(status_code=400, detail=f"最多只能框 {MAX_REGIONS} 個範圍")
    return [LineBox(r.left, r.top, r.width, r.height) for r in regions]


class Line(BaseModel):
    box: Box
    text: str
    paragraph: int
    engine: LineEngine = Field(description="這一行實際用的引擎（「自動」會逐行挑選）")


class RecognizeResponse(BaseModel):
    engine: EngineName
    width: int
    height: int
    text: str
    paragraphs: list[str]
    lines: list[Line]
    skipped: int = Field(0, description="看起來不是英文（圖示、中文等）而略過的行數")


class LookupResponse(BaseModel):
    word: str
    lemma: str
    ipa: str | None
    ipa_accent: Literal["uk", "us"]
    kk: str | None
    kk_approx: bool
    meanings: list[str]
    source: Literal["ecdict", "toeic-app"]


MAX_TRANSLATE_PARAGRAPHS = 100
MAX_PARAGRAPH_CHARS = 3000
MAX_TRANSLATE_CHARS = 20_000


class TranslateRequest(BaseModel):
    # 段數與每段長度在端點裡檢查，才能回傳看得懂的中文訊息（驗證錯誤的 detail 是陣列）
    paragraphs: list[str]


class TranslateResponse(BaseModel):
    translations: list[str]


def _open_default_dictionary() -> Dictionary | None:
    try:
        return Dictionary()
    except FileNotFoundError:
        return None  # 字典檔還沒建：查字回 503，辨識照常可用


def _env_cors_origins() -> list[str]:
    # 前端和後端在不同網域時（例如 Render + Hugging Face）才需要；用逗號分隔
    raw = os.environ.get("ELENS_CORS_ORIGINS", "")
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


def create_app(
    engines: Engines | None = None,
    dictionary: Dictionary | None = None,
    translator: ParagraphTranslator | None = None,
    *,
    masker: TextMasker | Literal["default"] | None = "default",
    cors_origins: list[str] | None = None,
    rate_limit: bool | None = None,
    rate_limiter: RateLimiter | None = None,
    trusted_proxy_hops: int | None = None,
) -> FastAPI:
    """cors_origins、rate_limit、trusted_proxy_hops 是 None 時看環境變數（見 README 的部署段落）。

    rate_limit=False 一定不限流；開啟時用 rate_limiter（沒給就用預設的數字）。
    """
    env_enabled, env_hops = env_rate_limit()
    if rate_limit is None:
        rate_limit = env_enabled
    if trusted_proxy_hops is None:
        trusted_proxy_hops = env_hops
    if not rate_limit:
        rate_limiter = None
    elif rate_limiter is None:
        rate_limiter = RateLimiter()
    origins = _env_cors_origins() if cors_origins is None else cors_origins
    registry = engines or default_engines()
    words = dictionary or _open_default_dictionary()
    keep_line = (
        (lambda text: looks_english(text, lambda word: words.lookup(word) is not None))
        if words
        else None
    )
    translate_paragraphs = translator or default_translator()
    text_masker = default_masker() if masker == "default" else masker
    slots = threading.BoundedSemaphore(MAX_CONCURRENT_PAGES)
    app = FastAPI(title="english-lens", version="0.3.0")

    # Starlette 會先收完整個上傳檔才進到端點；先看 Content-Length，明顯太大就直接拒絕
    @app.middleware("http")
    async def reject_large_body(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_UPLOAD_BYTES + _FORM_OVERHEAD:
            return JSONResponse(status_code=413, content={"detail": _TOO_LARGE_UPLOAD})
        return await call_next(request)

    # 限流放在檔案大小檢查外面：超過次數的請求連上傳內容都不用看
    if rate_limiter is not None:
        limiter = rate_limiter
        hops = trusted_proxy_hops

        @app.middleware("http")
        async def limit_requests(
            request: Request, call_next: Callable[[Request], Awaitable[Response]]
        ) -> Response:
            if request.method == "POST":
                wait = limiter.check(request.url.path, client_ip(request, hops))
                if wait is not None:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "請求太頻繁，請稍等一下再試"},
                        headers={"Retry-After": retry_after_header(wait)},
                    )
            return await call_next(request)

    # 最後加的在最外層：413、429 也要帶 CORS 標頭，瀏覽器才看得到錯誤訊息
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
            max_age=600,
        )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    # 用一般 def（不是 async）：辨識是吃 CPU 的工作，FastAPI 會放到執行緒池跑，不會卡住其他請求
    @app.post("/api/recognize")
    def recognize(
        file: Annotated[UploadFile, File(description="整頁照片（JPG／PNG）")],
        engine: Annotated[EngineName, Form()] = "auto",
        regions: Annotated[
            str | None,
            Form(
                max_length=4000,
                description='框選範圍 JSON，例如 [{"left":0,"top":0,"width":100,"height":50}]；'
                "依順序接成段落，不給就辨識整張",
            ),
        ] = None,
        all_columns: Annotated[
            bool, Form(description="整張辨識時保留所有欄（預設只留主欄）")
        ] = False,
        line_breaks: Annotated[
            bool, Form(description="依原書斷行：每一行自成一段（預設依行距分段）")
        ] = False,
    ) -> RecognizeResponse:
        areas = _parse_regions(regions)
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=_TOO_LARGE_UPLOAD)
        try:
            recognizer = registry.get(engine)
            with slots:  # 解碼大圖也很吃記憶體，一起限制
                result = recognize_page(
                    load_page(data),
                    recognizer,
                    regions=areas,
                    all_columns=all_columns,
                    masker=text_masker,
                    line_breaks=line_breaks,
                    keep=keep_line,
                )
        except ImageTooLargeError as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        except (InvalidImageError, InvalidRegionError, PageTooComplexError) as error:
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
            skipped=result.skipped,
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
                    engine=line.engine or ("crnn" if engine == "auto" else engine),
                )
                for line in result.lines
            ],
        )

    @app.post(
        "/api/flatten",
        response_class=Response,
        responses={
            200: {"content": {"image/jpeg": {}}, "description": "拉正後的書頁"},
            204: {"description": "沒找到書頁，請用原圖"},
        },
    )
    def flatten_page(
        file: Annotated[UploadFile, File(description="整頁照片（JPG／PNG）")],
    ) -> Response:
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=_TOO_LARGE_UPLOAD)
        try:
            with slots:
                image = load_page(data, mode="RGB")
                page = find_page(np.asarray(image.convert("L"), dtype=np.uint8))
                if page is None:
                    return Response(status_code=204)
                buffer = io.BytesIO()
                flatten(image, page).save(buffer, format="JPEG", quality=90)
        except ImageTooLargeError as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        except InvalidImageError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return Response(content=buffer.getvalue(), media_type="image/jpeg")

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

    # 一般 def：翻譯吃 CPU，放到執行緒池跑；Translator 內部一次只翻一個請求
    @app.post("/api/translate")
    def translate(body: TranslateRequest) -> TranslateResponse:
        if len(body.paragraphs) > MAX_TRANSLATE_PARAGRAPHS:
            raise HTTPException(
                status_code=413, detail=f"段落太多，一次最多翻譯 {MAX_TRANSLATE_PARAGRAPHS} 段"
            )
        if any(len(p) > MAX_PARAGRAPH_CHARS for p in body.paragraphs):
            raise HTTPException(
                status_code=413, detail=f"有一段太長，每段最多 {MAX_PARAGRAPH_CHARS} 個字元"
            )
        if sum(len(p) for p in body.paragraphs) > MAX_TRANSLATE_CHARS:
            raise HTTPException(
                status_code=413, detail=f"文字太長，一次最多翻譯 {MAX_TRANSLATE_CHARS} 個字元"
            )
        try:
            translations = translate_paragraphs(body.paragraphs)
        except (TranslatorUnavailableError, TranslatorBusyError) as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        if words is not None:
            translations = [
                replace_leftover_english(source, chinese, _gloss)
                for source, chinese in zip(body.paragraphs, translations, strict=True)
            ]
        return TranslateResponse(translations=translations)

    def _gloss(word: str) -> str | None:
        found = words.lookup(word) if words is not None else None
        return first_gloss(found.meanings) if found else None

    return app


def main() -> None:
    import uvicorn

    host = os.environ.get("ELENS_HOST", "127.0.0.1")
    port = int(os.environ.get("ELENS_PORT", "8000"))
    uvicorn.run(create_app(), host=host, port=port)
