import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from testcontainers.community.postgres import PostgresContainer

# Keep in sync with compose.yaml, so tests run on the same Postgres and pgvector as local dev.
POSTGRES_IMAGE = "pgvector/pgvector:pg18"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """URL of a throwaway Postgres started once per test session."""
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as postgres:
        yield postgres.get_connection_url()


@pytest.fixture
def empty_database_url(database_url: str) -> Iterator[str]:
    """A new database on the shared container, dropped after the test.

    Creating a database takes milliseconds, while a container takes seconds,
    so tests get isolation without paying for a container each.
    """
    name = f"test_{uuid.uuid4().hex}"
    # create/drop database cannot run inside a transaction.
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
    yield make_conninfo(database_url, dbname=name)
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("drop database {} with (force)").format(sql.Identifier(name)))
