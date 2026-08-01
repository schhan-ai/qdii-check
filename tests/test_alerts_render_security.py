import os
from pathlib import Path
import unittest

from qdii_alert.alerts import is_first_seen, is_special_alert
from qdii_alert.market import MarketIndex
from qdii_alert.models import FundSnapshot
from qdii_alert.render import render_report
from qdii_alert.render import format_total_annual_fee
from qdii_alert.security import SecurityError, redact_secret, validate_url
from qdii_alert.web_report import write_web_report
from qdii_alert.secure_web import write_secure_shell


class AlertTests(unittest.TestCase):
    def test_limited_yesterday_and_positive_today_alerts(self):
        yesterday = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="limited", quota_amount=0)
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="limited", quota_amount=100)
        self.assertTrue(is_special_alert(today, yesterday))

    def test_limited_yesterday_same_positive_quota_does_not_alert(self):
        yesterday = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="limited", quota_amount=100)
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="limited", quota_amount=100)
        self.assertFalse(is_special_alert(today, yesterday))

    def test_suspended_yesterday_and_positive_today_alerts(self):
        yesterday = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="suspended", quota_amount=0)
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=10000)
        self.assertTrue(is_special_alert(today, yesterday))

    def test_increased_quota_alerts(self):
        yesterday = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="limited", quota_amount=100)
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="limited", quota_amount=200)
        self.assertTrue(is_special_alert(today, yesterday))

    def test_equal_or_lower_quota_does_not_alert(self):
        yesterday = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=200)
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=200)
        self.assertFalse(is_special_alert(today, yesterday))
        today.quota_amount = 100
        self.assertFalse(is_special_alert(today, yesterday))

    def test_first_seen_not_special(self):
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=100)
        self.assertFalse(is_special_alert(today, None))
        self.assertTrue(is_first_seen(today, None))


class RenderAndSecurityTests(unittest.TestCase):
    def test_report_contains_required_fields(self):
        yesterday = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="suspended", quota_amount=0)
        today = FundSnapshot(
            "000001",
            "测试纳指",
            "nasdaq100",
            quota_status="open",
            quota_amount=10000,
            returns={"1m": 1.1, "6m": -2.2, "1y": 3.3},
            fees={"管理费": "0.50%", "托管费": "0.10%"},
            tracking_error="0.20%",
            source_urls=["https://fund.eastmoney.com/pingzhongdata/000001.js"],
        )
        _, markdown = render_report([today], {"000001": yesterday})
        self.assertIn("特别提醒", markdown)
        self.assertIn("000001", markdown)
        self.assertIn("近1月 1.10%", markdown)
        self.assertIn("管理费0.50%", markdown)
        self.assertIn("0.20%", markdown)

    def test_url_allowlist(self):
        validate_url("https://fund.eastmoney.com/000001.html", ["fund.eastmoney.com"])
        with self.assertRaises(SecurityError):
            validate_url("https://example.com/secret", ["fund.eastmoney.com"])

    def test_secret_redaction(self):
        secret = "TEST_SENDKEY_1234567890"
        redacted = redact_secret(f"failed {secret}", secret)
        self.assertNotIn(secret, redacted)
        self.assertIn("TEST", redacted)

    def test_config_does_not_contain_serverchan_secret(self):
        with open("config/funds.yaml", encoding="utf-8") as handle:
            content = handle.read()
        self.assertNotIn("SERVERCHAN_SENDKEY", content)
        self.assertNotIn("WECHAT_SECRET", content)
        self.assertNotIn(os.environ.get("SERVERCHAN_SENDKEY", "unlikely-secret-value"), content)

    def test_web_report_escapes_untrusted_text(self):
        today = FundSnapshot(
            "000001",
            "<script>alert(1)</script>",
            "nasdaq100",
            quota_status="open",
            quota_amount=100,
        )
        output = Path("data/test_web")
        write_web_report([today], {"000001": None}, "title", "body", output)
        content = (output / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>alert(1)</script>", content)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", content)

    def test_total_fee_combines_annual_fees_only(self):
        fees = {"申购费": "1.20%", "管理费": "0.50%", "托管费": "0.15%", "销售服务费": "0.20%"}
        self.assertEqual(format_total_annual_fee(fees), "0.85%")

    def test_web_report_has_tabs_and_no_first_seen_section(self):
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=100)
        output = Path("data/test_web_tabs")
        write_web_report([today], {"000001": None}, "title", "body", output)
        content = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-target="nasdaq"', content)
        self.assertIn('data-target="sp500"', content)
        self.assertIn('data-filter="buyable"', content)
        self.assertIn('data-buyable="1"', content)
        self.assertIn('data-return-1y=', content)
        self.assertIn('data-stat="total"', content)
        self.assertIn('data-stat="buyable"', content)
        self.assertIn('data-stat="suspended"', content)
        self.assertIn('data-stat="avg-return"', content)
        self.assertNotIn("首次采集到额度", content)
        self.assertNotIn("需人工确认", content)

    def test_web_report_shows_week_quota_increase_and_decrease(self):
        decreased = FundSnapshot("000001", "额度下降基金", "nasdaq100", quota_status="limited", quota_amount=100)
        decreased.quota_week_high_amount = 500
        decreased.quota_week_high_date = "2026-06-20"
        decreased.quota_week_low_amount = 100
        decreased.quota_week_low_date = "2026-06-23"
        increased = FundSnapshot("000002", "额度增加基金", "nasdaq100", quota_status="limited", quota_amount=300)
        increased.quota_week_high_amount = 300
        increased.quota_week_high_date = "2026-06-23"
        increased.quota_week_low_amount = 50
        increased.quota_week_low_date = "2026-06-19"
        output = Path("data/test_web_quota_changes")
        write_web_report([decreased, increased], {"000001": None, "000002": None}, "title", "body", output)
        content = (output / "index.html").read_text(encoding="utf-8")
        report = (output / "report.json").read_text(encoding="utf-8")
        self.assertIn("额度变化", content)
        self.assertIn("额度下降", content)
        self.assertIn("额度增加", content)
        self.assertIn("七日最高（2026-06-20） 500元 ↓ 今日 100元", content)
        self.assertIn("七日最低（2026-06-19） 50元 ↑ 今日 300元", content)
        self.assertIn('"quota_week_high_amount": 500', report)
        self.assertIn('"quota_week_low_amount": 50', report)

    def test_web_report_highlights_wanjia_nasdaq_quota_drop(self):
        fund = FundSnapshot(
            "019441",
            "万家纳斯达克100指数发起式(QDII)A",
            "nasdaq100",
            quota_status="limited",
            quota_amount=50,
        )
        fund.quota_week_high_amount = 10000
        fund.quota_week_high_date = "2026-06-19"
        fund.quota_week_low_amount = 50
        fund.quota_week_low_date = "2026-06-23"
        output = Path("data/test_web_wanjia_drop")
        write_web_report([fund], {"019441": None}, "title", "body", output)
        content = (output / "index.html").read_text(encoding="utf-8")
        report = (output / "report.json").read_text(encoding="utf-8")
        self.assertIn("019441", content)
        self.assertIn("quota-change down", content)
        self.assertIn("万家纳斯达克100指数发起式(QDII)A", content)
        self.assertIn('"quota_amount": 50', report)
        self.assertIn('"quota_week_high_amount": 10000', report)

    def test_web_report_static_security_headers_and_assets(self):
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=100)
        output = Path("data/test_web_security")
        write_web_report([today], {"000001": None}, "title", "body", output)
        content = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy", content)
        self.assertIn("default-src 'none'", content)
        self.assertIn('href="style.css"', content)
        self.assertIn('src="app.js"', content)
        self.assertNotIn("<script>", content)
        self.assertNotIn("<style>", content)
        self.assertNotIn("https://", content)
        self.assertTrue((output / "style.css").exists())
        self.assertTrue((output / "app.js").exists())
        self.assertTrue((output / "_headers").exists())
        self.assertTrue((output / "robots.txt").exists())

    def test_web_report_shows_date_market_indices_and_mobile_styles_without_password(self):
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=100)
        output = Path("data/test_web_market")
        write_web_report(
            [today],
            {"000001": None},
            "QDII额度日报 2026-06-21",
            "body",
            output,
            [MarketIndex("纳斯达克", "^IXIC", 19500.12, 88.1, 0.45, "2026-06-21 21:30")],
            "2026-06-21 19:28",
        )
        content = (output / "index.html").read_text(encoding="utf-8")
        css = (output / "style.css").read_text(encoding="utf-8")
        app = (output / "app.js").read_text(encoding="utf-8")
        report = (output / "report.json").read_text(encoding="utf-8")
        self.assertIn("报告时间：2026-06-21 19:28", content)
        self.assertIn("当前北京时间：--", content)
        self.assertIn("美股指数", content)
        self.assertIn("行情更新时间：2026-06-21 21:30", content)
        self.assertIn("19,500.12", content)
        self.assertIn("+88.10 / +0.45%", content)
        self.assertIn('"generated_at": "2026-06-21 19:28"', report)
        self.assertIn('"market_refreshed_at": "2026-06-21 21:30"', report)
        self.assertIn('"quote_time": "2026-06-21 21:30"', report)
        self.assertIn("setInterval(refreshReport, 60000)", app)
        self.assertIn("fetch(`report.json?ts=${Date.now()}`", app)
        self.assertIn("document.title = report.title", app)
        self.assertIn("report.market_refreshed_at", app)
        self.assertIn("grid.replaceChildren()", app)
        self.assertIn("let currentGroup = 'nasdaq'", app)
        self.assertIn("updateSummaryStats", app)
        self.assertIn("cardsForCurrentGroup", app)
        self.assertIn("updateCurrentTime()", app)
        self.assertIn("Asia/Shanghai", app)
        self.assertIn("reportTitle", content)
        self.assertIn("@media (max-width: 820px)", css)
        self.assertNotIn("解锁报告", content)
        self.assertNotIn("report.enc.json", content)

    def test_web_report_default_generated_at_uses_current_time_not_snapshot_time(self):
        old_snapshot = FundSnapshot(
            "000001",
            "测试纳指",
            "nasdaq100",
            quota_status="open",
            quota_amount=100,
            collected_at="2026-06-21T09:15:00+08:00",
        )
        output = Path("data/test_web_current_time")
        write_web_report([old_snapshot], {"000001": None}, "QDII额度日报 2026-06-22", "body", output)
        report = (output / "report.json").read_text(encoding="utf-8")
        content = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn("2026-06-22", report)
        self.assertIn("2026-06-22", content)
        self.assertNotIn("2026-06-21 09:15", report)
        self.assertNotIn("2026-06-21 09:15", content)

    def test_public_web_upload_bundle_has_static_hosting_hardening(self):
        today = FundSnapshot("000001", "测试纳指", "nasdaq100", quota_status="open", quota_amount=100)
        output = Path("data/test_web_upload_security")
        write_web_report([today], {"000001": None}, "QDII额度日报 2026-06-21", "body", output)
        headers = (output / "_headers").read_text(encoding="utf-8")
        html_content = (output / "index.html").read_text(encoding="utf-8")
        app = (output / "app.js").read_text(encoding="utf-8")
        report = (output / "report.json").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy", headers)
        self.assertIn("frame-ancestors 'none'", headers)
        self.assertIn("X-Content-Type-Options: nosniff", headers)
        self.assertIn("Permissions-Policy:", headers)
        self.assertIn("Referrer-Policy: no-referrer", headers)
        self.assertIn("connect-src 'self'", headers)
        self.assertIn("Cache-Control: no-store", headers)
        self.assertIn("/report.json", headers)
        self.assertIn("/index.html", headers)
        self.assertIn("connect-src 'self'", html_content)
        self.assertIn("Cache-Control", html_content)
        self.assertIn("Disallow: /", (output / "robots.txt").read_text(encoding="utf-8"))
        self.assertNotIn("SERVERCHAN_SENDKEY", html_content + app + report + headers)
        self.assertNotIn("schhan", html_content + app + report + headers)
        self.assertNotIn("eval(", app)
        self.assertNotIn("innerHTML", app)

    def test_startup_launcher_uses_pythonw_not_powershell(self):
        content = Path("scripts/start_qdii_refresh_loop.vbs").read_text(encoding="utf-8").lower()
        self.assertIn("pythonw.exe", content)
        self.assertNotIn("powershell.exe", content)

    def test_secure_shell_contains_no_plain_report_data(self):
        normal = Path("data/test_web_security")
        normal.mkdir(parents=True, exist_ok=True)
        (normal / "style.css").write_text("body{}", encoding="utf-8")
        output = Path("data/test_secure_shell")
        write_secure_shell(output)
        content = (output / "index.html").read_text(encoding="utf-8")
        app = (output / "app.js").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy", content)
        self.assertIn("connect-src 'self'", content)
        self.assertNotIn("测试纳指", content)
        self.assertNotIn("测试纳指", app)
        self.assertNotIn("<script>", content)

    def test_no_miniprogram_frontend_left_with_secrets_or_send_api(self):
        if not Path("miniprogram").exists():
            return
        forbidden = [
            "WECHAT_SECRET",
            "AppSecret",
            "SERVERCHAN_SENDKEY",
            "cgi-bin/message/subscribe/send",
            "access_token",
        ]
        for path in Path("miniprogram").rglob("*"):
            if path.is_file() and path.suffix.lower() in {".js", ".json", ".wxml", ".wxss", ".md"}:
                content = path.read_text(encoding="utf-8")
                for token in forbidden:
                    self.assertNotIn(token, content, f"{token} leaked in {path}")


if __name__ == "__main__":
    unittest.main()
