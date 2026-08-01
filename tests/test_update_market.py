import json
from pathlib import Path
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from qdii_alert.market import INDEX_SYMBOLS, MarketIndex
from qdii_alert.market import fetch_market_indices
from qdii_alert.update_market import main


class UpdateMarketTests(unittest.TestCase):
    def test_market_symbols_match_required_indices(self):
        self.assertEqual(INDEX_SYMBOLS["nasdaq"], ("纳斯达克", "^IXIC"))
        self.assertEqual(INDEX_SYMBOLS["sp500"], ("标普500", "^GSPC"))

    def test_market_fetch_falls_back_to_sina_when_yahoo_fails(self):
        class FakeHttp:
            def get_text(self, url, headers=None):
                if "query1.finance.yahoo.com" in url:
                    raise RuntimeError("blocked")
                if "gb_ixic" in url:
                    return 'var hq_str_gb_ixic="纳斯达克,25495.9783,-0.36,2026-06-25 01:48:08,-91.0608";'
                if "gb_inx" in url:
                    return 'var hq_str_gb_inx="标普500指数,7352.2798,-0.18,2026-06-25 01:47:50,-13.1800";'
                raise AssertionError(url)

        quotes = fetch_market_indices(FakeHttp())
        self.assertEqual(quotes[0].symbol, "^IXIC")
        self.assertEqual(quotes[0].price, 25495.9783)
        self.assertEqual(quotes[0].change, -91.0608)
        self.assertEqual(quotes[0].change_percent, -0.36)
        self.assertEqual(quotes[0].quote_time, "2026-06-25 01:48:08")
        self.assertEqual(quotes[1].symbol, "^GSPC")
        self.assertEqual(quotes[1].price, 7352.2798)

    def test_update_market_refreshes_report_json_only(self):
        report = Path("data/test_market_report.json")
        report.write_text(
            json.dumps({"title": "QDII", "market_indices": [], "funds": [{"code": "000001"}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        with patch(
            "qdii_alert.update_market.fetch_market_indices",
            return_value=[MarketIndex("纳斯达克", "^IXIC", 123.45, 1.2, 0.98, "2026-06-21 21:31")],
        ):
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["--report", str(report)]), 0)
        payload = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(payload["funds"], [{"code": "000001"}])
        self.assertEqual(payload["market_indices"][0]["price"], 123.45)
        self.assertEqual(payload["market_indices"][0]["quote_time"], "2026-06-21 21:31")
        self.assertRegex(payload["market_refreshed_at"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")


if __name__ == "__main__":
    unittest.main()
