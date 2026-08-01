from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

from .http_client import HttpClient
from .timeutil import BEIJING_TZ, now_beijing


@dataclass(frozen=True)
class MarketIndex:
    name: str
    symbol: str
    price: float | None
    change: float | None
    change_percent: float | None
    quote_time: str | None = None

    def to_dict(self) -> dict[str, float | str | None]:
        return {
            "name": self.name,
            "symbol": self.symbol,
            "price": self.price,
            "change": self.change,
            "change_percent": self.change_percent,
            "quote_time": self.quote_time,
        }


INDEX_SYMBOLS = {
    "nasdaq": ("纳斯达克", "^IXIC"),
    "sp500": ("标普500", "^GSPC"),
}

SINA_SYMBOLS = {
    "^IXIC": "gb_ixic",
    "^GSPC": "gb_inx",
}


def fetch_market_indices(http: HttpClient) -> list[MarketIndex]:
    refreshed_at = now_beijing().strftime("%Y-%m-%d %H:%M")
    indices: list[MarketIndex] = []
    for _, (name, symbol) in INDEX_SYMBOLS.items():
        quote = _fetch_yahoo_chart_quote(http, name, symbol, refreshed_at)
        if quote.price is None:
            quote = _fetch_sina_quote(http, name, symbol, refreshed_at)
        indices.append(quote)
    return indices


def _fetch_yahoo_chart_quote(http: HttpClient, name: str, symbol: str, refreshed_at: str) -> MarketIndex:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}?range=1d&interval=1m"
    try:
        text = http.get_text(url, headers={"User-Agent": "Mozilla/5.0"})
        payload = json.loads(text)
        result = ((payload.get("chart") or {}).get("result") or [None])[0] or {}
        meta = result.get("meta") or {}
        price = _float_or_none(meta.get("regularMarketPrice"))
        previous = _float_or_none(meta.get("previousClose"))
        change = price - previous if price is not None and previous else None
        change_percent = change / previous * 100 if change is not None and previous else None
        return MarketIndex(name=name, symbol=symbol, price=price, change=change, change_percent=change_percent, quote_time=refreshed_at)
    except Exception:
        return MarketIndex(name=name, symbol=symbol, price=None, change=None, change_percent=None, quote_time=refreshed_at)


def _fetch_sina_quote(http: HttpClient, name: str, symbol: str, refreshed_at: str) -> MarketIndex:
    sina_symbol = SINA_SYMBOLS.get(symbol)
    if not sina_symbol:
        return MarketIndex(name=name, symbol=symbol, price=None, change=None, change_percent=None, quote_time=refreshed_at)
    url = f"https://hq.sinajs.cn/list={sina_symbol}"
    try:
        text = http.get_text(url, headers={"Referer": "https://finance.sina.com.cn/", "User-Agent": "Mozilla/5.0"})
        fields = _parse_sina_fields(text)
        price = _float_or_none(_field(fields, 1))
        change_percent = _float_or_none(_field(fields, 2))
        change = _float_or_none(_field(fields, 4))
        quote_time = _field(fields, 3) or refreshed_at
        return MarketIndex(name=name, symbol=symbol, price=price, change=change, change_percent=change_percent, quote_time=quote_time)
    except Exception:
        return MarketIndex(name=name, symbol=symbol, price=None, change=None, change_percent=None, quote_time=refreshed_at)


def _parse_sina_fields(text: str) -> list[str]:
    start = text.find('"')
    end = text.rfind('"')
    if start < 0 or end <= start:
        return []
    return [part.strip() for part in text[start + 1 : end].split(",")]


def _field(fields: list[str], index: int) -> str | None:
    if index >= len(fields):
        return None
    value = fields[index].strip()
    return value or None


def _float_or_none(value: object) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_market_time(value: object) -> str | None:
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(timestamp, BEIJING_TZ).strftime("%Y-%m-%d %H:%M")
