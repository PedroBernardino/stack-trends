import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest

from stack_trends.fetcher import Fetcher
from stack_trends.greenhouse import fetch_greenhouse, html_to_text, parse_greenhouse

# Synthetic: real Greenhouse structure, invented company and text. Real responses
# are not committed because the repository must not republish posting text.
FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_examplecorp.json"


def load_payload() -> Any:
    return json.loads(FIXTURE.read_text())


def test_maps_fields_to_the_job_model() -> None:
    job = parse_greenhouse("examplecorp", load_payload())[0]

    assert job.source == "greenhouse"
    assert job.company == "examplecorp"
    assert job.external_id == "1001"
    assert job.title == "Backend Engineer"
    assert job.url == "https://job-boards.greenhouse.io/examplecorp/jobs/1001"
    assert job.location == "Remote, Canada; Remote, United States"
    assert job.posted_at == datetime(2026, 10, 23, 22, 47, 7, tzinfo=UTC)


def test_description_is_plain_text_with_paragraphs_and_list_items() -> None:
    job = parse_greenhouse("examplecorp", load_payload())[0]

    assert job.description == (
        "Example Corp builds tools for small teams.\n"
        "\n"
        "What you will do\n"
        "\n"
        "- Build APIs in Python\n"
        "- Run Postgres & Redis\n"
        "\n"
        "Apply\n"
        "today."
    )


def test_salary_comes_from_the_first_pay_range() -> None:
    job = parse_greenhouse("examplecorp", load_payload())[0]

    assert job.salary_min == Decimal("115200")
    assert job.salary_max == Decimal("162000")
    assert job.salary_currency == "USD"
    assert job.salary_period is None


def test_remote_is_unknown_unless_the_location_says_remote() -> None:
    remote, berlin, blank = parse_greenhouse("examplecorp", load_payload())

    assert remote.remote is True
    assert berlin.remote is None
    assert blank.remote is None


def test_optional_fields_can_be_missing() -> None:
    job = parse_greenhouse("examplecorp", load_payload())[2]

    assert job.location is None
    assert job.posted_at is None
    assert job.description == ""
    assert job.salary_min is None


def test_count_different_from_meta_total_is_rejected() -> None:
    payload = load_payload()
    payload["meta"]["total"] = 4

    with pytest.raises(ValueError, match=r"meta\.total"):
        parse_greenhouse("examplecorp", payload)


def test_one_invalid_job_fails_the_whole_board() -> None:
    payload = load_payload()
    del payload["jobs"][1]["title"]

    with pytest.raises(ValueError, match="1002"):
        parse_greenhouse("examplecorp", payload)


@pytest.mark.parametrize(
    ("escaped", "text"),
    [
        ("", ""),
        ("&lt;p&gt;One&lt;/p&gt;&lt;p&gt;Two&lt;/p&gt;", "One\n\nTwo"),
        ("&lt;p&gt;Fish &amp;amp; chips&lt;/p&gt;", "Fish & chips"),
        ("&lt;p&gt;  lots   of\n spaces &lt;/p&gt;", "lots of spaces"),
    ],
)
def test_html_to_text(escaped: str, text: str) -> None:
    assert html_to_text(escaped) == text


def test_fetch_requests_the_board_with_content_and_pay() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=load_payload())

    with Fetcher(transport=httpx.MockTransport(handler)) as fetcher:
        jobs = fetch_greenhouse(fetcher, "examplecorp")

    assert len(jobs) == 3
    (request,) = requests
    assert request.url.path == "/v1/boards/examplecorp/jobs"
    assert request.url.params["content"] == "true"
    assert request.url.params["pay_transparency"] == "true"
