"""One polite HTTP client for every source: retries with back-off, a descriptive User-Agent, JSON/CSV helpers."""

from __future__ import annotations

import os
import time

import requests

UA = "data-harness/0.1 (open-data research client)"
_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})


def get(url: str, *, params=None, headers=None, timeout: int = 60, retries: int = 4, ok=(200,), session=None) -> requests.Response:
    s = session or _session
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = s.get(url, params=params, headers=headers, timeout=timeout)
            if r.status_code in ok:
                return r
            if r.status_code in (403, 404) and attempt >= 1:
                r.raise_for_status()
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
        except requests.RequestException as e:
            last = e
        time.sleep(min(2 ** attempt, 20))
    raise RuntimeError(f"GET failed after {retries} attempts: {url}: {last}")


def get_json(url: str, *, json_retries: int = 3, **kw):
    """GET + parse; an empty or truncated body (some open-data APIs answer 200 with nothing when busy) is retried."""
    for attempt in range(json_retries):
        try:
            return get(url, **kw).json()
        except ValueError:
            if attempt == json_retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
