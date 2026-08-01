from __future__ import annotations

import os

from .http_client import HttpClient


class ServerChanNotifier:
    def __init__(self, http: HttpClient, sendkey: str | None = None):
        self.http = http
        self.sendkey = sendkey if sendkey is not None else os.environ.get("SERVERCHAN_SENDKEY")

    def send(self, title: str, markdown: str) -> str:
        if not self.sendkey:
            raise RuntimeError("SERVERCHAN_SENDKEY is not set")
        url = f"https://sctapi.ftqq.com/{self.sendkey}.send"
        return self.http.post_form(url, {"title": title, "desp": markdown})
