from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote

from .config import AppConfig
from .http_client import HttpClient
from .models import FundSnapshot
from .parsers import (
    classify_index,
    is_target_fund,
    parse_fees,
    parse_json_or_jsonp,
    parse_percent,
    parse_quota_text,
    parse_tracking_error,
    strip_html,
)
from .timeutil import now_beijing


class EastmoneyCollector:
    def __init__(self, config: AppConfig, http: HttpClient):
        self.config = config
        self.http = http

    def collect(self) -> list[FundSnapshot]:
        candidates = self.discover_candidates()
        collected_at = now_beijing().isoformat()
        snapshots: list[FundSnapshot] = []
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [
                executor.submit(self._collect_one, code, name, collected_at)
                for code, name in sorted(candidates.items())
            ]
            for future in as_completed(futures):
                snapshots.append(future.result())
        return sorted(snapshots, key=lambda item: item.code)

    def _collect_one(self, code: str, name: str, collected_at: str) -> FundSnapshot:
            index_type = classify_index(name, self.config) or "unknown"
            snapshot = FundSnapshot(code=code, name=name, index_type=index_type, collected_at=collected_at)
            self._enrich_from_fund_page(snapshot)
            self._enrich_from_profile(snapshot)
            self._enrich_from_announcement(snapshot)
            if snapshot.quota_amount is None:
                snapshot.notes.append("额度无法从公开文本解析，需人工确认是否为支付宝专属额度")
            return snapshot

    def discover_candidates(self) -> dict[str, str]:
        candidates: dict[str, str] = {}
        candidates.update(self._discover_from_fundcode_search())
        for keyword in self.config.search_keywords:
            url = (
                "https://fundsuggest.eastmoney.com/FundSearch/api/FundSearchPageAPI"
                f"?m=1&key={quote(keyword)}"
            )
            try:
                text = self.http.get_text(url)
                data = parse_json_or_jsonp(text)
            except Exception:
                continue
            for raw in _iter_possible_funds(data):
                code = str(raw.get("CODE") or raw.get("FCODE") or raw.get("fundcode") or raw.get("code") or "")
                name = str(raw.get("NAME") or raw.get("SHORTNAME") or raw.get("name") or raw.get("fundname") or "")
                if re.fullmatch(r"\d{6}", code) and is_target_fund(name, self.config):
                    candidates[code] = name
        return candidates

    def _discover_from_fundcode_search(self) -> dict[str, str]:
        url = "https://fund.eastmoney.com/js/fundcode_search.js"
        try:
            text = self.http.get_text(url)
        except Exception:
            return {}
        candidates: dict[str, str] = {}
        for code, name, fund_type in _parse_fundcode_search(text):
            searchable = f"{name} {fund_type}"
            if re.fullmatch(r"\d{6}", code) and is_target_fund(searchable, self.config):
                candidates[code] = name
        return candidates

    def _enrich_from_fund_page(self, snapshot: FundSnapshot) -> None:
        url = f"https://fund.eastmoney.com/pingzhongdata/{snapshot.code}.js"
        try:
            text = self.http.get_text(url, headers={"Referer": f"https://fund.eastmoney.com/{snapshot.code}.html"})
        except Exception as exc:
            snapshot.notes.append(f"基金详情页采集失败: {exc}")
            return
        snapshot.source_urls.append(url)
        snapshot.returns.update(
            {
                "1m": _extract_js_percent(text, ["syl_1y", "syl_1yue", "syl_1m", "近1月"]),
                "6m": _extract_js_percent(text, ["syl_6y", "syl_6yue", "syl_6m", "近6月"]),
                "1y": _extract_js_percent(text, ["syl_1nian", "syl_1n", "近1年"]),
            }
        )
        fees = parse_fees(text)
        snapshot.fees.update({key: value for key, value in fees.items() if value})
        tracking_error = parse_tracking_error(text)
        if tracking_error:
            snapshot.tracking_error = tracking_error

        status, amount, quota_text = parse_quota_text(text)
        if amount is not None or status != "unknown":
            snapshot.quota_status = status
            snapshot.quota_amount = amount
            snapshot.quota_text = quota_text

    def _enrich_from_announcement(self, snapshot: FundSnapshot) -> None:
        url = f"https://fundf10.eastmoney.com/jjgg_{snapshot.code}.html"
        try:
            text = self.http.get_text(url)
        except Exception as exc:
            snapshot.notes.append(f"公告页采集失败: {exc}")
            return
        plain = strip_html(text)
        snapshot.source_urls.append(url)
        relevant = _announcement_window(plain)
        status, amount, quota_text = parse_quota_text(relevant)
        if amount is not None or status in {"limited", "suspended", "open"}:
            snapshot.quota_status = status
            snapshot.quota_amount = amount
            snapshot.quota_text = quota_text
        fees = parse_fees(plain)
        for key, value in fees.items():
            if value and not snapshot.fees.get(key):
                snapshot.fees[key] = value
        if not snapshot.tracking_error:
            snapshot.tracking_error = parse_tracking_error(plain)

    def _enrich_from_profile(self, snapshot: FundSnapshot) -> None:
        url = f"https://fundf10.eastmoney.com/jbgk_{snapshot.code}.html"
        try:
            text = self.http.get_text(url)
        except Exception as exc:
            snapshot.notes.append(f"基本概况页采集失败: {exc}")
            return
        plain = strip_html(text)
        snapshot.source_urls.append(url)
        fees = parse_fees(plain)
        for key, value in fees.items():
            if value and not snapshot.fees.get(key):
                snapshot.fees[key] = value
        if not snapshot.tracking_error:
            snapshot.tracking_error = parse_tracking_error(plain)


def _iter_possible_funds(data: object):
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                yield item
            else:
                yield from _iter_possible_funds(item)
    elif isinstance(data, dict):
        if any(key.lower() in {"code", "fcode", "fundcode"} for key in data):
            yield data
        for value in data.values():
            yield from _iter_possible_funds(value)


def _parse_fundcode_search(text: str) -> list[tuple[str, str, str]]:
    match = re.search(r"var\s+r\s*=\s*(\[[\s\S]*\])\s*;?\s*$", text.strip("\ufeff\r\n "))
    if not match:
        return []
    try:
        rows = parse_json_or_jsonp(match.group(1))
    except Exception:
        return []
    funds: list[tuple[str, str, str]] = []
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, list) and len(row) >= 4:
                funds.append((str(row[0]), str(row[2]), str(row[3])))
    return funds


def _extract_js_percent(text: str, names: list[str]) -> float | None:
    for name in names:
        pattern = rf"{re.escape(name)}\s*[:=]\s*['\"]?([-+]?\d+(?:\.\d+)?)%?['\"]?"
        if match := re.search(pattern, text, flags=re.I):
            return parse_percent(match.group(1))
    return None


def _announcement_window(text: str) -> str:
    matches = list(
        re.finditer(
            r"(.{0,100}(?:限购|限额|暂停申购|恢复申购|开放申购|申购金额|大额申购).{0,240})",
            text,
        )
    )
    if not matches:
        return text[:1200]
    return " ".join(match.group(1) for match in matches[:8])
