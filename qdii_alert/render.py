from __future__ import annotations

from datetime import datetime

from .alerts import is_first_seen, is_special_alert
from .models import FundSnapshot
from .timeutil import now_beijing


def render_report(
    snapshots: list[FundSnapshot],
    previous: dict[str, FundSnapshot | None],
    now: datetime | None = None,
) -> tuple[str, str]:
    now = now or now_beijing()
    title = f"QDII额度日报 {now:%Y-%m-%d}"
    special = [item for item in snapshots if is_special_alert(item, previous.get(item.code))]
    first_seen = [item for item in snapshots if is_first_seen(item, previous.get(item.code))]
    needs_review = [item for item in snapshots if item.quota_status == "unknown" or item.quota_amount is None or item.notes]
    nasdaq = [item for item in snapshots if item.index_type == "nasdaq100"]
    sp500 = [item for item in snapshots if item.index_type == "sp500"]

    lines = [f"# {title}", "", f"采集时间：{now:%Y-%m-%d %H:%M:%S %Z}", ""]
    if special:
        lines.extend(["## 特别提醒", ""])
        for item in special:
            previous_item = previous.get(item.code)
            old = _format_amount(previous_item.quota_amount if previous_item else None)
            new = _format_amount(item.quota_amount)
            lines.append(f"**【额度放开】{item.name}（{item.code}）：{old} -> {new}**")
        lines.append("")

    _append_group(lines, "纳指100 QDII", nasdaq)
    _append_group(lines, "标普500 QDII", sp500)

    if needs_review:
        lines.extend(["## 需人工确认/采集失败", ""])
        for item in needs_review:
            reason = "；".join(item.notes) if item.notes else "额度无法从公开文本解析"
            lines.append(f"- {item.name}（{item.code}）：{reason}")
        lines.append("")

    lines.extend(
        [
            "## 安全说明",
            "",
            "- 本任务不登录支付宝，不读取或保存支付宝 Cookie。",
            "- 额度以公开页面/公告可解析信息为准，无法确认支付宝专属额度时已单独标注。",
        ]
    )
    return title, "\n".join(lines)


def _append_group(lines: list[str], title: str, items: list[FundSnapshot]) -> None:
    lines.extend([f"## {title}", ""])
    if not items:
        lines.extend(["- 今日未发现目标基金。", ""])
        return
    for item in sorted(items, key=lambda fund: fund.code):
        lines.append(f"- **{item.name}（{item.code}）**")
        lines.append(f"  额度：{_format_status(item.quota_status)} / {_format_amount(item.quota_amount)}")
        lines.append(
            "  收益："
            f"近1月 {_format_percent(item.returns.get('1m'))}，"
            f"近6月 {_format_percent(item.returns.get('6m'))}，"
            f"近1年 {_format_percent(item.returns.get('1y'))}"
        )
        lines.append(f"  费率：{_format_fees(item.fees)}")
        lines.append(f"  跟踪误差：{item.tracking_error or '缺失'}")
        if item.source_urls:
            lines.append(f"  来源：{'; '.join(item.source_urls[:3])}")
    lines.append("")


def _format_status(status: str) -> str:
    return {
        "open": "开放",
        "limited": "限购",
        "suspended": "暂停/不可买",
        "unknown": "未知",
    }.get(status, status)


def _format_amount(value: float | None) -> str:
    if value is None:
        return "未知"
    if value >= 100_000_000:
        return f"{value / 100_000_000:.2f}亿元"
    if value >= 10_000:
        return f"{value / 10_000:.2f}万元"
    return f"{value:.0f}元"


def _format_percent(value: float | None) -> str:
    return "缺失" if value is None else f"{value:.2f}%"


def _format_fees(fees: dict[str, str | None]) -> str:
    present = [f"{key}{value}" for key, value in fees.items() if value]
    return "，".join(present) if present else "缺失"


def format_total_annual_fee(fees: dict[str, str | None]) -> str:
    total = 0.0
    seen = False
    for key, value in fees.items():
        if key not in {"管理费", "托管费", "销售服务费"} or not value:
            continue
        try:
            total += float(value.replace("%", "").strip())
            seen = True
        except ValueError:
            continue
    return f"{total:.2f}%" if seen else "缺失"
