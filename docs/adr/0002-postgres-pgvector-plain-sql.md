# 0002. Postgres with pgvector, accessed with plain SQL

- Status: Accepted
- Date: 2026-12-07

## Context

The project stores normalized job postings and their lifecycle (first seen, last seen, closed). M2 adds extracted skills, and M4 adds embeddings for semantic search. The volume is small: a few hundred companies with tens of jobs each means tens of thousands of rows, growing slowly as closed jobs are kept for history.

Production is a VM with 1 GB of RAM shared with other projects (see [Where it runs](../../README.md#where-it-runs)). A resident Postgres does not fit there.

Two options were realistic:

| | SQLite + sqlite-vec | Postgres + pgvector |
|---|---|---|
| Fits the volume | Yes, easily | Yes |
| Where it runs in production | A file on the VM, no extra process | A managed free-tier database, outside the VM |
| Vector search | sqlite-vec extension, smaller ecosystem | pgvector, with HNSW and IVFFlat indexes |
| Survives losing the VM | Only with backups I would have to build | Yes, the data is not on the VM |
| Concurrent reader while the worker writes (M5 MCP server) | Possible with WAL, one writer at a time | Yes |

Being honest about it: SQLite would handle this volume. The choice below is not about scale.

For data access, the operations are set-based: a bulk upsert with `ON CONFLICT`, one `UPDATE` that closes jobs missing from a run, weekly aggregations with window functions, and pgvector distance operators. An ORM helps most with object graphs and CRUD, which this project does not have.

## Decision

- Postgres 18 with pgvector, the same image (`pgvector/pgvector:pg18`) locally, in integration tests and as the target for the managed database.
- Production uses a free-tier managed Postgres, picked in M3. The VM keeps no data.
- Plain SQL through psycopg 3. No ORM.
- Schema changes are numbered SQL files in `src/stack_trends/migrations/`, applied by a small runner (`make migrate`). It takes an advisory lock, applies all pending files in one transaction and records them in `schema_migrations`. No down migrations: a mistake is fixed by a new migration.

## Consequences

- Data survives if the free-tier VM is reclaimed or rebuilt, and the worker stays inside its 256 MB limit.
- pgvector is what most teams use for semantic search on Postgres, so M4 uses the same tool as production systems I would work on.
- Production depends on the network and on a free tier. Free tiers have storage limits in the hundreds of MB and some pause idle databases, so the worker must tolerate a slow first connection, and raw API responses are not stored (see the README).
- SQL is checked only when it runs. Integration tests against a real Postgres container cover every query, which is why they exist from M1.
- Mapping rows to models is manual. psycopg row factories keep it short.
- The SQL uses Postgres features (`ON CONFLICT`, pgvector), so moving to another database means rewriting queries. That is accepted.
- If the project grows CRUD-style code, such as an API with many entities, revisit SQLAlchemy and Alembic. The migration files and the `schema_migrations` table would carry over.
