from __future__ import annotations

import html
import json
import re
from typing import Any

from .config import AppConfig


def strip_html(text: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def classify_index(name: str, config: AppConfig) -> str | None:
    upper_name = normalize_text(name)
    if any(normalize_text(word) in upper_name for word in config.nasdaq100_keywords):
        return "nasdaq100"
    if any(normalize_text(word) in upper_name for word in config.sp500_keywords):
        return "sp500"
    return None


def is_target_fund(name: str, config: AppConfig) -> bool:
    normalized = normalize_text(name)
    if any(normalize_text(word) in normalized for word in config.exclude_keywords):
        return False
    return classify_index(name, config) in {"nasdaq100", "sp500"} and "QDII" in normalized


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", "", value).upper()


def parse_json_or_jsonp(text: str) -> Any:
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return json.loads(stripped)
    match = re.search(r"^[\w$]+\(([\s\S]*)\)\s*;?$", stripped)
    if match:
        return json.loads(match.group(1))
    start = min([pos for pos in [stripped.find("{"), stripped.find("[")] if pos >= 0], default=-1)
    if start >= 0:
        return json.loads(stripped[start:])
    raise ValueError("Response is not JSON or JSONP")


def parse_percent(value: str | float | int | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).strip().replace("%", "").replace("+", "")
    if cleaned in {"", "--", "暂无", "None", "null"}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        match = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
        return float(match.group(0)) if match else None


def parse_quota_text(text: str) -> tuple[str, float | None, str]:
    plain = strip_html(text)
    normalized = normalize_text(plain)
    if any(word in normalized for word in ["暂停申购", "暂停大额申购", "暂停买入", "不可申购", "今日额度已用完"]):
        return "suspended", 0.0, _short_quota_text(plain)

    if any(word in normalized for word in ["恢复申购", "开放申购", "可申购", "可买入"]):
        amount = parse_amount(plain)
        return "open", amount, _short_quota_text(plain)

    amount = parse_amount(plain)
    if amount is not None:
        status = "limited" if any(word in normalized for word in ["限额", "限购", "不超过", "上限"]) else "open"
        return status, amount, _short_quota_text(plain)

    return "unknown", None, _short_quota_text(plain)


def parse_amount(text: str) -> float | None:
    compact = text.replace(",", "").replace("，", "")
    patterns = [
        r"(?:不超过|上限|限额|限购|额度|累计申购金额)(?:为|不超过)?(?:人民币)?\s*([0-9]+(?:\.[0-9]+)?)\s*(亿元|亿|万元|万|元)",
        r"([0-9]+(?:\.[0-9]+)?)\s*(亿元|亿|万元|万|元)(?:以内|以下|额度|限额|限购|上限|/日|每日|单日)",
    ]
    matches: list[tuple[float, str]] = []
    for pattern in patterns:
        for match in re.finditer(pattern, compact, flags=re.I):
            matches.append((float(match.group(1)), match.group(2)))
    if not matches:
        return None
    value, unit = matches[0]
    if unit in {"亿元", "亿"}:
        return value * 100_000_000
    if unit in {"万元", "万"}:
        return value * 10_000
    return value


def parse_tracking_error(text: str) -> str | None:
    plain = strip_html(text)
    for match in re.finditer(r"跟踪误差[^。；;\n]{0,40}?([-+]?\d+(?:\.\d+)?\s*%)", plain):
        context = plain[max(0, match.start() - 40) : match.end() + 40]
        if any(word in context for word in ["不超过", "控制", "目标", "最小化", "力争", "限制", "偏离度"]):
            continue
        if re.search(r"(近一年|近1年|过去一年|年化|实际|[:：])", context):
            return match.group(1).replace(" ", "")
    return None


def parse_fees(text: str) -> dict[str, str | None]:
    plain = strip_html(text)
    labels = {
        "申购费": r"申购费(?:率)?[^0-9%]{0,20}(\d+(?:\.\d+)?\s*%)",
        "管理费": r"管理费(?:率)?[^0-9%]{0,20}(\d+(?:\.\d+)?\s*%)",
        "托管费": r"托管费(?:率)?[^0-9%]{0,20}(\d+(?:\.\d+)?\s*%)",
        "销售服务费": r"销售服务费(?:率)?[^0-9%]{0,20}(\d+(?:\.\d+)?\s*%)",
    }
    return {
        label: match.group(1).replace(" ", "") if (match := re.search(pattern, plain)) else None
        for label, pattern in labels.items()
    }


def _short_quota_text(text: str) -> str:
    return text[:180] + ("..." if len(text) > 180 else "")
