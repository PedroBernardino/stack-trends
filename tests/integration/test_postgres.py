import psycopg


def test_pgvector_extension_is_available(database_url: str) -> None:
    with psycopg.connect(database_url) as conn:
        conn.execute("create extension if not exists vector")
        row = conn.execute(
            "select extversion from pg_extension where extname = 'vector'"
        ).fetchone()

    assert row is not None
