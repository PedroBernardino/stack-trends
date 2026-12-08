"""HTTP client for the job board APIs, following the client rules in ADR 0001."""

import time
from collections.abc import Callable
from importlib.metadata import version
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlsplit

import httpx

USER_AGENT = (
    f"stack-trends/{version('stack-trends')} (+https://github.com/PedroBernardino/stack-trends)"
)
# A full Greenhouse board is several MB, so reads get more time than connects.
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MIN_INTERVAL = 1.0
MAX_ATTEMPTS = 3
# A server asking for a longer pause than this gets it: we give up on the
# company until the next daily run instead of holding the whole run.
MAX_RETRY_AFTER = 60.0


class FetchError(Exception):
    """A request failed for good: a 4xx, retries used up, or a body that is not JSON."""


class Fetcher:
    """GET JSON with a per-host rate limit and retries on 429, 5xx and network errors."""

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, transport=transport
        )
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self._client.close()

    def get_json(self, url: str, params: dict[str, str] | None = None) -> Any:
        host = urlsplit(url).netloc
        for attempt in range(1, MAX_ATTEMPTS + 1):
            last_attempt = attempt == MAX_ATTEMPTS
            self._wait_turn(host)
            try:
                response = self._client.get(url, params=params)
            except httpx.TransportError as exc:
                if last_attempt:
                    raise FetchError(f"{url}: {exc!r} after {attempt} attempts") from exc
                self._sleep(_backoff(attempt))
                continue

            status = response.status_code
            if status == 429 or status >= 500:
                if last_attempt:
                    raise FetchError(f"{url}: HTTP {status} after {attempt} attempts")
                self._sleep(_retry_delay(response, attempt, url))
                continue
            if response.is_error:
                # Other 4xx (a 404 is usually a typo in the company list) will
                # not change by asking again.
                raise FetchError(f"{url}: HTTP {status}")
            try:
                return response.json()
            except ValueError as exc:
                raise FetchError(f"{url}: response is not JSON") from exc
        raise AssertionError("unreachable")

    def _wait_turn(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            wait = MIN_INTERVAL - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_request[host] = self._clock()


def _backoff(attempt: int) -> float:
    return float(2 ** (attempt - 1))


def _retry_delay(response: httpx.Response, attempt: int, url: str) -> float:
    header = response.headers.get("Retry-After")
    try:
        retry_after = float(header) if header is not None else None
    except ValueError:
        # Retry-After can also be an HTTP date. A date falls back to the normal
        # backoff; parsing it can wait until an API is seen sending one.
        retry_after = None
    if retry_after is None:
        return _backoff(attempt)
    if retry_after > MAX_RETRY_AFTER:
        raise FetchError(f"{url}: HTTP {response.status_code}, Retry-After {header}s is too long")
    return max(retry_after, _backoff(attempt))
