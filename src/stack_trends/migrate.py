"""Apply the SQL files in stack_trends/migrations, in name order, once each.

Run with `python -m stack_trends.migrate`. DATABASE_URL picks the database.
"""

import os
from importlib import resources
from typing import Any

import psycopg

DEFAULT_DATABASE_URL = "postgresql://stack_trends:stack_trends@localhost:5432/stack_trends"

# Arbitrary. It only has to be the same in every process that runs migrations
# and different from any other advisory lock taken in this database.
_LOCK_ID = 7_310_524_001


def _migrations() -> list[tuple[str, str]]:
    """(version, sql) for every migration file, sorted by version."""
    folder = resources.files("stack_trends") / "migrations"
    return sorted(
        (entry.name.removesuffix(".sql"), entry.read_text(encoding="utf-8"))
        for entry in folder.iterdir()
        if entry.name.endswith(".sql")
    )


def apply_migrations(conn: psycopg.Connection[Any]) -> list[str]:
    """Apply pending migrations and return their versions, oldest first.

    Everything runs in one transaction, so a failing migration leaves the
    database as it was before the call, including the earlier ones.
    """
    applied: list[str] = []
    with conn.transaction():
        # Two runs starting together (cron overlapping a manual run) would both
        # see the same migration as pending. The lock makes the second one wait,
        # and it is released on commit or rollback.
        conn.execute("select pg_advisory_xact_lock(%s)", (_LOCK_ID,))
        conn.execute(
            """
            create table if not exists schema_migrations (
                version text primary key,
                applied_at timestamptz not null default now()
            )
            """
        )
        done = {row[0] for row in conn.execute("select version from schema_migrations")}
        for version, sql in _migrations():
            if version in done:
                continue
            # No parameters, so psycopg sends this as a simple query, which
            # allows several statements in one file.
            conn.execute(sql)
            conn.execute("insert into schema_migrations (version) values (%s)", (version,))
            applied.append(version)
    return applied


def main() -> None:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    with psycopg.connect(url) as conn:
        applied = apply_migrations(conn)
    if applied:
        print("applied:", ", ".join(applied))
    else:
        print("nothing to apply")


if __name__ == "__main__":
    main()
