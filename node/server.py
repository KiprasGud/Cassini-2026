"""Minimal standard-library HTTP server receiving village resilience node telemetry (C08).

    python -m node.server --host 127.0.0.1 --port 8080 --out data/processed/nodes.json
"""
from __future__ import annotations

import argparse
import json
import hmac
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from node.device import from_teltonika_payload
from node.schema import DEFAULT_NODES_PATH, NodeStore, ValidationError

MAX_BODY_BYTES = 64 * 1024


class _NodeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_cls, store: NodeStore, token: str, origin: str):
        self.store = store
        self.token = token
        self.origin = origin
        super().__init__(server_address, handler_cls)


class NodeRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler exposing /node, /node/teltonika, /nodes, and /health."""

    server: _NodeHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: Any) -> None:
        body = (json.dumps(payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Any:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise ValidationError("Content-Length header is required")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValidationError("invalid Content-Length header") from exc
        if length <= 0 or length > MAX_BODY_BYTES:
            raise ValidationError(f"request body must be between 1 and {MAX_BODY_BYTES} bytes")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid JSON body: {exc}") from exc

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors_headers()
        self.end_headers()

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin")
        if origin == self.server.origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            nodes = self.server.store.list_nodes()
            self._send_json(HTTPStatus.OK, {"ok": True, "nodes": len(nodes)})
        elif path == "/nodes":
            self._send_json(HTTPStatus.OK, self.server.store.list_nodes())
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path not in ("/node", "/node/teltonika"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})
            return
        provided = self.headers.get("Authorization", "")
        if not hmac.compare_digest(provided.encode("utf-8"), f"Bearer {self.server.token}".encode("utf-8")):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "unauthorized"})
            return
        try:
            payload = self._read_json_body()
            if path == "/node/teltonika":
                payload = from_teltonika_payload(payload)
            if isinstance(payload, dict) and payload.get("simulated") is not True:
                # A shared token proves access, not that a reading came from a physical device.
                payload = {**payload, "simulated": True, "source": "unverified telemetry"}
            record, updated = self.server.store.upsert(payload)
        except ValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, {"ok": True, "updated": updated, "node": record})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    out_path: Path | str | None = None,
    token: str | None = None,
    origin: str = "http://127.0.0.1:8000",
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer for node telemetry ingestion."""
    token = token or os.environ.get("NODE_TOKEN")
    if not token:
        raise ValueError("NODE_TOKEN must be set to a non-empty shared token")
    if not origin or origin == "*":
        raise ValueError("CORS origin must be a specific origin")
    store = NodeStore(out_path)
    return _NodeHTTPServer((host, port), NodeRequestHandler, store, token, origin)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Village resilience node HTTP telemetry server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="TCP port (default: 8080)")
    parser.add_argument("--origin", default="http://127.0.0.1:8000", help="Allowed browser origin")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_NODES_PATH,
        help=f"Output JSON file (default: {DEFAULT_NODES_PATH})",
    )
    args = parser.parse_args(argv)

    try:
        srv = create_server(host=args.host, port=args.port, out_path=args.out, origin=args.origin)
    except ValueError as exc:
        parser.error(str(exc))
    addr, port = srv.server_address
    print(f"Node telemetry server listening on http://{addr}:{port} -> {args.out}")
    print("  POST /node | POST /node/teltonika | GET /nodes | GET /health")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down node server.")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
