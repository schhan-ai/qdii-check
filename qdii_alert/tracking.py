from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta
from statistics import pstdev
from urllib.parse import urlencode

from .http_client import HttpClient


INDEX_SECIDS = {
    "nasdaq100": "100.NDX",
    "sp500": "100.SPX",
}

YAHOO_SYMBOLS = {
    "nasdaq100": "^NDX",
    "sp500": "^GSPC",
}


def parse_fund_daily_returns(script_text: str) -> dict[str, float]:
    match = re.search(r"Data_netWorthTrend\s*=\s*(\[[\s\S]*?\])\s*;", script_text)
    if not match:
        return {}
    rows = json.loads(match.group(1))
    returns: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("equityReturn") is None or row.get("x") is None:
            continue
        day = datetime.utcfromtimestamp(int(row["x"]) / 1000).strftime("%Y-%m-%d")
        returns[day] = float(row["equityReturn"]) / 100
    return returns


def fetch_index_daily_returns(http: HttpClient, index_type: str, days: int = 430) -> dict[str, float]:
    eastmoney = _fetch_eastmoney_index_daily_returns(http, index_type, days)
    if eastmoney:
        return eastmoney
    return _fetch_yahoo_index_daily_returns(http, index_type, days)


def _fetch_eastmoney_index_daily_returns(http: HttpClient, index_type: str, days: int) -> dict[str, float]:
    secid = INDEX_SECIDS.get(index_type)
    if not secid:
        return {}
    end = datetime.utcnow().date()
    begin = end - timedelta(days=days)
    query = urlencode(
        {
            "secid": secid,
            "fields1": "f1",
            "fields2": "f51,f52,f53,f54,f55",
            "klt": "101",
            "fqt": "1",
            "beg": begin.strftime("%Y%m%d"),
            "end": end.strftime("%Y%m%d"),
        },
        safe=",",
    )
    try:
        text = http.get_text(f"https://push2his.eastmoney.com/api/qt/stock/kline/get?{query}")
        payload = json.loads(text)
    except Exception:
        return {}
    klines = (payload.get("data") or {}).get("klines") or []
    closes: list[tuple[str, float]] = []
    for line in klines:
        parts = str(line).split(",")
        if len(parts) >= 3:
            closes.append((parts[0], float(parts[2])))
    returns: dict[str, float] = {}
    for (prev_day, prev_close), (day, close) in zip(closes, closes[1:]):
        if prev_close:
            returns[day] = close / prev_close - 1
    return returns


def _fetch_yahoo_index_daily_returns(http: HttpClient, index_type: str, days: int) -> dict[str, float]:
    symbol = YAHOO_SYMBOLS.get(index_type)
    if not symbol:
        return {}
    end = datetime.utcnow()
    begin = end - timedelta(days=days)
    query = urlencode(
        {
            "period1": str(int(begin.timestamp())),
            "period2": str(int(end.timestamp())),
            "interval": "1d",
        }
    )
    text = http.get_text(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?{query}",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    payload = json.loads(text)
    result = ((payload.get("chart") or {}).get("result") or [None])[0]
    if not result:
        return {}
    timestamps = result.get("timestamp") or []
    quote = (((result.get("indicators") or {}).get("quote") or [{}])[0])
    closes = quote.get("close") or []
    rows = [
        (datetime.utcfromtimestamp(int(ts)).strftime("%Y-%m-%d"), float(close))
        for ts, close in zip(timestamps, closes)
        if close is not None
    ]
    returns: dict[str, float] = {}
    for (prev_day, prev_close), (day, close) in zip(rows, rows[1:]):
        if prev_close:
            returns[day] = close / prev_close - 1
    return returns


def calculate_tracking_error(
    fund_returns: dict[str, float],
    index_returns: dict[str, float],
    min_points: int = 60,
) -> str | None:
    common_days = sorted(set(fund_returns) & set(index_returns))[-252:]
    active_returns = [fund_returns[day] - index_returns[day] for day in common_days]
    if len(active_returns) < min_points:
        return None
    annualized = pstdev(active_returns) * math.sqrt(252) * 100
    return f"估算{annualized:.2f}%"
