"""Collector for the Lever Postings API (see ADR 0001)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from stack_trends.fetcher import Fetcher
from stack_trends.jobs import JobPosting
from stack_trends.text import html_to_text

API_URL = "https://api.lever.co/v0/postings/{site}"
PAGE_SIZE = 100
# 5,000 jobs. A site past this more likely means the API stopped honoring
# skip and keeps sending the same page, so fail instead of looping forever.
MAX_PAGES = 50

# Hybrid counts as not remote because the report asks about remote jobs.
# "unspecified" or a missing field stays unknown.
_REMOTE = {"remote": True, "hybrid": False, "onsite": False}


def fetch_lever(fetcher: Fetcher, site: str, page_size: int = PAGE_SIZE) -> list[JobPosting]:
    """Every published job on a Lever site. Raises instead of returning a partial list.

    The pages are read in sequence. A job that closes between two requests
    shifts the rest back by one, so one job can be left out of this run and
    closed until the next one finds it again. A site takes a few seconds, so
    this should be rare; reopened jobs are the signal to watch.
    """
    jobs: list[Any] = []
    for page in range(MAX_PAGES):
        params = {"mode": "json", "skip": str(page * page_size), "limit": str(page_size)}
        batch = fetcher.get_json(API_URL.format(site=site), params=params)
        if not isinstance(batch, list):
            raise ValueError(f"lever/{site}: expected a list of jobs, got {type(batch).__name__}")
        jobs.extend(batch)
        # The response has no total. A short page is the only sign of the end,
        # and when the count is a multiple of page_size that page is empty.
        if len(batch) < page_size:
            return parse_lever(site, jobs)
    raise ValueError(f"lever/{site}: more than {MAX_PAGES} pages of {page_size} jobs")


def parse_lever(site: str, jobs: list[Any]) -> list[JobPosting]:
    postings = []
    for job in jobs:
        try:
            postings.append(_to_posting(site, job))
        except (KeyError, TypeError, ValueError) as exc:
            # Same initial strategy as Greenhouse: one bad job fails the site,
            # because skipping it would make sync_company close it.
            raise ValueError(f"lever/{site}: cannot parse job {job.get('id')!r}") from exc
    return postings


def _to_posting(site: str, job: dict[str, Any]) -> JobPosting:
    created_at = job.get("createdAt")
    salary = job.get("salaryRange") or {}
    return JobPosting(
        source="lever",
        # The site name is the key in our company list.
        company=site,
        external_id=job["id"],
        title=job["text"],
        url=job["hostedUrl"],
        description=_description(job),
        # A job can list several locations; this is the first of allLocations.
        location=(job.get("categories") or {}).get("location") or None,
        remote=_REMOTE.get(job.get("workplaceType") or ""),
        # Lever has no publish date. createdAt (epoch ms) is when the posting
        # was created, which can be before it went live.
        posted_at=datetime.fromtimestamp(created_at / 1000, UTC) if created_at else None,
        # Lever sends whole currency units, not cents like Greenhouse.
        salary_min=_decimal(salary.get("min")),
        salary_max=_decimal(salary.get("max")),
        salary_currency=salary.get("currency"),
        # Raw value such as "per-year-salary". Normalizing it can wait until
        # the report uses salaries; today almost no Lever job has one.
        salary_period=salary.get("interval"),
    )


def _description(job: dict[str, Any]) -> str:
    """The text in the order the job page shows it: intro, sections, closing.

    `lists` only comes as HTML, so every part goes through the same converter
    instead of mixing it with Lever's own plain-text fields.
    """
    parts = [html_to_text(job.get("description") or "")]
    for section in job.get("lists") or []:
        parts.append(section["text"].strip())
        parts.append(html_to_text(section["content"]))
    parts.append(html_to_text(job.get("additional") or ""))
    return "\n\n".join(part for part in parts if part)


def _decimal(value: int | float | None) -> Decimal | None:
    # Through str so a float like 0.1 keeps its written value, not its binary one.
    return Decimal(str(value)) if value is not None else None
