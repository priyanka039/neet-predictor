"""Plugin-style scraper interface.

Every counselling source (MCC, and later each state body) implements
`AbstractScraper`. The pipeline only depends on this interface, so new states can
be added without touching the loader/normalization code.
"""
from __future__ import annotations

import time
import urllib.robotparser
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse


@dataclass
class SourceDocument:
    """A discovered source file (typically a PDF) to be downloaded + parsed."""

    url: str
    year: int
    round: str
    quota_type: str
    counselling_body: str
    title: str = ""


@dataclass
class AllotmentRow:
    """One parsed per-candidate allotment row, pre-DB (uses raw college name).

    `college_id` is resolved later in the loader via the college_aliases table.
    """

    rank: int | None
    quota_type: str
    raw_college_name: str
    course: str
    allotted_category: str
    candidate_category: str | None
    year: int
    round: str
    counselling_body: str
    source_url: str
    scrape_date: str
    # Raw, unnormalized cells kept for debugging / re-parsing.
    raw: dict = field(default_factory=dict)

    def missing_critical_fields(self) -> list[str]:
        """Critical fields are rank, college, and category (Phase 1 validation)."""
        missing = []
        if self.rank is None:
            missing.append("rank")
        if not (self.raw_college_name and self.raw_college_name.strip()):
            missing.append("college")
        if not (self.allotted_category and self.allotted_category.strip()):
            missing.append("category")
        return missing


class PoliteSession:
    """A small wrapper that respects robots.txt and enforces a delay between hits."""

    def __init__(self, base_url: str, user_agent: str, delay_seconds: float = 2.5):
        self.base_url = base_url.rstrip("/")
        self.user_agent = user_agent
        self.delay_seconds = delay_seconds
        self._last_request_ts = 0.0
        self._rp: urllib.robotparser.RobotFileParser | None = None

    def _load_robots(self) -> None:
        parsed = urlparse(self.base_url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(robots_url)
        try:
            rp.read()
            self._rp = rp
        except Exception:
            # If robots.txt can't be fetched, fail closed-but-usable: assume allowed
            # but keep the polite delay. We never hammer the server regardless.
            self._rp = None

    def can_fetch(self, url: str) -> bool:
        if self._rp is None:
            self._load_robots()
        if self._rp is None:
            return True
        return self._rp.can_fetch(self.user_agent, url)

    def wait(self) -> None:
        elapsed = time.time() - self._last_request_ts
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)
        self._last_request_ts = time.time()


class AbstractScraper(ABC):
    """Interface every counselling-source scraper must implement."""

    counselling_body: str = "UNKNOWN"

    @abstractmethod
    def discover(self, year: int, round: str) -> list[SourceDocument]:
        """Find candidate source documents for a given year + round."""

    @abstractmethod
    def download(self, doc: SourceDocument, dest_dir: Path) -> Path:
        """Download a source document, persisting the raw file + a meta sidecar."""

    @abstractmethod
    def parse(self, file_path: Path, doc: SourceDocument) -> list[AllotmentRow]:
        """Parse a downloaded source document into AllotmentRow records."""
