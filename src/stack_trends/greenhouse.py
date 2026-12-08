"""Collector for the Greenhouse Job Board API (see ADR 0001)."""

import html
import re
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any

from stack_trends.fetcher import Fetcher
from stack_trends.jobs import JobPosting

API_URL = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
# content: full description. pay_transparency: salary ranges, when the company publishes them.
PARAMS = {"content": "true", "pay_transparency": "true"}


def fetch_greenhouse(fetcher: Fetcher, board: str) -> list[JobPosting]:
    """Every open job on a Greenhouse board. Raises instead of returning a partial list."""
    payload = fetcher.get_json(API_URL.format(board=board), params=PARAMS)
    return parse_greenhouse(board, payload)


def parse_greenhouse(board: str, payload: Any) -> list[JobPosting]:
    jobs = payload["jobs"]
    total = payload["meta"]["total"]
    if len(jobs) != total:
        raise ValueError(f"greenhouse/{board}: got {len(jobs)} jobs, meta.total says {total}")

    postings = []
    for job in jobs:
        try:
            postings.append(_to_posting(board, job))
        except (KeyError, TypeError, ValueError) as exc:
            # Initial strategy: one bad job fails the whole board. Skipping it
            # would leave it out of the list, and sync_company would close it.
            # Revisit if inconsistent jobs start blocking boards often.
            raise ValueError(f"greenhouse/{board}: cannot parse job {job.get('id')!r}") from exc
    return postings


def _to_posting(board: str, job: dict[str, Any]) -> JobPosting:
    location = (job.get("location") or {}).get("name") or None
    # A job can list several ranges when pay differs by country. The model holds
    # one, so the first in API order is kept.
    pay = (job.get("pay_input_ranges") or [None])[0]
    return JobPosting(
        source="greenhouse",
        # The board name, not company_name: it is the key in our company list.
        company=board,
        external_id=str(job["id"]),
        title=job["title"],
        url=job["absolute_url"],
        description=html_to_text(job.get("content") or ""),
        location=location,
        # No remote field in this API. Missing "remote" in the location is not
        # proof of an office job, so that case stays unknown.
        remote=True if location and "remote" in location.lower() else None,
        posted_at=job.get("first_published"),
        salary_min=Decimal(pay["min_cents"]) / 100 if pay else None,
        salary_max=Decimal(pay["max_cents"]) / 100 if pay else None,
        salary_currency=pay["currency_type"] if pay else None,
    )


_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}
_BLANK_LINES = re.compile(r"\n{3,}")
_WHITESPACE = re.compile(r"\s+")


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        # Items already start on a new line, so closing them adds nothing and
        # a list stays one item per line, without blank lines between them.
        if tag in _BLOCK_TAGS and tag != "li":
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        # In HTML a newline in the source is just a space. Line breaks come only
        # from block tags, so collapse whitespace here and keep single spaces
        # at the edges ("in <strong>Python</strong>" must not become "inPython").
        self.parts.append(_WHITESPACE.sub(" ", data))


def html_to_text(escaped_html: str) -> str:
    """Plain text from Greenhouse `content`, keeping paragraphs and list items.

    Greenhouse escapes the HTML itself (`&lt;p&gt;`), so it is unescaped once
    before parsing. Plain text costs fewer LLM tokens, and the content hash
    stays the same when only the markup changes.
    """
    parser = _TextExtractor()
    parser.feed(html.unescape(escaped_html))
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()
