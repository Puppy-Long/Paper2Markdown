from __future__ import annotations

import time
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Callable

from paper2markdown.config import Settings
from paper2markdown.providers.http import request_with_retries

Logger = Callable[[str], None]


class MinerUProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def parse(self, pdf_path: Path, output_dir: Path, token: str, log: Logger) -> Path:
        if not token.strip():
            raise ValueError("MinerU token is required.")
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        payload = {
            "files": [{"name": pdf_path.name, "data_id": pdf_path.stem}],
            "model_version": self.settings.mineru_model_version,
        }
        response = request_with_retries(
            self.settings,
            "POST",
            f"{self.settings.mineru_base_url}/file-urls/batch",
            service_name="MinerU upload URL",
            log=log,
            headers=headers,
            json=payload,
            timeout=self.settings.request_timeout_seconds,
        )
        data = self._response_json(response, "upload URL")
        if response.status_code != 200 or data.get("code") != 0:
            raise RuntimeError(f"MinerU upload URL request failed: {data.get('msg') or response.text}")

        batch_id = data["data"]["batch_id"]
        upload_url = data["data"]["file_urls"][0]
        upload = request_with_retries(
            self.settings,
            "PUT",
            upload_url,
            service_name="MinerU PDF upload",
            log=log,
            data=pdf_path.read_bytes(),
            timeout=max(120, self.settings.request_timeout_seconds),
        )
        upload.raise_for_status()
        log("PDF uploaded to MinerU.")

        zip_url = self._poll(batch_id, headers, log)
        archive = request_with_retries(
            self.settings,
            "GET",
            zip_url,
            service_name="MinerU archive download",
            log=log,
            timeout=max(180, self.settings.request_timeout_seconds),
        )
        archive.raise_for_status()
        output_dir.mkdir(parents=True, exist_ok=True)
        self._safe_extract(archive.content, output_dir)
        markdown_files = sorted(output_dir.rglob("full.md"))
        if not markdown_files:
            markdown_files = sorted(output_dir.rglob("*.md"))
        if not markdown_files:
            raise RuntimeError("MinerU result did not contain Markdown.")
        return markdown_files[0]

    def _poll(self, batch_id: str, headers: dict[str, str], log: Logger) -> str:
        url = f"{self.settings.mineru_base_url}/extract-results/batch/{batch_id}"
        for attempt in range(1, self.settings.mineru_max_poll_attempts + 1):
            response = request_with_retries(
                self.settings,
                "GET",
                url,
                service_name="MinerU polling",
                log=log,
                headers=headers,
                timeout=self.settings.request_timeout_seconds,
            )
            data = self._response_json(response, "poll")
            results = data.get("data", {}).get("extract_result", [])
            if results:
                result = results[0]
                state = result.get("state")
                log(f"MinerU state: {state} ({attempt}/{self.settings.mineru_max_poll_attempts})")
                if state == "done":
                    if not result.get("full_zip_url"):
                        raise RuntimeError("MinerU completed without a result archive.")
                    return result["full_zip_url"]
                if state in {"failed", "error"}:
                    raise RuntimeError(result.get("err_msg") or "MinerU extraction failed.")
            if attempt < self.settings.mineru_max_poll_attempts:
                time.sleep(self.settings.mineru_poll_interval_seconds)
        raise TimeoutError("MinerU extraction timed out.")

    @staticmethod
    def _response_json(response, operation: str) -> dict:
        try:
            return response.json()
        except ValueError as exc:
            raise RuntimeError(f"MinerU returned invalid JSON during {operation}.") from exc

    @staticmethod
    def _safe_extract(content: bytes, output_dir: Path) -> None:
        root = output_dir.resolve()
        with zipfile.ZipFile(BytesIO(content)) as archive:
            for member in archive.infolist():
                target = (root / member.filename).resolve()
                if root != target and root not in target.parents:
                    raise RuntimeError("Unsafe path in MinerU archive.")
            archive.extractall(root)
