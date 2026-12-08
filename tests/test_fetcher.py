from collections.abc import Callable

import httpx
import pytest

from stack_trends.fetcher import USER_AGENT, Fetcher, FetchError

URL = "https://api.example.com/jobs"
Handler = Callable[[httpx.Request], httpx.Response]


class FakeTime:
    """A clock that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def replay(*responses: httpx.Response | Exception) -> tuple[Handler, list[httpx.Request]]:
    """A handler that answers with the given responses in order and records requests."""
    queue = list(responses)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return handler, requests


def make_fetcher(handler: Handler, time: FakeTime) -> Fetcher:
    return Fetcher(transport=httpx.MockTransport(handler), sleep=time.sleep, clock=time.clock)


def test_sends_the_user_agent_from_adr_0001() -> None:
    handler, requests = replay(httpx.Response(200, json=[]))

    make_fetcher(handler, FakeTime()).get_json(URL)

    assert requests[0].headers["User-Agent"] == USER_AGENT
    assert USER_AGENT.startswith("stack-trends/")
    assert "(+https://github.com/PedroBernardino/stack-trends)" in USER_AGENT


def test_retries_a_server_error_with_backoff() -> None:
    time = FakeTime()
    handler, requests = replay(httpx.Response(503), httpx.Response(200, json={"ok": True}))

    assert make_fetcher(handler, time).get_json(URL) == {"ok": True}
    assert len(requests) == 2
    assert time.sleeps == [1.0]


def test_retries_a_network_error() -> None:
    time = FakeTime()
    handler, requests = replay(httpx.ReadTimeout("slow"), httpx.Response(200, json=[]))

    assert make_fetcher(handler, time).get_json(URL) == []
    assert len(requests) == 2


def test_gives_up_after_three_attempts() -> None:
    time = FakeTime()
    handler, requests = replay(httpx.Response(500), httpx.Response(502), httpx.Response(503))

    with pytest.raises(FetchError, match="503 after 3 attempts"):
        make_fetcher(handler, time).get_json(URL)
    assert len(requests) == 3
    assert time.sleeps == [1.0, 2.0]


def test_honors_retry_after_on_429() -> None:
    time = FakeTime()
    handler, _ = replay(
        httpx.Response(429, headers={"Retry-After": "5"}), httpx.Response(200, json=[])
    )

    make_fetcher(handler, time).get_json(URL)

    assert time.sleeps == [5.0]


def test_gives_up_when_retry_after_is_too_long() -> None:
    handler, requests = replay(httpx.Response(429, headers={"Retry-After": "3600"}))

    with pytest.raises(FetchError, match="too long"):
        make_fetcher(handler, FakeTime()).get_json(URL)
    assert len(requests) == 1


def test_does_not_retry_a_client_error() -> None:
    handler, requests = replay(httpx.Response(404, json={"error": "Job not found"}))

    with pytest.raises(FetchError, match="404"):
        make_fetcher(handler, FakeTime()).get_json(URL)
    assert len(requests) == 1


def test_body_that_is_not_json_is_an_error() -> None:
    handler, _ = replay(httpx.Response(200, text="<html>maintenance</html>"))

    with pytest.raises(FetchError, match="not JSON"):
        make_fetcher(handler, FakeTime()).get_json(URL)


def test_waits_between_requests_to_the_same_host() -> None:
    time = FakeTime()
    handler, _ = replay(httpx.Response(200, json=[]), httpx.Response(200, json=[]))
    fetcher = make_fetcher(handler, time)

    fetcher.get_json(URL)
    fetcher.get_json(URL)

    assert time.sleeps == [1.0]


def test_does_not_wait_between_different_hosts() -> None:
    time = FakeTime()
    handler, _ = replay(httpx.Response(200, json=[]), httpx.Response(200, json=[]))
    fetcher = make_fetcher(handler, time)

    fetcher.get_json("https://a.example.com/jobs")
    fetcher.get_json("https://b.example.com/jobs")

    assert time.sleeps == []
