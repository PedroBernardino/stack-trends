import json
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from stack_trends.fetcher import Fetcher
from stack_trends.lever import MAX_PAGES, fetch_lever, parse_lever

# Synthetic: real Lever structure, invented company and text. Real responses
# are not committed because the repository must not republish posting text.
FIXTURE = Path(__file__).parent / "fixtures" / "lever_examplecorp.json"

Handler = Callable[[httpx.Request], httpx.Response]


def load_jobs() -> list[Any]:
    jobs: list[Any] = json.loads(FIXTURE.read_text())
    return jobs


def paged_api(jobs: list[Any], requests: list[httpx.Request]) -> Handler:
    """Serves `jobs` the way Lever does, honoring skip and limit."""

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        skip = int(request.url.params["skip"])
        limit = int(request.url.params["limit"])
        return httpx.Response(200, json=jobs[skip : skip + limit])

    return handler


def fetch(handler: Handler, page_size: int) -> list[Any]:
    # No real sleeping: the one-second gap between requests is tested in test_fetcher.
    with Fetcher(transport=httpx.MockTransport(handler), sleep=lambda _: None) as fetcher:
        return fetch_lever(fetcher, "examplecorp", page_size=page_size)


def test_maps_fields_to_the_job_model() -> None:
    job = parse_lever("examplecorp", load_jobs())[0]

    assert job.source == "lever"
    assert job.company == "examplecorp"
    assert job.external_id == "0e6f3a1c-1111-4c2a-9d1e-000000000001"
    assert job.title == "Senior Backend Engineer"
    assert job.url == "https://jobs.lever.co/examplecorp/0e6f3a1c-1111-4c2a-9d1e-000000000001"
    assert job.location == "Remote, US"
    assert job.posted_at == datetime(2026, 10, 26, 7, 33, 20, tzinfo=UTC)


def test_description_joins_intro_sections_and_closing_in_page_order() -> None:
    job = parse_lever("examplecorp", load_jobs())[0]

    assert job.description == (
        "Example Corp builds tools for small teams.\n"
        "\n"
        "We are hiring a backend engineer.\n"
        "\n"
        "What you will do\n"
        "\n"
        "- Build APIs in Python\n"
        "- Run Postgres & Redis\n"
        "\n"
        "What we look for\n"
        "\n"
        "- Five years writing Go or Python\n"
        "\n"
        "Apply\n"
        "today."
    )


def test_salary_is_in_whole_units_with_the_raw_interval() -> None:
    job = parse_lever("examplecorp", load_jobs())[0]

    assert job.salary_min == Decimal("150000")
    assert job.salary_max == Decimal("185000.5")
    assert job.salary_currency == "USD"
    assert job.salary_period == "per-year-salary"


def test_remote_comes_from_the_workplace_type() -> None:
    remote, hybrid, onsite, unspecified = parse_lever("examplecorp", load_jobs())

    assert remote.remote is True
    assert hybrid.remote is False
    assert onsite.remote is False
    assert unspecified.remote is None


def test_optional_fields_can_be_missing() -> None:
    job = parse_lever("examplecorp", load_jobs())[3]

    assert job.location is None
    assert job.posted_at is None
    assert job.description == ""
    assert job.salary_min is None
    assert job.salary_period is None


def test_one_invalid_job_fails_the_whole_site() -> None:
    jobs = load_jobs()
    del jobs[1]["text"]

    with pytest.raises(ValueError, match="000000000002"):
        parse_lever("examplecorp", jobs)


def test_fetch_follows_pages_until_a_short_one() -> None:
    requests: list[httpx.Request] = []

    jobs = fetch(paged_api(load_jobs(), requests), page_size=3)

    assert [job.title for job in jobs] == [job["text"] for job in load_jobs()]
    assert [r.url.params["skip"] for r in requests] == ["0", "3"]
    assert {r.url.path for r in requests} == {"/v0/postings/examplecorp"}
    assert {r.url.params["mode"] for r in requests} == {"json"}


def test_fetch_reads_an_empty_last_page_when_the_count_fills_every_page() -> None:
    requests: list[httpx.Request] = []

    jobs = fetch(paged_api(load_jobs(), requests), page_size=2)

    assert len(jobs) == 4
    assert [r.url.params["skip"] for r in requests] == ["0", "2", "4"]


def test_fetch_gives_up_when_pages_never_end() -> None:
    requests: list[httpx.Request] = []
    first = load_jobs()[0]

    def ignores_skip(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=[first])

    with pytest.raises(ValueError, match="more than"):
        fetch(ignores_skip, page_size=1)
    assert len(requests) == MAX_PAGES


def test_fetch_rejects_a_response_that_is_not_a_list() -> None:
    def error_body(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": False, "error": "Document not found"})

    with pytest.raises(ValueError, match="expected a list"):
        fetch(error_body, page_size=2)
