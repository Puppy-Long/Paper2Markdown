from __future__ import annotations

import json
import re
from typing import Any

from paper2markdown.config import Settings
from paper2markdown.providers.http import request_with_retries


def extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Model response did not contain a JSON object.")
        value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("Model response must be a JSON object.")
    return value


class DeepSeekProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def complete_json(self, api_key: str, system_prompt: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not api_key.strip():
            raise ValueError("DeepSeek API key is required.")
        response = request_with_retries(
            self.settings,
            "POST",
            f"{self.settings.deepseek_base_url.rstrip('/')}/chat/completions",
            service_name="DeepSeek",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.settings.deepseek_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
                "response_format": {"type": "json_object"},
                "stream": False,
            },
            timeout=self.settings.request_timeout_seconds,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"DeepSeek request failed [{response.status_code}]: {response.text[:500]}")
        data = response.json()
        return extract_json(data["choices"][0]["message"]["content"])
