from __future__ import annotations

from .models import FundSnapshot


def is_special_alert(today: FundSnapshot, yesterday: FundSnapshot | None) -> bool:
    if yesterday is None:
        return False
    today_amount = today.quota_amount
    yesterday_amount = yesterday.quota_amount
    if today_amount is None or today_amount <= 0:
        return False
    if yesterday_amount == 0:
        return True
    if yesterday_amount is not None and today_amount > yesterday_amount:
        return True
    return False


def is_first_seen(today: FundSnapshot, yesterday: FundSnapshot | None) -> bool:
    return yesterday is None and today.quota_amount is not None
