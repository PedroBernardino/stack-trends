from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from stack_trends.jobs import JobPosting


def make_job(**overrides: Any) -> JobPosting:
    fields: dict[str, Any] = {
        "source": "greenhouse",
        "company": "examplecorp",
        "external_id": "123",
        "title": "Backend Engineer",
        "url": "https://example.com/jobs/123",
        "description": "Build APIs in Python.\n\nWork with Postgres.",
    }
    return JobPosting(**(fields | overrides))


def test_hash_ignores_whitespace_differences() -> None:
    a = make_job(description="Build APIs in Python.\n\nWork with Postgres.")
    b = make_job(description="  Build APIs  in Python. Work\twith Postgres.  ")

    assert a.content_hash == b.content_hash


def test_hash_changes_when_text_changes() -> None:
    a = make_job(description="Build APIs in Python.")
    b = make_job(description="Build APIs in Go.")

    assert a.content_hash != b.content_hash


def test_hash_keeps_title_and_description_apart() -> None:
    a = make_job(title="Backend Engineer", description="Python")
    b = make_job(title="Backend", description="Engineer Python")

    assert a.content_hash != b.content_hash


def test_hash_does_not_depend_on_ids() -> None:
    original = make_job(external_id="123")
    repost = make_job(external_id="456")

    assert original.content_hash == repost.content_hash


def test_posted_at_without_timezone_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_job(posted_at=datetime(2026, 12, 1, 9, 0))


def test_posted_at_with_timezone_is_accepted() -> None:
    job = make_job(posted_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC))

    assert job.posted_at is not None


def test_remote_defaults_to_unknown() -> None:
    assert make_job().remote is None


@pytest.mark.parametrize("field", ["company", "external_id", "title", "url"])
def test_identity_fields_cannot_be_empty(field: str) -> None:
    with pytest.raises(ValidationError):
        make_job(**{field: ""})


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_job(salary="100k")


def test_unknown_source_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_job(source="linkedin")
