from __future__ import annotations

import json
import re
from pathlib import Path

from .models import FundSnapshot


def apply_tracking_error_overrides(
    snapshots: list[FundSnapshot],
    path: str | Path = "config/alipay_tracking_errors.json",
) -> None:
    override_path = Path(path)
    if not override_path.exists():
        return
    values = json.loads(override_path.read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("tracking error overrides must be a JSON object")
    for snapshot in snapshots:
        value = values.get(snapshot.code)
        if value is None:
            continue
        value = str(value).strip()
        if not re.fullmatch(r"\d+(?:\.\d+)?%", value):
            raise ValueError(f"invalid tracking error override for {snapshot.code}")
        snapshot.tracking_error = value
