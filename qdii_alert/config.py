from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    search_keywords: list[str]
    nasdaq100_keywords: list[str]
    sp500_keywords: list[str]
    exclude_keywords: list[str]
    allowed_domains: list[str]
    request_timeout_seconds: int = 12
    request_retries: int = 2
    max_response_bytes: int = 5_242_880


def load_config(path: str | Path = "config/funds.yaml") -> AppConfig:
    data = _parse_simple_yaml(Path(path))
    return AppConfig(
        search_keywords=data.get("search_keywords", []),
        nasdaq100_keywords=data.get("nasdaq100_keywords", []),
        sp500_keywords=data.get("sp500_keywords", []),
        exclude_keywords=data.get("exclude_keywords", []),
        allowed_domains=data.get("allowed_domains", []),
        request_timeout_seconds=int(data.get("request_timeout_seconds", 12)),
        request_retries=int(data.get("request_retries", 2)),
        max_response_bytes=int(data.get("max_response_bytes", 5_242_880)),
    )


def _parse_simple_yaml(path: Path) -> dict[str, object]:
    result: dict[str, object] = {}
    current_key: str | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if not line.startswith(" ") and ":" in line:
            key, value = line.split(":", 1)
            current_key = key.strip()
            value = value.strip()
            if value:
                result[current_key] = _coerce_scalar(value)
            else:
                result[current_key] = []
            continue
        if current_key and line.lstrip().startswith("- "):
            value = line.lstrip()[2:].strip()
            existing = result.setdefault(current_key, [])
            if not isinstance(existing, list):
                raise ValueError(f"YAML key {current_key} cannot contain list items")
            existing.append(_coerce_scalar(value))
    return result


def _coerce_scalar(value: str) -> object:
    if value.isdigit():
        return int(value)
    return value.strip("'\"")
