# Changelog

All notable changes to this project are documented here. Versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Added

- Integration tests against a throwaway Postgres container, locally and in CI (`make test-integration`).
- ADR 0001: collect from public job board APIs instead of scraping.
- Project setup: uv project, ruff, mypy, pytest, pre-commit, Makefile, Postgres + pgvector in Docker Compose, CI on GitHub Actions.
