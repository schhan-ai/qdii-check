from __future__ import annotations

from urllib.parse import urlparse


class SecurityError(ValueError):
    pass


def validate_url(url: str, allowed_domains: list[str]) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise SecurityError(f"Blocked non-https URL: {parsed.scheme}")
    host = (parsed.hostname or "").lower()
    allowed = {domain.lower() for domain in allowed_domains}
    if host not in allowed:
        raise SecurityError(f"Blocked non-allowlisted host: {host}")


def redact_secret(text: str, secret: str | None) -> str:
    if not secret:
        return text
    if len(secret) <= 8:
        return text.replace(secret, "***")
    return text.replace(secret, f"{secret[:4]}...{secret[-4:]}")
