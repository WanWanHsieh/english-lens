from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from starlette.requests import Request

from elens_backend.app import create_app
from elens_backend.engines import Engines
from elens_backend.ratelimit import RateLimiter, Rule, client_ip, env_rate_limit
from elens_ml.evaluate import ImageRecognizer


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_bucket_allows_burst_then_refills_at_rate() -> None:
    clock = FakeClock()
    limiter = RateLimiter({"/x": Rule(per_minute=10, burst=5)}, clock=clock)
    assert [limiter.check("/x", "a") for _ in range(6)] == [None] * 6
    wait = limiter.check("/x", "a")
    assert wait == pytest.approx(6.0)
    clock.now = 5.9
    assert limiter.check("/x", "a") is not None
    clock.now = 6.1
    assert limiter.check("/x", "a") is None
    assert limiter.check("/x", "a") is not None


def test_clients_and_paths_are_independent() -> None:
    limiter = RateLimiter({"/x": Rule(per_minute=1, burst=0), "/y": Rule(1, 0)}, clock=FakeClock())
    assert limiter.check("/x", "a") is None
    assert limiter.check("/x", "a") is not None
    assert limiter.check("/x", "b") is None
    assert limiter.check("/y", "a") is None
    assert limiter.check("/other", "a") is None  # 沒有規則的路徑不限


def test_forgets_oldest_clients_beyond_cap() -> None:
    limiter = RateLimiter({"/x": Rule(1, 0)}, clock=FakeClock(), max_keys=2)
    for name in ("a", "b", "c"):
        assert limiter.check("/x", name) is None
    assert limiter.check("/x", "a") is None  # a 被丟掉了，重新計算
    assert limiter.check("/x", "c") is not None


def _request(forwarded: str | None, host: str = "10.0.0.1") -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded is not None else []
    return Request({"type": "http", "headers": headers, "client": (host, 1234)})


def test_client_ip_uses_trusted_hops_from_the_right() -> None:
    assert client_ip(_request("1.1.1.1, 2.2.2.2"), 0) == "10.0.0.1"
    # 使用者可以自己塞最左邊的值，所以只信代理接上去的那一個
    assert client_ip(_request("spoofed, 2.2.2.2"), 1) == "2.2.2.2"
    assert client_ip(_request("spoofed, 2.2.2.2, 3.3.3.3"), 2) == "2.2.2.2"
    assert client_ip(_request(None), 1) == "10.0.0.1"
    assert client_ip(_request("spoofed"), 2) == "10.0.0.1"


def test_env_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ELENS_RATE_LIMIT", raising=False)
    monkeypatch.delenv("ELENS_TRUSTED_PROXY_HOPS", raising=False)
    assert env_rate_limit() == (False, 0)
    monkeypatch.setenv("ELENS_RATE_LIMIT", "1")
    monkeypatch.setenv("ELENS_TRUSTED_PROXY_HOPS", "1")
    assert env_rate_limit() == (True, 1)


def _echo(images: Sequence[Image.Image]) -> list[str]:
    return ["x" for _ in images]


def _load() -> ImageRecognizer:
    return _echo


def _app(**kwargs: object) -> TestClient:
    return TestClient(create_app(Engines({"crnn": _load, "tesseract": _load}), **kwargs))  # type: ignore[arg-type]


ORIGIN = "https://english-lens.onrender.com"


def test_rate_limited_requests_get_429_with_cors_headers() -> None:
    limiter = RateLimiter({"/api/translate": Rule(per_minute=1, burst=1)}, clock=FakeClock())
    client = _app(
        cors_origins=[ORIGIN], rate_limit=True, rate_limiter=limiter, trusted_proxy_hops=0
    )
    body = {"paragraphs": []}
    headers = {"Origin": ORIGIN}
    codes = [client.post("/api/translate", json=body, headers=headers) for _ in range(3)]
    assert all(r.status_code != 429 for r in codes[:2])
    blocked = codes[2]
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "請求太頻繁，請稍等一下再試"
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.headers["access-control-allow-origin"] == ORIGIN
    # GET（查單字、health）不限
    assert client.get("/api/health").status_code == 200


def test_cors_allows_only_configured_origin() -> None:
    client = _app(cors_origins=[ORIGIN], rate_limit=False, trusted_proxy_hops=0)
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    ok = client.options("/api/translate", headers={"Origin": ORIGIN, **preflight})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    evil = client.options("/api/translate", headers={"Origin": "https://evil.example", **preflight})
    assert "access-control-allow-origin" not in evil.headers


def test_no_cors_or_limit_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ELENS_CORS_ORIGINS", raising=False)
    monkeypatch.delenv("ELENS_RATE_LIMIT", raising=False)
    client = _app()
    response = client.get("/api/health", headers={"Origin": ORIGIN})
    assert "access-control-allow-origin" not in response.headers
    codes = {client.post("/api/translate", json={"paragraphs": []}).status_code for _ in range(30)}
    assert 429 not in codes


def test_rate_limit_from_env_and_explicit_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELENS_RATE_LIMIT", "1")
    body = {"paragraphs": []}
    limited = _app(cors_origins=[])
    assert 429 in {limited.post("/api/translate", json=body).status_code for _ in range(30)}
    unlimited = _app(cors_origins=[], rate_limit=False)
    assert 429 not in {unlimited.post("/api/translate", json=body).status_code for _ in range(30)}


def test_cors_origins_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELENS_CORS_ORIGINS", f" {ORIGIN}/ , https://b.example")
    client = _app(rate_limit=False, trusted_proxy_hops=0)
    response = client.get("/api/health", headers={"Origin": ORIGIN})
    assert response.headers["access-control-allow-origin"] == ORIGIN
