from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
LOG_PATH = DATA_DIR / "qdii_refresh_loop.log"
DAILY_MARKER_PATH = DATA_DIR / "last_daily_web_refresh.txt"
REPORT_PATH = DATA_DIR / "web" / "report.json"
CREATE_NO_WINDOW = 0x08000000


def beijing_now() -> datetime:
    return datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=8)))


def log(message: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {message}\n")


def already_running() -> bool:
    mutex_name = "Local\\QDIIRefreshLoopPython"
    ctypes.windll.kernel32.CreateMutexW(None, False, mutex_name)
    return ctypes.GetLastError() == 183


def run_module(args: list[str], log_file: Path) -> int:
    with log_file.open("w", encoding="utf-8") as handle:
        process = subprocess.run(
            [sys.executable, "-m", *args],
            cwd=PROJECT_ROOT,
            stdout=handle,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
    return int(process.returncode)


def main() -> int:
    if already_running():
        return 0

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log("QDII python refresh loop started.")

    while True:
        try:
            now = beijing_now()
            today = now.strftime("%Y-%m-%d")
            cutoff = now.replace(hour=9, minute=15, second=0, microsecond=0)
            last_daily_run = DAILY_MARKER_PATH.read_text(encoding="utf-8").strip() if DAILY_MARKER_PATH.exists() else ""

            if now >= cutoff and last_daily_run != today:
                log(f"Running full daily web refresh for {today}.")
                code = run_module(["qdii_alert.run_daily", "--notify-channel", "none"], DATA_DIR / "daily_web_refresh.last.log")
                if code == 0:
                    DAILY_MARKER_PATH.write_text(today, encoding="utf-8")
                    log(f"Daily web refresh completed for {today}.")
                else:
                    log(f"Daily web refresh failed with exit code {code}.")

            if REPORT_PATH.exists():
                code = run_module(["qdii_alert.update_market", "--report", str(REPORT_PATH)], DATA_DIR / "market_refresh.last.log")
                if code != 0:
                    log(f"Market refresh failed with exit code {code}.")
        except Exception as exc:
            log(f"Loop error: {exc}")

        time.sleep(60)


if __name__ == "__main__":
    raise SystemExit(main())
