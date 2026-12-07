"""The job posting model that every collector returns."""

import hashlib
import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Source = Literal["greenhouse", "lever", "ashby"]
NonEmptyStr = Annotated[str, Field(min_length=1)]

_WHITESPACE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


class JobPosting(BaseModel):
    """One job posting, normalized from any source.

    Lifecycle fields (first seen, last seen, closed) are not here: they belong to
    the database, which is the only place that knows about earlier runs.
    """

    # extra="forbid" turns a typo in a collector's field mapping into an error
    # instead of a silently dropped value.
    model_config = ConfigDict(frozen=True, extra="forbid")

    source: Source
    company: NonEmptyStr
    external_id: NonEmptyStr
    title: NonEmptyStr
    url: NonEmptyStr
    description: str
    location: str | None = None
    # None means the source does not say, which is not the same as "not remote".
    remote: bool | None = None
    posted_at: AwareDatetime | None = None
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str | None = None
    salary_period: str | None = None

    @property
    def content_hash(self) -> str:
        """SHA-256 of title and description, ignoring whitespace differences.

        Used to spot reposts under a new ID and, later, as part of the LLM cache key.
        """
        # Normalized parts never contain "\n", so it cannot be confused with content:
        # ("a b", "c") and ("a", "b c") hash differently.
        payload = f"{_normalize(self.title)}\n{_normalize(self.description)}"
        return hashlib.sha256(payload.encode()).hexdigest()
