from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from stack_trends.migrate import apply_migrations


def migrate(url: str) -> list[str]:
    with psycopg.connect(url) as conn:
        return apply_migrations(conn)


def test_applies_each_migration_once(empty_database_url: str) -> None:
    assert migrate(empty_database_url) == ["0001_create_jobs"]
    assert migrate(empty_database_url) == []


def test_concurrent_runs_apply_each_migration_once(empty_database_url: str) -> None:
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(migrate, [empty_database_url] * 2))

    assert sorted(results) == [[], ["0001_create_jobs"]]


def test_jobs_rejects_duplicate_natural_key(empty_database_url: str) -> None:
    migrate(empty_database_url)
    insert = """
        insert into jobs (source, company, external_id, title, url, description,
                          content_hash, first_seen_at, last_seen_at)
        values ('greenhouse', 'examplecorp', '123', 'Backend Engineer',
                'https://example.com/jobs/123', '', 'hash', now(), now())
    """

    with psycopg.connect(empty_database_url) as conn:
        conn.execute(insert)
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(insert)
