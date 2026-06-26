from __future__ import annotations

import re
from hashlib import sha1

from paper2markdown.config import Settings
from paper2markdown.providers.openalex import OpenAlexProvider
from paper2markdown.schemas.artifacts import RelevantWork
from paper2markdown.services.retrieval.references import (
    extract_reference_titles,
    rank_reference_titles,
)

REVIEW_PATTERN = re.compile(
    r"\b(review|systematic review|meta-analysis|meta analysis|scoping review|"
    r"narrative review|umbrella review|bibliometric|survey|protocol)\b",
    re.I,
)


class SemanticSearchService:
    CITED_LIMIT = 10
    RELATED_LIMIT = 10

    def __init__(self, settings: Settings, openalex: OpenAlexProvider) -> None:
        self.settings = settings
        self.openalex = openalex

    def search(self, full_markdown: str, clean_markdown: str, title: str) -> list[RelevantWork]:
        reference_titles = [
            reference_title
            for reference_title in extract_reference_titles(full_markdown)
            if not REVIEW_PATTERN.search(reference_title)
        ]
        ranked = rank_reference_titles(
            clean_markdown,
            reference_titles,
            min(len(reference_titles), 100),
        )
        cited: list[RelevantWork] = []
        cited_seen: set[str] = set()
        for candidate in ranked:
            try:
                result = self.openalex.search_work(candidate.title)
            except Exception:
                result = None
            if not result:
                work = RelevantWork(
                    title=candidate.title,
                    tag="Cited",
                    openalex_id=self._fallback_id("CITED", candidate.title),
                    similarity=candidate.similarity,
                )
            else:
                work = self.openalex.format_work(
                    result,
                    tag="Cited",
                    fallback_title=candidate.title,
                    similarity=candidate.similarity,
                )
            key = work.openalex_id or work.title.casefold()
            if key in cited_seen:
                continue
            cited_seen.add(key)
            cited.append(work)
            if len(cited) >= self.CITED_LIMIT:
                break
        cited_ids = {work.openalex_id for work in cited if work.openalex_id}
        try:
            related_candidates = self.openalex.related_works(
                title,
                cited_ids,
                self.RELATED_LIMIT * 3,
            )
        except Exception:
            related_candidates = []
        related_count = 0
        related: list[RelevantWork] = []
        related_seen: set[str] = set()
        for work in related_candidates:
            key = work.openalex_id or work.title.casefold()
            if key in related_seen or REVIEW_PATTERN.search(work.title):
                continue
            related_seen.add(key)
            related.append(work)
            related_count += 1
            if related_count >= self.RELATED_LIMIT:
                break
        return cited + related

    @staticmethod
    def _fallback_id(prefix: str, value: str) -> str:
        digest = sha1(value.casefold().encode("utf-8")).hexdigest()[:12].upper()
        return f"{prefix}-{digest}"
