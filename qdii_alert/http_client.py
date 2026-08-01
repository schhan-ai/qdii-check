from __future__ import annotations

import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .security import validate_url


class HttpClient:
    def __init__(
        self,
        allowed_domains: list[str],
        timeout: int = 12,
        retries: int = 2,
        max_response_bytes: int = 5_242_880,
    ):
        self.allowed_domains = allowed_domains
        self.timeout = timeout
        self.retries = retries
        self.max_response_bytes = max_response_bytes

    def get_text(self, url: str, headers: dict[str, str] | None = None) -> str:
        validate_url(url, self.allowed_domains)
        request = Request(
            url,
            headers={
                "User-Agent": "qdii-alert/0.1 (+https://fund.eastmoney.com)",
                **(headers or {}),
            },
        )
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    validate_url(response.geturl(), self.allowed_domains)
                    raw = _read_limited(response, self.max_response_bytes)
                    charset = response.headers.get_content_charset() or "utf-8"
                    return raw.decode(charset, errors="replace")
            except (TimeoutError, URLError, OSError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(0.6 * (attempt + 1))
        raise RuntimeError(f"HTTP request failed for {url}: {last_error}") from last_error

    def post_form(self, url: str, data: dict[str, str]) -> str:
        validate_url(url, self.allowed_domains)
        payload = urlencode(data).encode("utf-8")
        request = Request(
            url,
            data=payload,
            headers={
                "User-Agent": "qdii-alert/0.1",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            validate_url(response.geturl(), self.allowed_domains)
            raw = _read_limited(response, self.max_response_bytes)
            charset = response.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace")


def _read_limited(response, max_bytes: int) -> bytes:
    raw = response.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise RuntimeError(f"HTTP response exceeded {max_bytes} bytes")
    return raw
