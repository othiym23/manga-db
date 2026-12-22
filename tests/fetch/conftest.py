"""Fixtures for the fetcher tests: scripts/ on sys.path (the package is
imported as `fetch`, so its queue.py never shadows the standard library's),
a local image server, and the loader tests' throwaway database."""

import importlib.util
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psycopg
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "scripts") not in sys.path:
    sys.path.append(str(REPO / "scripts"))

# tests/load/conftest.py is also named conftest: load it under its own name.
_spec = importlib.util.spec_from_file_location(
    "load_conftest", REPO / "tests" / "load" / "conftest.py"
)
load_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(load_conftest)

# pytest needs both names visible here: migrated_db depends on _template_db.
migrated_db = load_conftest.migrated_db
_template_db = load_conftest._template_db

# Tiny images, from literal bytes: only their first bytes matter to sniff().
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x00IEND\xaeB`\x82"
)
WEBP = b"RIFF\x1a\x00\x00\x00WEBPVP8L\x0d\x00\x00\x00\x2f\x00\x00\x00\x10\x07\x10\x11\x11\x88\x88\xfe\x07\x00"


class ImageServer:
    """An http.server in a thread. routes maps a path to a handler function
    (request handler -> None); each request's path and headers are kept, and a
    handler may record what it wrote in `written` and set `done`."""

    def __init__(self) -> None:
        self.routes: dict = {}
        self.requests: list[tuple[str, dict]] = []
        self.written: dict[str, int] = {}
        self.done: dict[str, threading.Event] = {}
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):  # noqa: N802
                server.requests.append((self.path, dict(self.headers)))
                route = server.routes.get(self.path)
                if route is None:
                    self.send_error(404)
                    return
                route(self)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, path: str, host: str = "127.0.0.1") -> str:
        return f"http://{host}:{self.port}{path}"

    def reset(self) -> None:
        self.routes.clear()
        self.requests.clear()
        self.written.clear()
        self.done.clear()


def serve_bytes(body: bytes, content_type: str = "application/octet-stream"):
    def route(h):
        h.send_response(200)
        h.send_header("Content-Type", content_type)
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    return route


@pytest.fixture(scope="session")
def _image_server():
    server = ImageServer()
    yield server
    server.httpd.shutdown()


@pytest.fixture
def image_server(_image_server):
    _image_server.reset()
    yield _image_server
    _image_server.reset()


def fetcher_dsn(dsn: str) -> str:
    """Give cover_fetcher a random password (never printed) in the throwaway
    database's cluster; return the DSN for that role."""
    password = secrets.token_urlsafe(16)
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(f"ALTER ROLE cover_fetcher PASSWORD '{password}'")
    base = psycopg.conninfo.conninfo_to_dict(dsn)
    base.update(user="cover_fetcher", password=password)
    return psycopg.conninfo.make_conninfo(**base)
