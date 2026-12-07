from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from psycopg.rows import dict_row

from stack_trends.jobs import JobPosting
from stack_trends.store import SyncResult, sync_company

RUN_1 = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
RUN_2 = RUN_1 + timedelta(days=1)
RUN_3 = RUN_2 + timedelta(days=1)

Conn = psycopg.Connection[Any]


def make_job(external_id: str, **overrides: Any) -> JobPosting:
    fields: dict[str, Any] = {
        "source": "greenhouse",
        "company": "examplecorp",
        "external_id": external_id,
        "title": f"Engineer {external_id}",
        "url": f"https://example.com/jobs/{external_id}",
        "description": "Build APIs in Python.",
    }
    return JobPosting(**(fields | overrides))


def sync(
    conn: Conn, jobs: list[JobPosting], run: datetime, company: str = "examplecorp"
) -> SyncResult:
    return sync_company(conn, "greenhouse", company, jobs, run)


def job_row(conn: Conn, external_id: str) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute("select * from jobs where external_id = %s", (external_id,)).fetchone()
    assert row is not None
    return row


def count_jobs(conn: Conn) -> int:
    row = conn.execute("select count(*) from jobs").fetchone()
    assert row is not None
    return int(row[0])


def test_first_sync_inserts_open_jobs(conn: Conn) -> None:
    result = sync(conn, [make_job("1"), make_job("2")], RUN_1)

    assert result == SyncResult(inserted=2)
    row = job_row(conn, "1")
    assert row["first_seen_at"] == row["last_seen_at"] == RUN_1
    assert row["closed_at"] is None
    assert row["content_hash"] == make_job("1").content_hash


def test_same_collection_twice_only_moves_last_seen(conn: Conn) -> None:
    jobs = [make_job("1"), make_job("2")]
    sync(conn, jobs, RUN_1)

    result = sync(conn, jobs, RUN_2)

    assert result == SyncResult(updated=2)
    assert count_jobs(conn) == 2
    row = job_row(conn, "1")
    assert row["first_seen_at"] == RUN_1
    assert row["last_seen_at"] == RUN_2
    assert row["closed_at"] is None


def test_edited_job_is_updated(conn: Conn) -> None:
    sync(conn, [make_job("1")], RUN_1)
    edited = make_job("1", description="Build APIs in Go.")

    sync(conn, [edited], RUN_2)

    row = job_row(conn, "1")
    assert row["description"] == "Build APIs in Go."
    assert row["content_hash"] == edited.content_hash


def test_job_missing_from_fetch_is_closed(conn: Conn) -> None:
    sync(conn, [make_job("1"), make_job("2")], RUN_1)

    result = sync(conn, [make_job("1")], RUN_2)

    assert result == SyncResult(updated=1, closed=1)
    assert job_row(conn, "2")["closed_at"] == RUN_2
    assert job_row(conn, "1")["closed_at"] is None


def test_empty_fetch_closes_nothing(conn: Conn) -> None:
    sync(conn, [make_job("1")], RUN_1)

    result = sync(conn, [], RUN_2)

    assert result == SyncResult()
    row = job_row(conn, "1")
    assert row["closed_at"] is None
    assert row["last_seen_at"] == RUN_1


def test_closed_job_that_returns_is_reopened(conn: Conn) -> None:
    sync(conn, [make_job("1"), make_job("2")], RUN_1)
    sync(conn, [make_job("1")], RUN_2)

    result = sync(conn, [make_job("1"), make_job("2")], RUN_3)

    assert result == SyncResult(updated=1, reopened=1)
    row = job_row(conn, "2")
    assert row["closed_at"] is None
    assert row["first_seen_at"] == RUN_1
    assert row["last_seen_at"] == RUN_3


def test_duplicate_job_in_one_fetch_keeps_the_last_copy(conn: Conn) -> None:
    jobs = [make_job("1", title="First copy"), make_job("1", title="Second copy")]

    result = sync(conn, jobs, RUN_1)

    assert result == SyncResult(inserted=1)
    assert job_row(conn, "1")["title"] == "Second copy"


def test_sync_does_not_close_jobs_of_other_companies(conn: Conn) -> None:
    sync(conn, [make_job("1")], RUN_1)
    sync(conn, [make_job("2", company="othercorp")], RUN_1, company="othercorp")

    sync(conn, [make_job("3")], RUN_2)

    assert job_row(conn, "1")["closed_at"] == RUN_2
    assert job_row(conn, "2")["closed_at"] is None


def test_job_from_another_company_is_rejected(conn: Conn) -> None:
    with pytest.raises(ValueError, match="othercorp"):
        sync(conn, [make_job("1", company="othercorp")], RUN_1)

    assert count_jobs(conn) == 0


def test_naive_run_time_is_rejected(conn: Conn) -> None:
    with pytest.raises(ValueError, match="timezone"):
        sync(conn, [make_job("1")], datetime(2026, 12, 1, 6, 0))
