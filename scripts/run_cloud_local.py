from __future__ import annotations

from wsgiref.simple_server import make_server

from qdii_alert.cloud_app import app


if __name__ == "__main__":
    with make_server("127.0.0.1", 8000, app) as server:
        print("QDII cloud app listening on http://127.0.0.1:8000/")
        server.serve_forever()
