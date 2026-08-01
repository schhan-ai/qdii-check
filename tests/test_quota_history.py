from __future__ import annotations

import unittest

from qdii_alert.models import FundSnapshot
from qdii_alert.state import apply_quota_week_stats, build_quota_history


class QuotaHistoryTests(unittest.TestCase):
    def test_week_stats_include_today_and_keep_recent_seven_days(self):
        state = {
            "quota_history": {
                "000001": [
                    {"date": "2026-06-15", "amount": 999},
                    {"date": "2026-06-17", "amount": 100},
                    {"date": "2026-06-20", "amount": 500},
                ]
            }
        }
        snapshot = FundSnapshot(
            "000001",
            "测试基金",
            "nasdaq100",
            quota_amount=300,
            collected_at="2026-06-23T09:15:00+08:00",
        )

        history = apply_quota_week_stats(state, [snapshot])

        self.assertEqual([entry["date"] for entry in history["000001"]], ["2026-06-17", "2026-06-20", "2026-06-23"])
        self.assertEqual(snapshot.quota_week_high_amount, 500)
        self.assertEqual(snapshot.quota_week_high_date, "2026-06-20")
        self.assertEqual(snapshot.quota_week_low_amount, 100)
        self.assertEqual(snapshot.quota_week_low_date, "2026-06-17")

    def test_build_history_replaces_same_day_amount(self):
        state = {"quota_history": {"000001": [{"date": "2026-06-23", "amount": 100}]}}
        snapshot = FundSnapshot("000001", "测试基金", "nasdaq100", quota_amount=200, collected_at="2026-06-23T10:00:00+08:00")
        history = build_quota_history(state, [snapshot])
        self.assertEqual(history["000001"], [{"date": "2026-06-23", "amount": 200.0}])

    def test_wanjia_nasdaq_drop_from_10000_to_50_is_detected(self):
        state = {
            "quota_history": {
                "019441": [
                    {"date": "2026-06-19", "amount": 10000},
                    {"date": "2026-06-21", "amount": 10000},
                ]
            }
        }
        snapshot = FundSnapshot(
            "019441",
            "万家纳斯达克100指数发起式(QDII)A",
            "nasdaq100",
            quota_status="limited",
            quota_amount=50,
            collected_at="2026-06-23T09:15:00+08:00",
        )

        apply_quota_week_stats(state, [snapshot])

        self.assertEqual(snapshot.quota_week_high_amount, 10000)
        self.assertEqual(snapshot.quota_week_high_date, "2026-06-19")
        self.assertEqual(snapshot.quota_amount, 50)

    def test_wanjia_nasdaq_drop_is_detected_from_seed_history(self):
        state = {
            "quota_history": {},
            "quota_history_seeds": {
                "019441": [
                    {"date": "2026-06-21", "amount": 10000, "note": "上周末每日限购1万元"},
                ]
            },
        }
        snapshot = FundSnapshot(
            "019441",
            "万家纳斯达克100指数发起式(QDII)A",
            "nasdaq100",
            quota_status="limited",
            quota_amount=50,
            collected_at="2026-06-25T09:15:00+08:00",
        )

        apply_quota_week_stats(state, [snapshot])

        self.assertEqual(snapshot.quota_week_high_amount, 10000)
        self.assertEqual(snapshot.quota_week_high_date, "2026-06-21")
        self.assertEqual(snapshot.quota_week_low_amount, 50)
        self.assertEqual(snapshot.quota_week_low_date, "2026-06-25")


if __name__ == "__main__":
    unittest.main()
