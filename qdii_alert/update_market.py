from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import load_config
from .http_client import HttpClient
from .market import fetch_market_indices
from .timeutil import now_beijing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh market indices in the static QDII web report")
    parser.add_argument("--config", default="config/funds.yaml")
    parser.add_argument("--report", default="data/web/report.json")
    args = parser.parse_args(argv)

    report_path = Path(args.report)
    if not report_path.exists():
        raise FileNotFoundError(f"Report JSON does not exist: {report_path}")

    config = load_config(args.config)
    http = HttpClient(
        config.allowed_domains,
        timeout=config.request_timeout_seconds,
        retries=config.request_retries,
        max_response_bytes=config.max_response_bytes,
    )
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    payload["market_indices"] = [item.to_dict() for item in fetch_market_indices(http)]
    payload["market_refreshed_at"] = now_beijing().strftime("%Y-%m-%d %H:%M")
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(payload["market_refreshed_at"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
