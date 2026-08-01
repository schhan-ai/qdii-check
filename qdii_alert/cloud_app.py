from __future__ import annotations

import json
import mimetypes
import os
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from traceback import format_exc
from urllib.parse import unquote

from .service import ReportBundle, collect_report_bundle
from .web_report import write_web_report


DEFAULT_CACHE_TTL_SECONDS = 300
ROUTES_FROM_WEB_CACHE = {
    "/": "index.html",
    "/index.html": "index.html",
    "/style.css": "style.css",
    "/app.js": "app.js",
    "/robots.txt": "robots.txt",
    "/_headers": "_headers",
}


@dataclass
class CloudCache:
    bundle: ReportBundle | None = None
    rendered_at: float = 0.0
    web_dir: Path | None = None
    error: str | None = None
    refreshing: bool = False


_cache = CloudCache()
_lock = threading.Lock()


def app(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    path = unquote(environ.get("PATH_INFO") or "/")
    if method not in {"GET", "HEAD"}:
        return _response(start_response, "405 Method Not Allowed", b"Method not allowed", "text/plain; charset=utf-8", method)

    try:
        if path in {"/api/report", "/report.json"}:
            bundle = _cached_report_or_refresh()
            if bundle is None:
                body = json.dumps({"status": "refreshing", "detail": "数据正在刷新，请稍后重试。"}, ensure_ascii=False).encode("utf-8")
                return _response(start_response, "202 Accepted", body, "application/json; charset=utf-8", method, no_store=True)
            report_path = _ensure_web_files(bundle) / "report.json"
            return _serve_file(start_response, report_path, "application/json; charset=utf-8", method, no_store=True)
        if path in ROUTES_FROM_WEB_CACHE:
            bundle = _cached_report_or_refresh()
            if bundle is None:
                if path in {"/", "/index.html"}:
                    return _response(start_response, "200 OK", _loading_page(), "text/html; charset=utf-8", method, no_store=True)
                return _response(start_response, "404 Not Found", b"Not ready", "text/plain; charset=utf-8", method, no_store=True)
            filename = ROUTES_FROM_WEB_CACHE[path]
            file_path = _ensure_web_files(bundle) / filename
            return _serve_file(start_response, file_path, _content_type(file_path), method, no_store=filename in {"index.html", "_headers"})
        return _response(start_response, "404 Not Found", b"Not found", "text/plain; charset=utf-8", method)
    except Exception:
        if _cache.bundle is not None and path in ROUTES_FROM_WEB_CACHE:
            file_path = _ensure_web_files(_cache.bundle) / ROUTES_FROM_WEB_CACHE[path]
            return _serve_file(start_response, file_path, _content_type(file_path), method, no_store=True, stale=True)
        body = json.dumps({"error": "report_unavailable", "detail": _safe_error()}, ensure_ascii=False).encode("utf-8")
        return _response(start_response, "503 Service Unavailable", body, "application/json; charset=utf-8", method, no_store=True)


def _ensure_report() -> ReportBundle:
    ttl = _cache_ttl_seconds()
    now = time.time()
    if _cache.bundle is not None and now - _cache.rendered_at < ttl:
        return _cache.bundle

    with _lock:
        now = time.time()
        if _cache.bundle is not None and now - _cache.rendered_at < ttl:
            return _cache.bundle
        try:
            bundle = collect_report_bundle(
                os.environ.get("QDII_CONFIG_PATH", "config/funds.yaml"),
                str(_safe_runtime_path(os.environ.get("QDII_STATE_PATH", "data/cloud_state.json"), "cloud_state.json")),
                persist_state=_persist_cloud_state(),
            )
            _cache.bundle = bundle
            _cache.rendered_at = time.time()
            _cache.web_dir = None
            _cache.error = None
            return bundle
        except Exception:
            _cache.error = format_exc()
            if _cache.bundle is not None:
                return _cache.bundle
            raise


def _cached_report_or_refresh() -> ReportBundle | None:
    ttl = _cache_ttl_seconds()
    now = time.time()
    if _cache.bundle is None:
        _start_background_refresh()
        return None
    if now - _cache.rendered_at >= ttl:
        _start_background_refresh()
    return _cache.bundle


def _start_background_refresh() -> None:
    with _lock:
        if _cache.refreshing:
            return
        _cache.refreshing = True
    thread = threading.Thread(target=_refresh_report_background, daemon=True)
    thread.start()


def _refresh_report_background() -> None:
    try:
        bundle = collect_report_bundle(
            os.environ.get("QDII_CONFIG_PATH", "config/funds.yaml"),
            str(_safe_runtime_path(os.environ.get("QDII_STATE_PATH", "data/cloud_state.json"), "cloud_state.json")),
            persist_state=_persist_cloud_state(),
        )
        with _lock:
            _cache.bundle = bundle
            _cache.rendered_at = time.time()
            _cache.web_dir = None
            _cache.error = None
    except Exception:
        with _lock:
            _cache.error = format_exc()
    finally:
        with _lock:
            _cache.refreshing = False


def _ensure_web_files(bundle: ReportBundle) -> Path:
    if _cache.web_dir and (_cache.web_dir / "index.html").exists():
        return _cache.web_dir
    root = _safe_runtime_path(os.environ.get("QDII_WEB_CACHE_DIR", Path(tempfile.gettempdir()) / "qdii_cloud_web"), "qdii_cloud_web")
    root.mkdir(parents=True, exist_ok=True)
    write_web_report(bundle.snapshots, bundle.previous, bundle.title, bundle.markdown, root, bundle.market_indices)
    _cache.web_dir = root
    return root


def _response(start_response, status: str, body: bytes, content_type: str, method: str, no_store: bool = False, stale: bool = False):
    headers = _security_headers(content_type, no_store=no_store, stale=stale)
    headers.append(("Content-Length", str(len(body))))
    start_response(status, headers)
    return [b"" if method == "HEAD" else body]


def _serve_file(start_response, file_path: Path, content_type: str, method: str, no_store: bool = False, stale: bool = False):
    body = file_path.read_bytes()
    return _response(start_response, "200 OK", body, content_type, method, no_store=no_store, stale=stale)


def _loading_page() -> bytes:
    return """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="6">
  <title>QDII额度日报</title>
</head>
<body>
  <main>
    <h1>QDII额度日报</h1>
    <p>云端服务正在唤醒并刷新最新数据，页面会自动重试。通常需要十几秒，首次冷启动可能更久。</p>
  </main>
</body>
</html>""".encode("utf-8")


def _security_headers(content_type: str, no_store: bool = False, stale: bool = False) -> list[tuple[str, str]]:
    cache_control = "no-store, max-age=0" if no_store else "public, max-age=300"
    headers = [
        ("Content-Type", content_type),
        ("Cache-Control", cache_control),
        ("Content-Security-Policy", "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "no-referrer"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"),
        ("Cross-Origin-Opener-Policy", "same-origin"),
        ("Cross-Origin-Resource-Policy", "same-origin"),
        ("X-Frame-Options", "DENY"),
    ]
    if stale:
        headers.append(("X-QDII-Stale", "1"))
    return headers


def _content_type(file_path: Path) -> str:
    if file_path.name.endswith(".js"):
        return "application/javascript; charset=utf-8"
    guessed, _ = mimetypes.guess_type(str(file_path))
    return f"{guessed or 'application/octet-stream'}; charset=utf-8"


def _cache_ttl_seconds() -> int:
    try:
        value = int(os.environ.get("QDII_CACHE_TTL_SECONDS", str(DEFAULT_CACHE_TTL_SECONDS)))
    except ValueError:
        return DEFAULT_CACHE_TTL_SECONDS
    return max(30, min(value, 3600))


def _persist_cloud_state() -> bool:
    return os.environ.get("QDII_PERSIST_STATE", "1").lower() in {"1", "true", "yes"}


def _safe_runtime_path(value: str | os.PathLike[str], fallback_name: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    try:
        resolved = candidate.resolve()
    except OSError:
        resolved = (Path(tempfile.gettempdir()) / fallback_name).resolve()

    allowed_roots = [Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()]
    if any(resolved == root or root in resolved.parents for root in allowed_roots):
        return resolved
    return (Path(tempfile.gettempdir()) / fallback_name).resolve()


def _safe_error() -> str:
    if os.environ.get("QDII_DEBUG_ERRORS", "0") == "1" and _cache.error:
        return _cache.error[-1000:]
    return "数据暂时不可用，请稍后刷新。"


application = app
