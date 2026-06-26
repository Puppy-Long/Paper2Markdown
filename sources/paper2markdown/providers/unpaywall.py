from __future__ import annotations

from typing import Any

import requests

from paper2markdown.config import Settings


class UnpaywallProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def lookup(self, doi: str, email: str | None = None) -> dict[str, Any] | None:
        contact = email or self.settings.contact_email
        if not contact:
            return None
        normalized = doi.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        response = requests.get(
            f"{self.settings.unpaywall_base_url.rstrip('/')}/{normalized}",
            params={"email": contact},
            timeout=self.settings.request_timeout_seconds,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    def pdf_urls(self, doi: str, email: str | None = None) -> list[str]:
        data = self.lookup(doi, email)
        if not data:
            return []
        values: list[str] = []
        locations = [data.get("best_oa_location"), *(data.get("oa_locations") or [])]
        for location in locations:
            if not isinstance(location, dict):
                continue
            for key in ("url_for_pdf", "url", "url_for_landing_page"):
                if location.get(key):
                    values.append(location[key])
        return list(dict.fromkeys(values))
