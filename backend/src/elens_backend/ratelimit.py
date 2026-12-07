"""每個 IP 的請求限流（token bucket）。

Docker compose 由 nginx 限流；部署到雲端（Hugging Face Spaces）時前面沒有 nginx，
改由這裡照同樣的數字限制：例如「每分鐘 10 次、瞬間可多 5 次」= 桶子 6 個、每 6 秒補 1 個。
"""

from __future__ import annotations

import math
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from starlette.requests import Request


@dataclass(frozen=True)
class Rule:
    per_minute: int
    burst: int

    @property
    def capacity(self) -> float:
        return float(self.burst + 1)

    @property
    def refill_per_second(self) -> float:
        return self.per_minute / 60.0


# 和 frontend/nginx.conf 的 limit_req 一致
DEFAULT_RULES: Mapping[str, Rule] = {
    "/api/recognize": Rule(per_minute=10, burst=5),
    "/api/flatten": Rule(per_minute=20, burst=5),
    "/api/translate": Rule(per_minute=20, burst=5),
}

MAX_TRACKED_KEYS = 10_000  # 記住的 IP 數上限，超過就丟掉最久沒來的，記憶體不會一直長


class RateLimiter:
    def __init__(
        self,
        rules: Mapping[str, Rule] = DEFAULT_RULES,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = MAX_TRACKED_KEYS,
    ) -> None:
        self._rules = dict(rules)
        self._clock = clock
        self._max_keys = max_keys
        self._buckets: OrderedDict[tuple[str, str], tuple[float, float]] = OrderedDict()
        self._lock = threading.Lock()

    def check(self, path: str, client: str) -> float | None:
        """允許就回 None；超過上限回傳要等幾秒。"""
        rule = self._rules.get(path)
        if rule is None:
            return None
        key = (path, client)
        now = self._clock()
        with self._lock:
            tokens, last = self._buckets.pop(key, (rule.capacity, now))
            tokens = min(rule.capacity, tokens + (now - last) * rule.refill_per_second)
            if tokens >= 1:
                self._buckets[key] = (tokens - 1, now)
                wait = None
            else:
                self._buckets[key] = (tokens, now)
                wait = (1 - tokens) / rule.refill_per_second
            while len(self._buckets) > self._max_keys:
                self._buckets.popitem(last=False)
        return wait


def client_ip(request: Request, trusted_proxy_hops: int) -> str:
    """找出使用者的 IP。

    trusted_proxy_hops=0：直接用連線來源（本機、或前面是 nginx 時其實不會用到限流）。
    trusted_proxy_hops=N：前面有 N 層自己信任的代理，各自把來源接在 X-Forwarded-For 最後面；
    取從右邊數來第 N 個。最左邊的值使用者可以自己亂填，不能拿來限流。
    """
    fallback = request.client.host if request.client else "unknown"
    if trusted_proxy_hops <= 0:
        return fallback
    forwarded = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",")]
    forwarded = [part for part in forwarded if part]
    if len(forwarded) >= trusted_proxy_hops:
        return forwarded[-trusted_proxy_hops]
    # 筆數不夠代表設定和實際代理層數不符；不用使用者可以自己填的值
    return fallback


def retry_after_header(wait: float) -> str:
    return str(max(1, math.ceil(wait)))


def env_rate_limit() -> tuple[bool, int]:
    """ELENS_RATE_LIMIT=1 開啟限流；ELENS_TRUSTED_PROXY_HOPS 是前面信任的代理層數。"""
    enabled = os.environ.get("ELENS_RATE_LIMIT", "") == "1"
    hops = int(os.environ.get("ELENS_TRUSTED_PROXY_HOPS", "0") or "0")
    return enabled, hops
