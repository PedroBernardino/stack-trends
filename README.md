# stack-trends

Which skills do remote engineering jobs ask for, week by week?

stack-trends collects job postings from public job board APIs (Greenhouse, Lever, Ashby), uses an LLM with structured outputs to extract the skills each posting asks for, and publishes a weekly static report with the aggregated trends. Only aggregates and links to the original postings are published, never the posting text.

> Status: early work. The collection step (milestone 1) is in progress, so most of what is described below does not exist yet. See [Roadmap](#roadmap).

## Why

Most "top skills" lists are opinion pieces or surveys. I wanted numbers from the postings themselves, and I wanted a real project to practice the parts of LLM work that are hard to get right in production: structured extraction, evals against a hand-labeled set, cost tracking and caching.

## How it works

```mermaid
flowchart LR
  API[Job board APIs] --> COL[collector] --> DB[(Postgres + pgvector)]
  DB --> EXT[LLM skill extractor] --> DB
  DB --> REP[weekly report builder] --> HTML[static HTML report]
```

More detail in [docs/architecture.md](docs/architecture.md). Design decisions are recorded as ADRs in [docs/adr/](docs/adr/).

## Running locally

Requirements: Docker with the compose plugin, [uv](https://docs.astral.sh/uv/) and make.

```bash
make install   # dependencies and git hooks
make up        # Postgres + pgvector on localhost:5432
make migrate   # create or update the schema
make check     # lint, tests and build, same as CI
```

`make test` runs only the fast tests. `make test-integration` starts a throwaway Postgres with [testcontainers](https://testcontainers.com/), so it needs Docker but not `make up`, and it never touches your local database.

Settings come from environment variables. Copy `.env.example` to `.env` to override the defaults.

## Where it runs

Not deployed yet (planned for M3). The target is an Oracle Cloud Always Free VM with 1/8 of an OCPU, 1 GB of RAM and other small projects on the same machine. I picked it on purpose to keep the running cost at zero, and that limit shapes most of the design:

- The worker is not a service. Cron starts a container once a day with a 256 MB memory limit; it collects, writes and exits. Nothing stays in memory between runs.
- Postgres does not run on the VM, because a resident Postgres does not fit in the memory left. Production uses a free-tier managed Postgres; local development uses the container from `make up`.
- Only normalized jobs are stored, not the raw API responses. A single Greenhouse board with full descriptions can be several MB, and free-tier databases have little storage. The cost is that changing the normalization means fetching again, which only costs time.
- Companies are processed one at a time, so peak memory depends on the largest board, not on how many companies are in the list.
- The report is static HTML, so serving it needs no application process.

The LLM cache planned for M2 stays small for the same reason: it keeps one extraction result per unique posting text, not the model responses.

## Roadmap

| Milestone | Scope |
|---|---|
| M1: collection | Greenhouse and Lever collectors, normalized job model with open and closed lifecycle, deduplication |
| M2: extraction | Canonical skill taxonomy, LLM extraction with structured outputs, versioned cache, evals on a labeled set |
| M3: report | Weekly static report published by a scheduled worker |
| M4: search | Embeddings, semantic search on pgvector, profile-to-job matching |
| M5: MCP | MCP server to query jobs and skill trends from an assistant |

## Limitations

- The sample only covers companies that publish jobs through Greenhouse, Lever or Ashby. That skews toward US and European startups and scale-ups, so the report describes that slice of the market, not the whole market.

## License

MIT. See [LICENSE](LICENSE).

## Acknowledgments

I built this with AI coding assistants. The architecture and design decisions are mine, and I reviewed every change before it was merged.
