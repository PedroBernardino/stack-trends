# Changelog

All notable changes to this project are documented here. Versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Added

- Lever collector, paginated, with remote, hybrid or onsite taken from the posting's workplace type.
- Greenhouse collector, with salary ranges when the company publishes them, and an HTTP client with a per-host rate limit and retries.
- `sync_company`: upserts a company's jobs, closes the ones missing from a fetch and reopens the ones that come back.
- Normalized job model (`JobPosting`) with a whitespace-insensitive content hash.
- `jobs` table and a migration runner (`make migrate`).
- ADR 0002: Postgres with pgvector, accessed with plain SQL.
- Integration tests against a throwaway Postgres container, locally and in CI (`make test-integration`).
- ADR 0001: collect from public job board APIs instead of scraping.
- Project setup: uv project, ruff, mypy, pytest, pre-commit, Makefile, Postgres + pgvector in Docker Compose, CI on GitHub Actions.
