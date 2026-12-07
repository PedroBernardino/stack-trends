"""Write collected jobs to Postgres and keep their open/closed lifecycle."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg

from stack_trends.jobs import JobPosting, Source


@dataclass(frozen=True)
class SyncResult:
    """What one sync did. The four counts do not overlap."""

    inserted: int = 0
    updated: int = 0
    reopened: int = 0
    closed: int = 0


_UPSERT = """
    insert into jobs (
        source, company, external_id, title, url, description, location, remote,
        posted_at, salary_min, salary_max, salary_currency, salary_period,
        content_hash, first_seen_at, last_seen_at
    )
    values (
        %(source)s, %(company)s, %(external_id)s, %(title)s, %(url)s, %(description)s,
        %(location)s, %(remote)s, %(posted_at)s, %(salary_min)s, %(salary_max)s,
        %(salary_currency)s, %(salary_period)s, %(content_hash)s, %(run)s, %(run)s
    )
    on conflict (source, company, external_id) do update set
        title = excluded.title,
        url = excluded.url,
        description = excluded.description,
        location = excluded.location,
        remote = excluded.remote,
        posted_at = excluded.posted_at,
        salary_min = excluded.salary_min,
        salary_max = excluded.salary_max,
        salary_currency = excluded.salary_currency,
        salary_period = excluded.salary_period,
        content_hash = excluded.content_hash,
        last_seen_at = excluded.last_seen_at,
        closed_at = null
    -- Postgres 18: "old" is the row before the update, all nulls on a plain insert.
    returning old.id is null, old.closed_at is not null
"""

_CLOSE_MISSING = """
    update jobs set closed_at = %(run)s
    where source = %(source)s and company = %(company)s
      and closed_at is null and last_seen_at < %(run)s
"""


def sync_company(
    conn: psycopg.Connection[Any],
    source: Source,
    company: str,
    jobs: Sequence[JobPosting],
    run_started_at: datetime,
) -> SyncResult:
    """Upsert one company's jobs and close the ones missing from this fetch.

    `jobs` must be the company's complete list. A collector that hits an error
    or cannot reach the end of the pagination must raise instead of returning
    what it has, because every job left out of the list gets closed here.

    `run_started_at` is shared by every company in a run. Jobs seen in this sync
    get it as `last_seen_at`, so jobs with an older value are the missing ones.
    This assumes runs do not overlap: an older run finishing after a newer one
    would move `last_seen_at` back, which the `jobs_seen_order` constraint turns
    into a failed transaction instead of wrong data.
    """
    if run_started_at.tzinfo is None:
        raise ValueError("run_started_at must be timezone-aware")
    others = {(job.source, job.company) for job in jobs} - {(source, company)}
    if others:
        # Closing is scoped by (source, company), so a stray job would be
        # written under one company while the jobs of another get closed.
        raise ValueError(f"jobs from other companies in {source}/{company}: {sorted(others)}")
    if not jobs:
        # An empty board is far more likely an API problem than a company
        # closing every opening at once (ADR 0001), so it closes nothing.
        return SyncResult()

    # Lever pages with skip/limit, so a job can show up on two pages when the
    # list shifts during a fetch. Postgres rejects an upsert that touches the
    # same row twice in one statement. The last copy wins.
    unique = {job.external_id: job for job in jobs}
    params = [
        job.model_dump() | {"content_hash": job.content_hash, "run": run_started_at}
        for job in unique.values()
    ]

    inserted = reopened = 0
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(_UPSERT, params, returning=True)
        for _ in cur.results():
            row = cur.fetchone()
            assert row is not None
            was_inserted, was_reopened = row
            inserted += was_inserted
            reopened += was_reopened
        # TODO: no guard against closing a large share of a company's jobs in
        # one run (an API answering 200 with a partial list). Issue #15 decides
        # whether it is needed, once there is production data to pick a limit.
        cur.execute(_CLOSE_MISSING, {"run": run_started_at, "source": source, "company": company})
        closed = cur.rowcount

    return SyncResult(
        inserted=inserted,
        updated=len(params) - inserted - reopened,
        reopened=reopened,
        closed=closed,
    )
