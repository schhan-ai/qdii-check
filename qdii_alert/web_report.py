from __future__ import annotations

import html
import json
from pathlib import Path

from .alerts import is_special_alert
from .market import MarketIndex
from .models import FundSnapshot
from .render import _format_amount, _format_percent, format_total_annual_fee
from .timeutil import now_beijing


def write_web_report(
    snapshots: list[FundSnapshot],
    previous: dict[str, FundSnapshot | None],
    title: str,
    markdown: str,
    output_dir: str | Path = "data/web",
    market_indices: list[MarketIndex] | None = None,
    generated_at: str | None = None,
) -> None:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    generated_at = generated_at or now_beijing().strftime("%Y-%m-%d %H:%M")
    payload = {
        "title": title,
        "generated_at": generated_at,
        "summary": {
            "fund_count": len(snapshots),
            "special_count": sum(1 for item in snapshots if is_special_alert(item, previous.get(item.code))),
            "review_count": sum(1 for item in snapshots if item.quota_status == "unknown" or item.quota_amount is None),
        },
        "funds": [item.to_dict() for item in snapshots],
        "market_indices": [item.to_dict() for item in (market_indices or [])],
        "market_refreshed_at": _latest_market_time(market_indices or []),
        "markdown": markdown,
    }
    (output / "report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "style.css").write_text(_css(), encoding="utf-8")
    (output / "app.js").write_text(_script(), encoding="utf-8")
    (output / "index.html").write_text(_render_html(snapshots, previous, title, market_indices or [], generated_at), encoding="utf-8")
    (output / "_headers").write_text(_hosting_headers(), encoding="utf-8")
    (output / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")


def _render_html(
    snapshots: list[FundSnapshot],
    previous: dict[str, FundSnapshot | None],
    title: str,
    market_indices: list[MarketIndex],
    generated_at: str,
) -> str:
    special = [item for item in snapshots if is_special_alert(item, previous.get(item.code))]
    nasdaq = [item for item in snapshots if item.index_type == "nasdaq100"]
    sp500 = [item for item in snapshots if item.index_type == "sp500"]
    review = [item for item in snapshots if item.quota_status == "unknown" or item.quota_amount is None or item.notes]
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'">
  <meta http-equiv="Cache-Control" content="no-store">
  <meta http-equiv="Pragma" content="no-cache">
  <meta name="referrer" content="no-referrer">
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <header class="top">
      <div>
        <p class="eyebrow">QDII Daily Monitor</p>
        <h1 id="reportTitle">{html.escape(title)}</h1>
        <p class="report-date" id="reportTime">报告时间：{html.escape(generated_at)}</p>
        <p class="report-date" id="currentTime">当前北京时间：--</p>
      </div>
      <div class="tabs">
        <button class="tab active" type="button" data-target="nasdaq">纳斯达克100<br><b>{len(nasdaq)}</b>只</button>
        <button class="tab" type="button" data-target="sp500">标普500<br><b>{len(sp500)}</b>只</button>
      </div>
    </header>
    {_market_section(market_indices)}
    {_section_quota_changes(snapshots)}
    <section class="summary">
      <button type="button" class="summary-filter active" data-filter="all"><span>全部基金</span><strong data-stat="total">{len(nasdaq)}只</strong></button>
      <button type="button" class="summary-filter" data-filter="buyable"><span>可购</span><strong class="good" data-stat="buyable">{sum(1 for item in nasdaq if (item.quota_amount or 0) > 0)}只</strong></button>
      <button type="button" class="summary-filter" data-filter="suspended"><span>暂停</span><strong class="bad" data-stat="suspended">{sum(1 for item in nasdaq if item.quota_status == "suspended")}只</strong></button>
      <button type="button" class="summary-filter" data-filter="all"><span>近一年平均收益</span><strong class="bad" data-stat="avg-return">{_average_return(nasdaq)}</strong></button>
    </section>
    {_section_alerts(special, previous)}
    {_section_cards("纳斯达克100 QDII", nasdaq, "nasdaq")}
    {_section_cards("标普500 QDII", sp500, "sp500")}
    <footer>不登录支付宝，不保存 Cookie。额度以公开页面/公告可解析信息为准。</footer>
  </main>
  <script src="app.js"></script>
</body>
</html>
"""


def _section_alerts(items: list[FundSnapshot], previous: dict[str, FundSnapshot | None]) -> str:
    if not items:
        return '<section><h2>特别提醒</h2><p class="empty">今日暂无额度放开或增加。</p></section>'
    cards = []
    for item in items:
        old = previous.get(item.code)
        cards.append(
            f"""<article class="alert">
  <strong>{html.escape(item.name)}（{html.escape(item.code)}）</strong>
  <span>{html.escape(_format_amount(old.quota_amount if old else None))} → {html.escape(_format_amount(item.quota_amount))}</span>
</article>"""
        )
    return f"<section><h2>特别提醒</h2>{''.join(cards)}</section>"


def _section_quota_changes(items: list[FundSnapshot]) -> str:
    decreases = [item for item in items if _quota_decreased_from_week_high(item)]
    increases = [item for item in items if _quota_increased_from_week_low(item)]
    if not decreases and not increases:
        return '<section class="quota-changes"><h2>额度变化</h2><p class="empty">近一周暂无额度升降。</p></section>'
    parts = ['<section class="quota-changes"><h2>额度变化</h2>']
    if decreases:
        parts.append("<h3>额度下降</h3>")
        parts.extend(_quota_change_row(item, "down") for item in sorted(decreases, key=lambda fund: fund.code))
    if increases:
        parts.append("<h3>额度增加</h3>")
        parts.extend(_quota_change_row(item, "up") for item in sorted(increases, key=lambda fund: fund.code))
    parts.append("</section>")
    return "".join(parts)


def _quota_change_row(item: FundSnapshot, direction: str) -> str:
    today = _format_amount(item.quota_amount)
    if direction == "down":
        baseline = _format_amount(item.quota_week_high_amount)
        label = f"七日最高（{item.quota_week_high_date or '未知'}）"
        cls = "quota-change down"
        arrow = "↓"
    else:
        baseline = _format_amount(item.quota_week_low_amount)
        label = f"七日最低（{item.quota_week_low_date or '未知'}）"
        cls = "quota-change up"
        arrow = "↑"
    return f"""<article class="{cls}">
  <strong>{html.escape(item.name)}（{html.escape(item.code)}）</strong>
  <span>{html.escape(label)} {html.escape(baseline)} {arrow} 今日 {html.escape(today)}</span>
</article>"""


def _market_section(items: list[MarketIndex]) -> str:
    if not items:
        return '<section class="market"><h2>美股指数</h2><p class="market-updated" id="marketUpdated">行情更新时间：缺失</p><p class="empty">实时指数暂不可用。</p></section>'
    cards = "".join(_market_card(item) for item in items)
    updated_at = _latest_market_time(items)
    return f'<section class="market"><h2>美股指数</h2><p class="market-updated" id="marketUpdated">行情更新时间：{html.escape(updated_at)}</p><div class="market-grid" id="marketGrid">{cards}</div></section>'


def _market_card(item: MarketIndex) -> str:
    cls = "up" if (item.change or 0) >= 0 else "down"
    return f"""<article class="market-card {cls}" data-symbol="{html.escape(item.symbol)}">
  <div><strong>{html.escape(item.name)}</strong><span>{html.escape(item.symbol)}</span></div>
  <b data-field="price">{_format_number(item.price)}</b>
  <em data-field="change">{_format_signed(item.change)} / {_format_signed_percent(item.change_percent)}</em>
</article>"""


def _section_cards(title: str, items: list[FundSnapshot], group: str) -> str:
    if not items:
        return f'<section class="fund-section" data-group="{html.escape(group)}"><h2>{html.escape(title)}</h2><p class="empty">未发现目标基金。</p></section>'
    rows = "".join(_fund_card(item) for item in sorted(items, key=lambda fund: fund.code))
    return f"""<section class="fund-section" data-group="{html.escape(group)}">
  <h2>{html.escape(title)}</h2>
  <div class="fund-list">{rows}</div>
</section>"""


def _fund_card(item: FundSnapshot) -> str:
    status = {"open": "开放", "limited": "限购", "suspended": "暂停/不可买", "unknown": "未知"}.get(item.quota_status, item.quota_status)
    can_buy = (item.quota_amount or 0) > 0
    quota_class = "quota buy" if can_buy else "quota stop"
    quota_label = "可申购" if can_buy else "不可申购"
    status_key = item.quota_status
    buyable = "1" if can_buy else "0"
    return f"""<article class="fund-card" data-buyable="{buyable}" data-status="{html.escape(status_key)}">
    <div class="fund-main">
      <div class="code-line"><span class="code">{html.escape(item.code)}</span><span class="badge">QDII</span><span class="badge direct">直</span></div>
      <div class="fund-name">{html.escape(item.name)}</div>
      <div class="type-badge">指数型</div>
    </div>
    <div class="{quota_class}">
      <span>公开额度(元)</span>
      <strong>{html.escape(_format_amount(item.quota_amount))}</strong>
      <b>{quota_label}</b>
    </div>
    <div class="{quota_class} direct-quota">
      <span>申购状态</span>
      <strong>{html.escape(status)}</strong>
      <b>{quota_label}</b>
    </div>
    <div class="metrics">
      <span>近一年收益</span>
      <strong>{html.escape(_format_percent(item.returns.get("1y")))}</strong>
    </div>
    <div class="fund-extra">
      <em>费率 {html.escape(format_total_annual_fee(item.fees))}</em>
      <em>跟踪误差 {html.escape(item.tracking_error or "缺失")}</em>
    </div>
  </article>""".replace(
        '<article class="fund-card"',
        f'<article class="fund-card" data-return-1y="{html.escape("" if item.returns.get("1y") is None else str(item.returns.get("1y")))}"',
        1,
    )


def _section_review(items: list[FundSnapshot]) -> str:
    if not items:
        return ""
    rows = "".join(
        f"<li>{html.escape(item.name)}（{html.escape(item.code)}）：{html.escape('；'.join(item.notes) if item.notes else '额度无法解析')}</li>"
        for item in items
    )
    return f"<section><h2>需人工确认</h2><ul>{rows}</ul></section>"


def _css() -> str:
    return """
:root { color-scheme: light; --ink:#18212a; --muted:#66727f; --line:#dce4ea; --bg:#f6f8fa; --panel:#fff; --accent:#0f766e; --warn:#b42318; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, "Microsoft YaHei", sans-serif; color: var(--ink); background: var(--bg); }
main { width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 28px 0 40px; }
.top { display: flex; justify-content: space-between; gap: 20px; align-items: flex-end; margin-bottom: 12px; }
.eyebrow { margin: 0 0 6px; color: var(--accent); font-size: 13px; font-weight: 700; }
h1 { margin: 0; font-size: 30px; line-height: 1.2; }
.report-date { margin: 8px 0 0; color: var(--muted); font-size: 14px; }
#currentTime { margin-top: 4px; }
h2 { margin: 0 0 14px; font-size: 20px; }
section { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 18px; margin: 16px 0; }
.tabs { display: grid; grid-template-columns: repeat(2, minmax(150px, 1fr)); gap: 12px; width: min(420px, 100%); }
.tab { text-align: center; background: #f2f4f7; border: 0; border-radius: 8px; color: #8a94a3; padding: 12px; box-shadow: inset 0 -1px 0 var(--line); cursor: pointer; font: inherit; }
.tab.active { background: #fff; color: #2d5bd1; box-shadow: 0 2px 8px rgba(16,24,40,.08), inset 0 -2px 0 #2d5bd1; }
.fund-section[data-group="sp500"] { display: none; }
body.show-sp500 .fund-section[data-group="nasdaq"] { display: none; }
body.show-sp500 .fund-section[data-group="sp500"] { display: block; }
.summary { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0; padding: 0; overflow:hidden; }
.summary-filter { text-align: center; border:0; border-left: 1px solid var(--line); background:#fff; padding:14px 8px; cursor:pointer; font:inherit; }
.summary-filter:first-child { border-left: 0; }
.summary-filter.active { background:#f8fbff; box-shadow: inset 0 -2px 0 #2d5bd1; }
.summary-filter:hover { background:#f9fbfc; }
.summary span { display:block; color: var(--muted); font-size: 13px; }
.summary strong { display:block; font-size: 24px; margin-top: 4px; }
.good { color:#25a244; }
.bad { color:#e5484d; }
.market-grid { display:grid; grid-template-columns: repeat(2, 1fr); gap:12px; }
.market-card { display:flex; align-items:center; justify-content:space-between; gap:12px; border:1px solid var(--line); border-radius:8px; padding:14px; background:#fbfcfd; }
.market-card strong, .market-card span, .market-card b, .market-card em { display:block; }
.market-card span { color:var(--muted); font-size:12px; margin-top:3px; }
.market-card b { font-size:24px; }
.market-card em { font-style:normal; font-weight:700; text-align:right; }
.market-card.up em { color:#25a244; }
.market-card.down em { color:#e5484d; }
.market-updated { margin:-8px 0 12px; color:var(--muted); font-size:13px; }
.alert { display: flex; justify-content: space-between; gap: 16px; padding: 12px 14px; margin-top: 10px; border-radius: 8px; color: var(--warn); background: #fff1f0; border: 1px solid #ffccc7; }
.quota-changes h3 { margin: 14px 0 8px; font-size: 15px; color: var(--muted); }
.quota-change { display:flex; justify-content:space-between; gap:14px; align-items:center; padding:10px 12px; border-radius:8px; margin-top:8px; border:1px solid var(--line); }
.quota-change strong { font-size:15px; }
.quota-change span { font-weight:700; white-space:nowrap; }
.quota-change.down { color:#b42318; background:#fff1f0; border-color:#ffccc7; }
.quota-change.up { color:#067647; background:#ecfdf3; border-color:#abefc6; }
.empty { color: var(--muted); margin: 0; }
.fund-list { display: grid; gap: 10px; }
.fund-card { display: grid; grid-template-columns: minmax(260px, 1fr) 118px 118px 132px; gap: 12px; align-items: stretch; padding: 12px 0; border-bottom: 1px solid var(--line); }
.fund-card.hidden-by-filter { display: none; }
.code-line { display:flex; gap:6px; align-items:center; margin-bottom:4px; }
.code { color:#2d5bd1; font-weight:700; }
.badge { font-size:12px; color:#2d5bd1; background:#edf3ff; padding:2px 5px; border-radius:3px; }
.badge.direct { color:#f06a2a; background:#fff3e8; }
.fund-name { font-size:18px; font-weight:700; line-height:1.25; }
.type-badge { display:inline-block; margin-top:8px; font-size:12px; color:#2d5bd1; background:#edf3ff; padding:2px 6px; border-radius:3px; }
.quota { border-radius:8px; text-align:center; padding:10px 8px; }
.quota span { display:block; font-size:13px; font-weight:700; }
.quota strong { display:block; font-size:24px; margin-top:4px; line-height:1.05; }
.quota b { display:block; font-size:13px; margin-top:4px; }
.quota.buy { color:#2d5bd1; background:#eef5ff; }
.quota.stop { color:#6b7280; background:#f3f4f6; }
.direct-quota { color:#f06a2a; background:#fff3e8; }
.metrics { text-align:right; color:var(--muted); font-size:13px; }
.metrics span { display:block; }
.metrics strong { display:block; color:#e5484d; font-size:20px; margin-top:2px; }
.fund-extra { grid-column: 4; text-align:right; color:var(--muted); font-size:13px; border-top:1px solid var(--line); padding-top:7px; }
.fund-extra em { display:block; font-style:normal; line-height:1.6; }
.status { display: inline-block; border-radius: 999px; padding: 2px 8px; margin-right: 6px; font-size: 12px; border: 1px solid var(--line); }
.status.open { color: #067647; background: #ecfdf3; border-color: #abefc6; }
.status.limited { color: #b54708; background: #fffaeb; border-color: #fedf89; }
.status.suspended { color: #b42318; background: #fff1f0; border-color: #ffccc7; }
.status.unknown { color: #475467; background: #f2f4f7; }
li { margin: 7px 0; }
footer { color: var(--muted); font-size: 13px; margin-top: 18px; }
@media (max-width: 820px) {
  main { width: min(100% - 12px, 560px); padding: 10px 0 24px; }
  .top { display:block; }
  .tabs { margin-top:12px; width:100%; gap:8px; }
  .tab { padding:9px 6px; font-size:13px; }
  .summary { grid-template-columns: repeat(2, 1fr); row-gap:0; }
  .summary-filter { padding:10px 6px; }
  .summary strong { font-size:20px; }
  .market-grid { grid-template-columns: 1fr; }
  .market-card { padding:10px; }
  .market-card b { font-size:20px; }
  .fund-card { grid-template-columns: repeat(3, minmax(0, 1fr)); gap:7px; padding:10px 0; }
  .fund-main { grid-column: 1 / -1; text-align:left; }
  .fund-name { font-size:15px; line-height:1.22; }
  .quota, .metrics { min-width:0; border-radius:7px; padding:7px 4px; text-align:center; background:#f3f4f6; }
  .quota span, .quota b, .metrics span { font-size:10px; line-height:1.15; overflow-wrap:anywhere; }
  .quota strong { font-size:17px; line-height:1.05; white-space:nowrap; }
  .metrics strong { font-size:17px; line-height:1.05; margin-top:6px; white-space:nowrap; }
  .fund-extra { grid-column: 1 / -1; display:flex; justify-content:space-between; gap:8px; text-align:left; border-top:1px solid var(--line); padding-top:7px; font-size:12px; }
  .fund-extra em { line-height:1.35; }
  .quota-change { display:block; }
  .quota-change span { display:block; margin-top:6px; white-space:normal; }
  h1 { font-size:22px; overflow-wrap:anywhere; }
  h2 { font-size:18px; }
  section { padding:10px; margin:8px 0; }
}
"""


def _average_return(items: list[FundSnapshot]) -> str:
    values = [item.returns.get("1y") for item in items if item.returns.get("1y") is not None]
    if not values:
        return "缺失"
    return f"{sum(values) / len(values):.2f}%"


def _quota_decreased_from_week_high(item: FundSnapshot) -> bool:
    return (
        item.quota_amount is not None
        and item.quota_week_high_amount is not None
        and float(item.quota_week_high_amount) > float(item.quota_amount)
    )


def _quota_increased_from_week_low(item: FundSnapshot) -> bool:
    return (
        item.quota_amount is not None
        and item.quota_week_low_amount is not None
        and float(item.quota_amount) > float(item.quota_week_low_amount)
    )


def _snapshot_time(items: list[FundSnapshot]) -> str | None:
    times = [item.collected_at for item in items if item.collected_at]
    if not times:
        return None
    value = max(times)
    value = value.replace("T", " ")
    return value[:16] if len(value) >= 16 else value


def _latest_market_time(items: list[MarketIndex]) -> str:
    times = [item.quote_time for item in items if item.quote_time]
    return max(times) if times else "缺失"


def _title_date(title: str) -> str:
    parts = title.rsplit(" ", 1)
    return parts[-1] if len(parts) == 2 else "未知"


def _format_number(value: float | None) -> str:
    return "缺失" if value is None else f"{value:,.2f}"


def _format_signed(value: float | None) -> str:
    if value is None:
        return "缺失"
    return f"{value:+,.2f}"


def _format_signed_percent(value: float | None) -> str:
    if value is None:
        return "缺失"
    return f"{value:+.2f}%"


def _script() -> str:
    return """
const formatNumber = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '缺失';
const formatSigned = (value) => Number.isFinite(Number(value)) ? `${Number(value) >= 0 ? '+' : ''}${Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '缺失';
const formatSignedPercent = (value) => Number.isFinite(Number(value)) ? `${Number(value) >= 0 ? '+' : ''}${Number(value).toFixed(2)}%` : '缺失';
const beijingFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false
});

const updateCurrentTime = () => {
  const currentTime = document.getElementById('currentTime');
  if (currentTime) {
    currentTime.textContent = `当前北京时间：${beijingFormatter.format(new Date()).replaceAll('/', '-')}`;
  }
};

let currentGroup = 'nasdaq';
let currentFilter = 'all';

const cardsForCurrentGroup = () => {
  const section = document.querySelector(`.fund-section[data-group="${currentGroup}"]`);
  return section ? Array.from(section.querySelectorAll('.fund-card')) : [];
};

const updateSummaryStats = () => {
  const cards = cardsForCurrentGroup();
  const buyable = cards.filter((card) => card.dataset.buyable === '1');
  const suspended = cards.filter((card) => card.dataset.status === 'suspended');
  const returns = cards
    .map((card) => Number(card.getAttribute('data-return-1y')))
    .filter((value) => Number.isFinite(value));
  const avg = returns.length ? `${(returns.reduce((sum, value) => sum + value, 0) / returns.length).toFixed(2)}%` : '缺失';
  const totalNode = document.querySelector('[data-stat="total"]');
  const buyableNode = document.querySelector('[data-stat="buyable"]');
  const suspendedNode = document.querySelector('[data-stat="suspended"]');
  const avgNode = document.querySelector('[data-stat="avg-return"]');
  if (totalNode) totalNode.textContent = `${cards.length}只`;
  if (buyableNode) buyableNode.textContent = `${buyable.length}只`;
  if (suspendedNode) suspendedNode.textContent = `${suspended.length}只`;
  if (avgNode) avgNode.textContent = avg;
};

const applyFundFilter = () => {
  document.querySelectorAll('.fund-card').forEach((card) => {
    const hidden = (currentFilter === 'buyable' && card.dataset.buyable !== '1') ||
      (currentFilter === 'suspended' && card.dataset.status !== 'suspended');
    card.classList.toggle('hidden-by-filter', hidden);
  });
  updateSummaryStats();
};

document.querySelectorAll('.tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    const target = tab.dataset.target;
    currentGroup = target === 'sp500' ? 'sp500' : 'nasdaq';
    document.querySelectorAll('.tab').forEach((item) => item.classList.toggle('active', item === tab));
    document.body.classList.toggle('show-sp500', currentGroup === 'sp500');
    applyFundFilter();
  });
});
document.querySelectorAll('.summary-filter').forEach((button) => {
  button.addEventListener('click', () => {
    currentFilter = button.dataset.filter || 'all';
    document.querySelectorAll('.summary-filter').forEach((item) => item.classList.toggle('active', item === button));
    applyFundFilter();
  });
});

const updateMarket = (items, refreshedAt) => {
  if (!Array.isArray(items)) {
    return;
  }
  let latest = refreshedAt || '';
  const grid = document.getElementById('marketGrid');
  if (grid) {
    grid.replaceChildren();
  }
  items.forEach((item) => {
    const card = document.createElement('article');
    card.className = 'market-card';
    card.dataset.symbol = item.symbol || '';

    const label = document.createElement('div');
    const name = document.createElement('strong');
    name.textContent = item.name || '未知指数';
    const symbol = document.createElement('span');
    symbol.textContent = item.symbol || '';
    label.append(name, symbol);

    const price = document.createElement('b');
    price.dataset.field = 'price';
    price.textContent = formatNumber(item.price);

    const change = document.createElement('em');
    change.dataset.field = 'change';
    change.textContent = `${formatSigned(item.change)} / ${formatSignedPercent(item.change_percent)}`;

    card.append(label, price, change);
    card.classList.toggle('up', Number(item.change || 0) >= 0);
    card.classList.toggle('down', Number(item.change || 0) < 0);
    if (grid) {
      grid.append(card);
    }
    if (item.quote_time && item.quote_time > latest) {
      latest = item.quote_time;
    }
  });
  const updated = document.getElementById('marketUpdated');
  if (updated && latest) {
    updated.textContent = `行情更新时间：${latest}`;
  }
};

const refreshReport = async () => {
  try {
    const response = await fetch(`report.json?ts=${Date.now()}`, { cache: 'no-store' });
    if (!response.ok) {
      return;
    }
    const report = await response.json();
    if (report.title) {
      const title = document.getElementById('reportTitle');
      if (title) {
        title.textContent = report.title;
      }
      document.title = report.title;
    }
    const reportTime = document.getElementById('reportTime');
    if (reportTime && report.generated_at) {
      reportTime.textContent = `报告时间：${report.generated_at}`;
    }
    updateMarket(report.market_indices, report.market_refreshed_at);
  } catch (_) {
  }
};

setInterval(refreshReport, 60000);
setInterval(updateCurrentTime, 30000);
updateCurrentTime();
refreshReport();
"""


def _hosting_headers() -> str:
    return """/*
  Content-Security-Policy: default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'
  Cache-Control: no-cache, max-age=0, must-revalidate
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Resource-Policy: same-origin
  X-Frame-Options: DENY

/report.json
  Cache-Control: no-store, max-age=0

/index.html
  Cache-Control: no-store, max-age=0
"""
