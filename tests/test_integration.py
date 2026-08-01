import unittest

from qdii_alert.collectors import EastmoneyCollector
from qdii_alert.config import AppConfig
from qdii_alert.render import render_report


class FakeHttp:
    def __init__(self):
        self.allowed_domains = ["fundsuggest.eastmoney.com", "fund.eastmoney.com", "fundf10.eastmoney.com"]

    def get_text(self, url, headers=None):
        if "fundcode_search.js" in url:
            return 'var r = [["000001","CSNZ","测试纳斯达克100指数(QDII)","QDII","CESHINAZHI"],["000002","DG","测试德国股票(QDII)","QDII","DEGUO"]];'
        if "FundSearchPageAPI" in url:
            return '{"Data":[{"CODE":"000001","NAME":"测试纳斯达克100指数(QDII)"},{"CODE":"000002","NAME":"测试德国股票(QDII)"}]}'
        if "pingzhongdata/000001" in url:
            return """
            var syl_1y="1.23";
            var syl_6y="-2.34";
            var syl_1nian="12.34";
            """
        if "jbgk_000001" in url:
            return "管理费率</th><td>0.50%</td><th>托管费率</th><td>0.10%</td> 近一年跟踪误差：0.25%"
        if "jjgg_000001" in url:
            return "<html>关于恢复申购的公告：每日累计申购金额不超过1万元。</html>"
        raise RuntimeError(url)


class IntegrationTests(unittest.TestCase):
    def test_collect_and_render_with_fixtures(self):
        config = AppConfig(
            search_keywords=["纳斯达克100"],
            nasdaq100_keywords=["纳斯达克100"],
            sp500_keywords=["标普500"],
            exclude_keywords=[],
            allowed_domains=[],
        )
        snapshots = EastmoneyCollector(config, FakeHttp()).collect()
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0].code, "000001")
        self.assertEqual(snapshots[0].quota_amount, 10000)
        self.assertEqual(snapshots[0].returns["1m"], 1.23)
        self.assertEqual(snapshots[0].tracking_error, "0.25%")
        self.assertEqual(snapshots[0].fees["管理费"], "0.50%")
        _, markdown = render_report(snapshots, {"000001": None})
        self.assertIn("测试纳斯达克100指数", markdown)
        self.assertIn("1.00万元", markdown)


if __name__ == "__main__":
    unittest.main()
