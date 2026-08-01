from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from qdii_alert import cloud_app
from qdii_alert.market import MarketIndex
from qdii_alert.models import FundSnapshot
from qdii_alert.service import ReportBundle


class CloudAppTests(unittest.TestCase):
    def setUp(self):
        cloud_app._cache.bundle = None
        cloud_app._cache.rendered_at = 0
        cloud_app._cache.web_dir = None
        cloud_app._cache.error = None
        cloud_app._cache.refreshing = False
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)

    def test_cloud_app_serves_dynamic_report_and_security_headers(self):
        bundle = ReportBundle(
            snapshots=[
                FundSnapshot(
                    "000001",
                    "测试纳斯达克100",
                    "nasdaq100",
                    quota_status="open",
                    quota_amount=100,
                    returns={"1y": 12.34},
                )
            ],
            previous={"000001": None},
            title="QDII额度日报 2026-06-23",
            markdown="# report",
            market_indices=[MarketIndex("纳斯达克", "^IXIC", 30245.99, -160.2, -0.53, "2026-06-23 03:20")],
        )
        with patch.dict(
            "os.environ",
            {"QDII_WEB_CACHE_DIR": self.tempdir.name, "QDII_CACHE_TTL_SECONDS": "30"},
            clear=False,
        ):
            with patch("qdii_alert.cloud_app.collect_report_bundle", return_value=bundle) as collect:
                cloud_app._ensure_report()
                status, headers, body = self._request("/")
                self.assertEqual(status, "200 OK")
                self.assertIn("Content-Security-Policy", headers)
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
                self.assertIn("纳斯达克100", body.decode("utf-8"))

                status, headers, body = self._request("/api/report")
                self.assertEqual(status, "200 OK")
                self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
                self.assertIn("no-store", headers["Cache-Control"])
                payload = json.loads(body.decode("utf-8"))
                self.assertEqual(payload["market_indices"][0]["symbol"], "^IXIC")
                self.assertEqual(payload["funds"][0]["code"], "000001")
                self.assertEqual(collect.call_count, 1)

    def test_cloud_app_rejects_non_get_methods(self):
        status, _, body = self._request("/", method="POST")
        self.assertEqual(status, "405 Method Not Allowed")
        self.assertEqual(body, b"Method not allowed")

    def test_cloud_app_does_not_require_static_report_file(self):
        web_report = Path(self.tempdir.name) / "report.json"
        self.assertFalse(web_report.exists())
        bundle = ReportBundle(
            snapshots=[FundSnapshot("000001", "测试", "nasdaq100", quota_status="open", quota_amount=1)],
            previous={"000001": None},
            title="QDII",
            markdown="# report",
            market_indices=[],
        )
        with patch.dict("os.environ", {"QDII_WEB_CACHE_DIR": self.tempdir.name}, clear=False):
            with patch("qdii_alert.cloud_app.collect_report_bundle", return_value=bundle):
                cloud_app._ensure_report()
                status, _, _ = self._request("/report.json")
        self.assertEqual(status, "200 OK")
        self.assertTrue(web_report.exists())

    def test_cold_start_serves_loading_page_without_blocking(self):
        with patch("qdii_alert.cloud_app._start_background_refresh") as refresh:
            status, headers, body = self._request("/")
        self.assertEqual(status, "200 OK")
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertIn("no-store", headers["Cache-Control"])
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertIn("正在唤醒", body.decode("utf-8"))
        refresh.assert_called_once()

    def test_cold_start_report_json_returns_accepted(self):
        with patch("qdii_alert.cloud_app._start_background_refresh") as refresh:
            status, headers, body = self._request("/report.json")
        self.assertEqual(status, "202 Accepted")
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        payload = json.loads(body.decode("utf-8"))
        self.assertEqual(payload["status"], "refreshing")
        refresh.assert_called_once()

    def test_runtime_paths_are_limited_to_workspace_or_temp(self):
        outside_path = Path("C:/Windows/System32/qdata.json")
        safe_path = cloud_app._safe_runtime_path(outside_path, "fallback.json")
        self.assertEqual(safe_path, (Path(tempfile.gettempdir()) / "fallback.json").resolve())

        temp_child = Path(tempfile.gettempdir()) / "qdii-safe-child" / "state.json"
        self.assertEqual(cloud_app._safe_runtime_path(temp_child, "fallback.json"), temp_child.resolve())

    def _request(self, path: str, method: str = "GET"):
        captured = {}

        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = dict(headers)

        body = b"".join(
            cloud_app.app(
                {
                    "REQUEST_METHOD": method,
                    "PATH_INFO": path,
                },
                start_response,
            )
        )
        return captured["status"], captured["headers"], body


if __name__ == "__main__":
    unittest.main()
