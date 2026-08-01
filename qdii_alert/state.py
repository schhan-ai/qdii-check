from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from .models import FundSnapshot


def load_state(path: str | Path = "data/state.json") -> dict[str, Any]:
    state_path = Path(path)
    if not state_path.exists():
        return {"funds": {}, "quota_history": {}, "last_run_at": None}
    return json.loads(state_path.read_text(encoding="utf-8"))


def load_quota_history_seeds(path: str | Path = "config/quota_history_seeds.json") -> dict[str, list[dict[str, Any]]]:
    seed_path = Path(path)
    if not seed_path.exists():
        return {}
    data = json.loads(seed_path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def with_quota_history_seeds(
    state: dict[str, Any],
    seeds: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    if not seeds:
        return state
    merged = dict(state)
    merged["quota_history_seeds"] = seeds
    return merged


def save_state(
    snapshots: list[FundSnapshot],
    path: str | Path = "data/state.json",
    base_state: dict[str, Any] | None = None,
) -> None:
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state = base_state if base_state is not None else load_state(path)
    quota_history = build_quota_history(state, snapshots)
    payload = {
        "funds": {snapshot.code: snapshot.to_dict() for snapshot in snapshots},
        "quota_history": quota_history,
        "last_run_at": snapshots[0].collected_at if snapshots else None,
    }
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=state_path.parent) as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        temp_name = handle.name
    Path(temp_name).replace(state_path)


def previous_snapshot(state: dict[str, Any], code: str) -> FundSnapshot | None:
    data = state.get("funds", {}).get(code)
    if not isinstance(data, dict):
        return None
    return FundSnapshot.from_dict(data)


def apply_quota_week_stats(state: dict[str, Any], snapshots: list[FundSnapshot]) -> dict[str, list[dict[str, Any]]]:
    quota_history = build_quota_history(state, snapshots)
    for snapshot in snapshots:
        entries = quota_history.get(snapshot.code, [])
        valid_entries = [entry for entry in entries if _number_or_none(entry.get("amount")) is not None]
        if not valid_entries:
            continue
        high = max(valid_entries, key=lambda entry: float(entry["amount"]))
        low = min(valid_entries, key=lambda entry: float(entry["amount"]))
        snapshot.quota_week_high_amount = float(high["amount"])
        snapshot.quota_week_high_date = str(high.get("date") or "")
        snapshot.quota_week_low_amount = float(low["amount"])
        snapshot.quota_week_low_date = str(low.get("date") or "")
    return quota_history


def build_quota_history(state: dict[str, Any], snapshots: list[FundSnapshot]) -> dict[str, list[dict[str, Any]]]:
    existing = state.get("quota_history", {})
    history: dict[str, list[dict[str, Any]]] = {}
    today = _snapshot_date(snapshots[0]) if snapshots else date.today()
    cutoff = today - timedelta(days=6)

    for code, entries in _history_sources(state, existing):
        cleaned = []
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            entry_date = _parse_date(entry.get("date"))
            amount = _number_or_none(entry.get("amount"))
            if entry_date is None or amount is None or entry_date < cutoff:
                continue
            cleaned.append({"date": entry_date.isoformat(), "amount": amount})
        if cleaned:
            history[str(code)] = cleaned

    for snapshot in snapshots:
        amount = _number_or_none(snapshot.quota_amount)
        if amount is None:
            continue
        entry_date = _snapshot_date(snapshot).isoformat()
        entries = [entry for entry in history.get(snapshot.code, []) if entry.get("date") != entry_date]
        entries.append({"date": entry_date, "amount": amount})
        entries.sort(key=lambda entry: str(entry["date"]))
        history[snapshot.code] = entries
    return history


def _history_sources(state: dict[str, Any], existing: object):
    if isinstance(existing, dict):
        for item in existing.items():
            yield item
    seeds = state.get("quota_history_seeds", {})
    if isinstance(seeds, dict):
        for item in seeds.items():
            yield item


def _snapshot_date(snapshot: FundSnapshot) -> date:
    parsed = _parse_datetime(snapshot.collected_at)
    return parsed.date() if parsed else date.today()


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _parse_date(value: object) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _number_or_none(value: object) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
