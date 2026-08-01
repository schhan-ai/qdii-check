import unittest

from qdii_alert.config import AppConfig
from qdii_alert.parsers import is_target_fund, parse_amount, parse_percent, parse_quota_text, parse_tracking_error


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.config = AppConfig(
            search_keywords=[],
            nasdaq100_keywords=["纳斯达克100", "NASDAQ 100"],
            sp500_keywords=["标普500", "S&P 500"],
            exclude_keywords=["债"],
            allowed_domains=[],
        )

    def test_target_fund_filter(self):
        self.assertTrue(is_target_fund("某某纳斯达克100指数(QDII)", self.config))
        self.assertTrue(is_target_fund("某某标普500ETF(QDII)", self.config))
        self.assertFalse(is_target_fund("某某德国股票(QDII)", self.config))
        self.assertTrue(is_target_fund("某某纳斯达克100联接(QDII)", self.config))

    def test_quota_suspended(self):
        status, amount, _ = parse_quota_text("自今日起暂停申购，今日额度已用完")
        self.assertEqual(status, "suspended")
        self.assertEqual(amount, 0)

    def test_quota_limited_yuan(self):
        status, amount, _ = parse_quota_text("单日限额100元")
        self.assertEqual(status, "limited")
        self.assertEqual(amount, 100)

    def test_quota_limited_wan(self):
        status, amount, _ = parse_quota_text("每日累计申购金额不超过1万元")
        self.assertEqual(status, "limited")
        self.assertEqual(amount, 10000)

    def test_quota_open(self):
        status, amount, _ = parse_quota_text("恢复申购，每日额度为5万元")
        self.assertEqual(status, "open")
        self.assertEqual(amount, 50000)

    def test_percent(self):
        self.assertEqual(parse_percent("+3.21%"), 3.21)
        self.assertEqual(parse_percent("-1.20%"), -1.2)
        self.assertIsNone(parse_percent("--"))

    def test_amount_units(self):
        self.assertEqual(parse_amount("限额2亿元"), 200000000)
        self.assertEqual(parse_amount("限额3万"), 30000)

    def test_tracking_error_ignores_contract_target(self):
        self.assertIsNone(parse_tracking_error("投资目标为力争跟踪误差不超过4%，跟踪偏离度最小化。"))

    def test_tracking_error_accepts_actual_metric(self):
        self.assertEqual(parse_tracking_error("近一年跟踪误差：1.23%。"), "1.23%")


if __name__ == "__main__":
    unittest.main()
