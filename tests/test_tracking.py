import unittest
from pathlib import Path

from qdii_alert.models import FundSnapshot
from qdii_alert.overrides import apply_tracking_error_overrides
from qdii_alert.tracking import calculate_tracking_error, parse_fund_daily_returns


class TrackingTests(unittest.TestCase):
    def test_parse_fund_daily_returns(self):
        script = 'var Data_netWorthTrend = [{"x":1704067200000,"equityReturn":1.5},{"x":1704153600000,"equityReturn":-0.5}];'
        returns = parse_fund_daily_returns(script)
        self.assertEqual(returns["2024-01-01"], 0.015)
        self.assertEqual(returns["2024-01-02"], -0.005)

    def test_calculate_tracking_error(self):
        fund = {f"2024-01-{day:02d}": day / 10000 for day in range(1, 70)}
        index = {f"2024-01-{day:02d}": (day - 1) / 10000 for day in range(1, 70)}
        self.assertTrue(calculate_tracking_error(fund, index).startswith("估算"))

    def test_calculate_tracking_error_requires_enough_points(self):
        self.assertIsNone(calculate_tracking_error({"2024-01-01": 0.01}, {"2024-01-01": 0.01}))

    def test_apply_tracking_error_overrides(self):
        path = Path("data/test_tracking_overrides.json")
        path.parent.mkdir(exist_ok=True)
        path.write_text('{"019441":"1.58%"}', encoding="utf-8")
        snapshot = FundSnapshot("019441", "测试", "nasdaq100")
        apply_tracking_error_overrides([snapshot], path)
        self.assertEqual(snapshot.tracking_error, "1.58%")


if __name__ == "__main__":
    unittest.main()
