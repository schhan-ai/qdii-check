import unittest
from unittest.mock import patch

from qdii_alert.http_client import HttpClient
from qdii_alert.security import SecurityError, validate_url


class FakeHeaders:
    def get_content_charset(self):
        return "utf-8"


class FakeResponse:
    def __init__(self, body, final_url):
        self.body = body
        self.final_url = final_url
        self.headers = FakeHeaders()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def geturl(self):
        return self.final_url

    def read(self, size=-1):
        if size >= 0:
            return self.body[:size]
        return self.body


class HttpSecurityTests(unittest.TestCase):
    def test_validate_url_requires_https(self):
        with self.assertRaises(SecurityError):
            validate_url("http://fund.eastmoney.com/000001.html", ["fund.eastmoney.com"])

    def test_redirect_target_must_remain_allowlisted(self):
        client = HttpClient(["fund.eastmoney.com"])
        with patch(
            "qdii_alert.http_client.urlopen",
            return_value=FakeResponse(b"ok", "https://evil.example/landing"),
        ):
            with self.assertRaises(SecurityError):
                client.get_text("https://fund.eastmoney.com/000001.html")

    def test_response_size_limit(self):
        client = HttpClient(["fund.eastmoney.com"], max_response_bytes=3)
        with patch(
            "qdii_alert.http_client.urlopen",
            return_value=FakeResponse(b"abcd", "https://fund.eastmoney.com/000001.html"),
        ):
            with self.assertRaises(RuntimeError):
                client.get_text("https://fund.eastmoney.com/000001.html")


if __name__ == "__main__":
    unittest.main()
