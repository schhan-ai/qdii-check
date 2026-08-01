from __future__ import annotations

from datetime import datetime, timezone, timedelta


BEIJING_TZ = timezone(timedelta(hours=8), name="CST")


def now_beijing() -> datetime:
    return datetime.now(BEIJING_TZ)
