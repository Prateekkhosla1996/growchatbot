"""Phase 1 fetcher: downloads ONLY the allow-listed pages. Never follows links."""
from __future__ import annotations

import time

import requests

from src.config import ALLOWED_URLS, settings


class DisallowedURLError(ValueError):
    pass


def fetch(url: str) -> str:
    """Return the HTML of one allow-listed URL (retries with backoff)."""
    if url not in ALLOWED_URLS:
        raise DisallowedURLError(f"URL is not in the allow-list: {url}")

    cfg = settings.loading
    headers = {"User-Agent": cfg.user_agent, "Accept": "text/html"}
    last_err: Exception | None = None
    for attempt in range(cfg.retries + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=cfg.timeout_seconds)
            resp.raise_for_status()
            resp.encoding = resp.encoding or "utf-8"
            return resp.text
        except requests.RequestException as err:
            last_err = err
            if attempt < cfg.retries:
                time.sleep(2**attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")
