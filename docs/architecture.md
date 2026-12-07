# Architecture

This is the target design. Components are built milestone by milestone, and this page is updated when one lands.

```mermaid
flowchart LR
  subgraph Sources
    GH[Greenhouse API]
    LV[Lever API]
    AS[Ashby API]
  end
  Sources --> COL[collector] --> NORM[normalizer]
  NORM --> DB[(Postgres + pgvector)]
  DB --> EXT[LLM extractor<br/>structured output + cache]
  EXT --> DB
  DB --> REP[report builder] --> HTML[static weekly report]
  DB --> MCP[MCP server<br/>local, stdio]
  DB --> MATCH[profile matcher]
  EV[labeled eval set] -.-> EXT
```

## Components

| Component | Milestone | Responsibility |
|---|---|---|
| collector | M1 | Fetch postings per company from each job board API |
| normalizer | M1 | Map each source to one job model; track `first_seen_at`, `last_seen_at`, `closed_at` |
| LLM extractor | M2 | Extract required and nice-to-have skills, seniority and region with a validated schema |
| report builder | M3 | Render weekly aggregates to static HTML |
| profile matcher | M4 | Score how well a job matches a profile given in local config |
| MCP server | M5 | Expose search and trend queries to an assistant over stdio |

## Runtime

- Local development: Postgres with pgvector in Docker (`make up`), schema applied with `make migrate`.
- Data model: one `jobs` table keyed by `(source, company, external_id)`, with a `content_hash` of the normalized title and description to spot reposts. The schema lives in numbered SQL files under `src/stack_trends/migrations/`.
- Production: a short-lived worker container started by cron on a small VM. It is not a long-running service and runs with a 256 MB memory limit.
- Storage: only normalized jobs are kept, never raw API responses. The reasons and the other limits that come from the VM are in the README, under [Where it runs](../README.md#where-it-runs).

## Decisions

- [0001. Collect from public job board APIs instead of scraping](adr/0001-public-job-board-apis.md)
- [0002. Postgres with pgvector, accessed with plain SQL](adr/0002-postgres-pgvector-plain-sql.md)
