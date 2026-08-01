from __future__ import annotations

from dataclasses import dataclass

from .collectors import EastmoneyCollector
from .config import load_config
from .http_client import HttpClient
from .market import MarketIndex, fetch_market_indices
from .models import FundSnapshot
from .overrides import apply_tracking_error_overrides
from .render import render_report
from .state import apply_quota_week_stats, load_quota_history_seeds, load_state, previous_snapshot, save_state, with_quota_history_seeds


@dataclass(frozen=True)
class ReportBundle:
    snapshots: list[FundSnapshot]
    previous: dict[str, FundSnapshot | None]
    title: str
    markdown: str
    market_indices: list[MarketIndex]


def collect_report_bundle(
    config_path: str = "config/funds.yaml",
    state_path: str = "data/state.json",
    persist_state: bool = False,
) -> ReportBundle:
    config = load_config(config_path)
    http = HttpClient(
        config.allowed_domains,
        timeout=config.request_timeout_seconds,
        retries=config.request_retries,
        max_response_bytes=config.max_response_bytes,
    )
    old_state = with_quota_history_seeds(load_state(state_path), load_quota_history_seeds())
    collector = EastmoneyCollector(config, http)
    snapshots = collector.collect()
    apply_tracking_error_overrides(snapshots)
    market_indices = fetch_market_indices(http)
    previous = {snapshot.code: previous_snapshot(old_state, snapshot.code) for snapshot in snapshots}
    apply_quota_week_stats(old_state, snapshots)
    title, markdown = render_report(snapshots, previous)
    if persist_state:
        save_state(snapshots, state_path, old_state)
    return ReportBundle(
        snapshots=snapshots,
        previous=previous,
        title=title,
        markdown=markdown,
        market_indices=market_indices,
    )
