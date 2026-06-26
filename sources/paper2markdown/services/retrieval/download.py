from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

import requests

from paper2markdown.config import Settings
from paper2markdown.providers.unpaywall import UnpaywallProvider
from paper2markdown.schemas.artifacts import RelevantWork


class PdfDownloadService:
    def __init__(self, settings: Settings, unpaywall: UnpaywallProvider) -> None:
        self.settings = settings
        self.unpaywall = unpaywall

    def download(self, work: RelevantWork, directory: Path) -> Path | None:
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / f"{work.openalex_id or 'work'}.pdf"
        urls = list(work.urls)
        if work.doi:
            normalized = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", work.doi, flags=re.I)
            urls.insert(0, f"https://doi.org/{normalized}")
            urls.extend(self.unpaywall.pdf_urls(work.doi))
        session = requests.Session()
        session.headers.update({"User-Agent": f"Paper2Markdown/{self.settings.version}"})
        try:
            for url in dict.fromkeys(urls):
                if self._download_url(session, url, destination):
                    work.pdf_path = str(destination)
                    work.retrieval_status = "retrieved"
                    return destination
        finally:
            session.close()
        work.retrieval_status = "skipped"
        return None

    def _download_url(self, session: requests.Session, url: str, destination: Path) -> bool:
        try:
            response = session.get(
                url,
                timeout=self.settings.pdf_download_timeout_seconds,
                allow_redirects=True,
                headers={"Accept": "application/pdf,text/html,*/*;q=0.8"},
            )
        except requests.RequestException:
            return False
        if response.status_code != 200:
            return False
        content_type = response.headers.get("Content-Type", "").lower()
        if "pdf" in content_type or response.content[:4] == b"%PDF":
            return self._save_pdf(response.content, destination)
        html = response.text
        links = re.findall(r'(?:href|src)=["\']([^"\']+\.pdf[^"\']*)["\']', html, re.I)
        for link in links[:10]:
            try:
                candidate = session.get(
                    urljoin(response.url, link),
                    timeout=self.settings.pdf_download_timeout_seconds,
                    allow_redirects=True,
                    headers={"Accept": "application/pdf,*/*;q=0.8", "Referer": response.url},
                )
            except requests.RequestException:
                continue
            if candidate.status_code == 200 and self._save_pdf(candidate.content, destination):
                return True
        return False

    @staticmethod
    def _save_pdf(content: bytes, destination: Path) -> bool:
        if not content.startswith(b"%PDF"):
            return False
        temporary = destination.with_suffix(".pdf.tmp")
        temporary.write_bytes(content)
        temporary.replace(destination)
        return True
