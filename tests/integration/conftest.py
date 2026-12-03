from collections.abc import Iterator

import pytest
from testcontainers.community.postgres import PostgresContainer

# Keep in sync with compose.yaml, so tests run on the same Postgres and pgvector as local dev.
POSTGRES_IMAGE = "pgvector/pgvector:pg18"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """URL of a throwaway Postgres started once per test session."""
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as postgres:
        yield postgres.get_connection_url()
