from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import requests

from paper2markdown.config import Settings


RetryableError = (
    requests.exceptions.Timeout,
    requests.exceptions.ConnectionError,
    requests.exceptions.ProxyError,
    requests.exceptions.SSLError,
)


def request_with_retries(
    settings: Settings,
    method: str,
    url: str,
    *,
    service_name: str,
    retry_statuses: set[int] | None = None,
    log: Callable[[str], None] | None = None,
    **kwargs: Any,
) -> requests.Response:
    retry_statuses = retry_statuses or {408, 425, 429, 500, 502, 503, 504}
    last_error: Exception | None = None
    last_response: requests.Response | None = None

    for attempt in range(1, settings.request_max_retries + 1):
        session = requests.Session()
        session.trust_env = not settings.bypass_system_proxies
        try:
            response = session.request(method, url, **kwargs)
            if response.status_code not in retry_statuses:
                return response
            last_response = response
            if attempt >= settings.request_max_retries:
                return response
            if log:
                log(
                    f"{service_name} returned HTTP {response.status_code}; "
                    f"retrying ({attempt}/{settings.request_max_retries})."
                )
        except RetryableError as exc:
            last_error = exc
            if attempt >= settings.request_max_retries:
                raise RuntimeError(_connection_message(service_name, exc, settings)) from exc
            if log:
                log(
                    f"{service_name} connection failed: {exc}; "
                    f"retrying ({attempt}/{settings.request_max_retries})."
                )
        finally:
            session.close()

        if settings.request_backoff_seconds:
            time.sleep(settings.request_backoff_seconds * attempt)

    if last_response is not None:
        return last_response
    if last_error is not None:
        raise RuntimeError(_connection_message(service_name, last_error, settings)) from last_error
    raise RuntimeError(f"{service_name} request failed before receiving a response.")


def _connection_message(service_name: str, error: Exception, settings: Settings) -> str:
    proxy_hint = (
        "System proxy variables are currently bypassed. Set "
        "P2M_BYPASS_SYSTEM_PROXIES=false if your network requires a proxy."
        if settings.bypass_system_proxies
        else "System proxy variables are currently used. If the configured proxy is unstable, "
        "set P2M_BYPASS_SYSTEM_PROXIES=true or fix HTTP_PROXY/HTTPS_PROXY."
    )
    return f"{service_name} connection failed after retries: {error}. {proxy_hint}"
