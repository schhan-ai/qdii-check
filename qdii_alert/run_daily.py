from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .alerts import is_special_alert
from .config import load_config
from .http_client import HttpClient
from .notifier import ServerChanNotifier
from .security import redact_secret
from .service import collect_report_bundle
from .state import save_state
from .web_report import write_web_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send daily QDII quota report via ServerChan")
    parser.add_argument("--config", default="config/funds.yaml")
    parser.add_argument("--state", default="data/state.json")
    parser.add_argument(
        "--notify-channel",
        default=None,
        choices=["serverchan", "none"],
        help="Notification channel. Defaults to QDII_NOTIFY_CHANNEL or none.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Collect and render report without sending WeChat")
    parser.add_argument("--no-send", action="store_true", help="Persist state but do not send WeChat")
    parser.add_argument("--web-output", default="data/web", help="Directory for generated static web report")
    args = parser.parse_args(argv)

    _setup_logging()
    bundle = collect_report_bundle(args.config, args.state, persist_state=False)
    write_web_report(
        bundle.snapshots,
        bundle.previous,
        bundle.title,
        bundle.markdown,
        args.web_output,
        bundle.market_indices,
    )

    if args.dry_run:
        print(bundle.markdown)
        return 0

    save_state(bundle.snapshots, args.state)

    notify_channel = args.notify_channel or __import__("os").environ.get("QDII_NOTIFY_CHANNEL", "none")
    if args.no_send or notify_channel == "none":
        print(bundle.markdown)
        return 0

    try:
        config = load_config(args.config)
        http = HttpClient(
            config.allowed_domains,
            timeout=config.request_timeout_seconds,
            retries=config.request_retries,
            max_response_bytes=config.max_response_bytes,
        )
        notifier = ServerChanNotifier(http)
        response = notifier.send(bundle.title, bundle.markdown)
        logging.info("ServerChan response: %s", redact_secret(response, notifier.sendkey))
    except Exception as exc:
        secret = getattr(locals().get("notifier"), "sendkey", None) or getattr(locals().get("notifier"), "secret", None)
        logging.error("Notification failed: %s", redact_secret(str(exc), secret))
        return 2

    special_count = sum(1 for snapshot in bundle.snapshots if is_special_alert(snapshot, bundle.previous.get(snapshot.code)))
    logging.info("Sent QDII report. funds=%s special=%s", len(bundle.snapshots), special_count)
    return 0


def _setup_logging() -> None:
    Path("data").mkdir(exist_ok=True)
    logging.basicConfig(
        filename="data/qdii_alert.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )


if __name__ == "__main__":
    sys.exit(main())
