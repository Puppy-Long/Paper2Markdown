from __future__ import annotations

from typing import Any

import requests

from paper2markdown.config import Settings
from paper2markdown.schemas.artifacts import RelevantWork


class OpenAlexProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def search_work(self, title: str) -> dict[str, Any] | None:
        params = {"search": title, "per-page": 1}
        if self.settings.contact_email:
            params["mailto"] = self.settings.contact_email
        response = requests.get(
            f"{self.settings.openalex_base_url.rstrip('/')}/works",
            params=params,
            headers={"User-Agent": self._user_agent()},
            timeout=self.settings.request_timeout_seconds,
        )
        response.raise_for_status()
        results = response.json().get("results", [])
        return results[0] if results else None

    def get_work(self, work_id: str) -> dict[str, Any]:
        identifier = work_id.rsplit("/", 1)[-1]
        response = requests.get(
            f"{self.settings.openalex_base_url.rstrip('/')}/works/{identifier}",
            headers={"User-Agent": self._user_agent()},
            timeout=self.settings.request_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()

    def related_works(self, title: str, excluded_ids: set[str], limit: int) -> list[RelevantWork]:
        core = self.search_work(title)
        if not core:
            return []
        values: list[RelevantWork] = []
        for identifier in core.get("related_works") or []:
            work_id = str(identifier).rsplit("/", 1)[-1]
            if not work_id or work_id in excluded_ids:
                continue
            try:
                work = self.format_work(self.get_work(work_id), tag="Related")
            except Exception:
                continue
            if not work.title:
                continue
            values.append(work)
            if len(values) >= limit:
                break
        return values

    @staticmethod
    def reconstruct_abstract(index: dict[str, list[int]] | None) -> str:
        if not index:
            return ""
        positions = [
            (position, word)
            for word, indexes in index.items()
            for position in indexes
        ]
        return " ".join(word for _, word in sorted(positions))

    @classmethod
    def format_work(
        cls,
        result: dict[str, Any],
        tag: str,
        fallback_title: str = "",
        similarity: float | None = None,
    ) -> RelevantWork:
        urls: list[str] = []
        for location in [
            result.get("best_oa_location"),
            result.get("primary_location"),
            *(result.get("locations") or []),
        ]:
            if not isinstance(location, dict):
                continue
            for key in ("pdf_url", "url_for_pdf", "landing_page_url"):
                value = location.get(key)
                if value:
                    urls.append(value)
        open_access = result.get("open_access")
        if isinstance(open_access, dict) and open_access.get("oa_url"):
            urls.append(open_access["oa_url"])
        authors = [
            str(authorship.get("author", {}).get("display_name", "")).strip()
            for authorship in result.get("authorships") or []
            if isinstance(authorship, dict)
            and str(authorship.get("author", {}).get("display_name", "")).strip()
        ]
        year = result.get("publication_year")
        return RelevantWork(
            title=result.get("display_name") or result.get("title") or fallback_title,
            tag=tag,
            openalex_id=str(result.get("id") or "").rsplit("/", 1)[-1],
            doi=result.get("doi") or "",
            authors=authors,
            publication_year=int(year) if isinstance(year, int) else None,
            abstract=cls.reconstruct_abstract(result.get("abstract_inverted_index")),
            similarity=similarity,
            urls=list(dict.fromkeys(urls)),
        )

    def _user_agent(self) -> str:
        suffix = f" (mailto:{self.settings.contact_email})" if self.settings.contact_email else ""
        return f"Paper2Markdown/{self.settings.version}{suffix}"
