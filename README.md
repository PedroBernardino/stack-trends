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
make check     # lint, tests and build, same as CI
```

Settings come from environment variables. Copy `.env.example` to `.env` to override the defaults.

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

I used AI assistants for code review and boilerplate. Architecture, design decisions and core code are mine.
