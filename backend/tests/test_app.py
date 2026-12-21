import io
import json
import subprocess
from collections.abc import Callable, Sequence

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from elens_backend import app as app_module
from elens_backend import pipeline, segment
from elens_backend.app import create_app
from elens_backend.dictionary import LookupResult
from elens_backend.engines import Engines, EngineUnavailableError
from elens_backend.pipeline import TaggedText
from elens_ml.evaluate import ImageRecognizer

PageMaker = Callable[[Sequence[Sequence[str]]], Image.Image]  # 見 conftest.make_page


def _echo_engine(images: Sequence[Image.Image]) -> list[str]:
    return [f"line {i}" for i in range(len(images))]


def _load_echo() -> ImageRecognizer:
    return _echo_engine


def _unavailable() -> ImageRecognizer:
    raise EngineUnavailableError("找不到 Tesseract")


@pytest.fixture
def client() -> TestClient:
    return TestClient(
        create_app(Engines({"auto": _load_echo, "crnn": _load_echo, "tesseract": _unavailable}))
    )


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_recognize_returns_paragraphs_and_lines(client: TestClient, make_page: PageMaker) -> None:
    page = _png(make_page([["One line", "Two line"], ["Three"]]))
    response = client.post(
        "/api/recognize", files={"file": ("page.png", page, "image/png")}, data={"engine": "crnn"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["engine"] == "crnn"
    assert body["paragraphs"] == ["line 0 line 1", "line 2"]
    assert body["text"] == "line 0 line 1\n\nline 2"
    assert [line["paragraph"] for line in body["lines"]] == [0, 0, 1]
    assert set(body["lines"][0]["box"]) == {"left", "top", "width", "height"}


def test_recognize_line_breaks_makes_each_line_a_paragraph(
    client: TestClient, make_page: PageMaker
) -> None:
    page = _png(make_page([["One line", "Two line"], ["Three"]]))
    response = client.post(
        "/api/recognize",
        files={"file": ("page.png", page, "image/png")},
        data={"line_breaks": "true"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["paragraphs"] == ["line 0", "line 1", "line 2"]
    assert [line["paragraph"] for line in body["lines"]] == [0, 1, 2]


def test_recognize_reads_only_the_given_regions(client: TestClient, make_page: PageMaker) -> None:
    page = _png(make_page([["One line", "Two line"], ["Three"]]))
    # make_page：第一行在 y=60，第三行在 y=60+45*2+50=200
    regions = json.dumps([{"left": 0, "top": 190, "width": 900, "height": 60}])
    response = client.post(
        "/api/recognize",
        files={"file": ("page.png", page, "image/png")},
        data={"regions": regions, "all_columns": "true"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["paragraphs"] == ["line 0"]
    assert body["lines"][0]["box"]["top"] >= 190


@pytest.mark.parametrize(
    ("regions", "detail"),
    [
        ("not json", "格式不正確"),
        ('[{"left": 0, "top": 0, "width": 0, "height": 5}]', "格式不正確"),
        (json.dumps([{"left": 0, "top": 0, "width": 5, "height": 5}] * 21), "最多只能框"),
        ('[{"left": 9000, "top": 9000, "width": 5, "height": 5}]', "不在圖片裡"),
    ],
)
def test_recognize_rejects_bad_regions(
    client: TestClient, make_page: PageMaker, regions: str, detail: str
) -> None:
    page = _png(make_page([["One line"]]))
    response = client.post(
        "/api/recognize", files={"file": ("a.png", page, "image/png")}, data={"regions": regions}
    )
    assert response.status_code == 400
    assert detail in response.json()["detail"]


def test_recognize_defaults_to_auto(client: TestClient) -> None:
    page = _png(Image.new("L", (50, 50), 255))
    response = client.post("/api/recognize", files={"file": ("a.png", page, "image/png")})
    assert response.status_code == 200
    assert response.json()["engine"] == "auto"


def test_recognize_reports_engine_of_each_line(make_page: PageMaker) -> None:
    def tagged(images: Sequence[Image.Image]) -> list[TaggedText]:
        return [TaggedText("First line", "crnn"), TaggedText("Second line", "tesseract")][
            : len(images)
        ]

    client = TestClient(create_app(Engines({"auto": lambda: tagged})))
    page = _png(make_page([["First line"], ["Second line"]]))
    response = client.post("/api/recognize", files={"file": ("a.png", page, "image/png")})
    assert response.status_code == 200
    assert [line["engine"] for line in response.json()["lines"]] == ["crnn", "tesseract"]


def test_plain_engine_lines_report_requested_engine(
    client: TestClient, make_page: PageMaker
) -> None:
    page = _png(make_page([["Some text"]]))
    response = client.post(
        "/api/recognize", files={"file": ("a.png", page, "image/png")}, data={"engine": "crnn"}
    )
    assert [line["engine"] for line in response.json()["lines"]] == ["crnn"]


def test_recognize_rejects_non_images(client: TestClient) -> None:
    response = client.post("/api/recognize", files={"file": ("a.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_recognize_rejects_large_upload(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_module, "MAX_UPLOAD_BYTES", 10)
    response = client.post("/api/recognize", files={"file": ("a.png", b"x" * 11, "image/png")})
    assert response.status_code == 413


def test_recognize_reports_unavailable_engine(client: TestClient) -> None:
    page = _png(Image.new("L", (50, 50), 255))
    response = client.post(
        "/api/recognize", files={"file": ("a.png", page, "image/png")}, data={"engine": "tesseract"}
    )
    assert response.status_code == 503
    assert "Tesseract" in response.json()["detail"]


def test_recognize_rejects_unknown_engine(client: TestClient) -> None:
    page = _png(Image.new("L", (50, 50), 255))
    response = client.post(
        "/api/recognize", files={"file": ("a.png", page, "image/png")}, data={"engine": "gpt"}
    )
    assert response.status_code == 422


def test_recognize_rejects_too_many_pixels(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline, "MAX_PIXELS", 100)
    page = _png(Image.new("L", (50, 50), 255))
    response = client.post("/api/recognize", files={"file": ("a.png", page, "image/png")})
    assert response.status_code == 413


def test_recognize_rejects_declared_huge_body(client: TestClient) -> None:
    # 不送內容，只宣告很大的 Content-Length：中介層應該直接拒絕，不收檔案
    response = client.post(
        "/api/recognize",
        content=b"",
        headers={"content-length": str(50 * 1024 * 1024), "content-type": "multipart/form-data"},
    )
    assert response.status_code == 413


def test_recognize_rejects_overly_complex_page(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, make_page: PageMaker
) -> None:
    monkeypatch.setattr(segment, "_MAX_COMPONENTS", 3)
    page = _png(make_page([["Many strokes on this line"]]))
    response = client.post("/api/recognize", files={"file": ("a.png", page, "image/png")})
    assert response.status_code == 400


def test_recognize_reports_timeout(make_page: PageMaker) -> None:
    def slow(images: Sequence[Image.Image]) -> list[str]:
        raise subprocess.TimeoutExpired("tesseract", 30)

    def load_slow() -> ImageRecognizer:
        return slow

    client = TestClient(create_app(Engines({"auto": load_slow})))
    page = _png(make_page([["Some text"]]))
    response = client.post("/api/recognize", files={"file": ("a.png", page, "image/png")})
    assert response.status_code == 504


def test_recognize_reports_engine_crash(make_page: PageMaker) -> None:
    def broken(images: Sequence[Image.Image]) -> list[str]:
        raise subprocess.CalledProcessError(1, "tesseract")

    def load_broken() -> ImageRecognizer:
        return broken

    client = TestClient(create_app(Engines({"auto": load_broken})))
    page = _png(make_page([["Some text"]]))
    response = client.post("/api/recognize", files={"file": ("a.png", page, "image/png")})
    assert response.status_code == 502


class _FakeDictionary:
    def lookup(self, raw: str) -> LookupResult | None:
        if raw.lower() != "went":
            return None
        return LookupResult(
            word="went",
            lemma="go",
            ipa="ɡoʊ",
            ipa_accent="uk",
            kk="[go]",
            kk_approx=True,
            meanings=["vi. 去"],
            source="ecdict",
        )


def _lookup_client(dictionary: object) -> TestClient:
    engines = Engines({"crnn": _load_echo, "tesseract": _unavailable})
    return TestClient(create_app(engines, dictionary))  # type: ignore[arg-type]


def test_lookup_returns_entry() -> None:
    response = _lookup_client(_FakeDictionary()).get("/api/lookup/Went")
    assert response.status_code == 200
    assert response.json() == {
        "word": "went",
        "lemma": "go",
        "ipa": "ɡoʊ",
        "ipa_accent": "uk",
        "kk": "[go]",
        "kk_approx": True,
        "meanings": ["vi. 去"],
        "source": "ecdict",
    }


def test_lookup_not_found() -> None:
    assert _lookup_client(_FakeDictionary()).get("/api/lookup/zzz").status_code == 404


def test_lookup_rejects_long_word() -> None:
    assert _lookup_client(_FakeDictionary()).get("/api/lookup/" + "a" * 80).status_code == 422


def test_lookup_without_dictionary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_module, "_open_default_dictionary", lambda: None)
    assert _lookup_client(None).get("/api/lookup/go").status_code == 503


def test_bundled_dictionary_finds_common_words(client: TestClient) -> None:
    # 跟著套件的字典檔：常用字、變化形、toeic-app 的字都查得到
    for word, lemma in [("the", "the"), ("went", "go"), ("negotiate", "negotiate")]:
        response = client.get(f"/api/lookup/{word}")
        assert response.status_code == 200, word
        assert response.json()["lemma"] == lemma
