"""guard.fetch against a local http.server: never a real site. Host names
other than 127.0.0.1 resolve through a stub (cover-attach D5, D9)."""

import socket
import ssl
import threading
import time

import pytest

from fetch import guard

from .conftest import JPEG, PNG, WEBP, serve_bytes


class Resolver:
    """A getaddrinfo stub: names in `table` resolve to the given address(es), any
    other name goes to the real resolver (127.0.0.1 and localhost only, in
    these tests). Every call is recorded."""

    def __init__(self, table: dict[str, str | list[str]] | None = None) -> None:
        self.table = table or {}
        self.calls: list[str] = []

    def __call__(self, host, port, *args, **kwargs):
        self.calls.append(host)
        if host in self.table:
            found = self.table[host]
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))
                for address in ([found] if isinstance(found, str) else found)
            ]
        return socket.getaddrinfo(host, port, *args, **kwargs)


def _drip(path: str, server, chunk: bytes, pause: float, headers: dict):
    """A route that sends headers, then `chunk` every `pause` seconds until
    the client goes away (or 30 s), recording the body bytes written."""

    def route(h):
        server.done[path] = threading.Event()
        server.written[path] = 0
        h.send_response(200)
        for k, v in headers.items():
            h.send_header(k, v)
        h.end_headers()
        chunked = headers.get("Transfer-Encoding") == "chunked"
        end = time.monotonic() + 30
        try:
            while time.monotonic() < end:
                data = b"%x\r\n%s\r\n" % (len(chunk), chunk) if chunked else chunk
                h.wfile.write(data)
                h.wfile.flush()
                server.written[path] += len(chunk)
                if pause:
                    time.sleep(pause)
        except OSError:
            pass
        finally:
            h.close_connection = True
            server.done[path].set()

    return route


@pytest.mark.parametrize(
    ("path", "served", "mime"),
    [
        ("/a.jpg", JPEG, "image/jpeg"),
        ("/a.png", PNG, "image/png"),
        ("/a.webp", WEBP, "image/webp"),
    ],
)
def test_jpeg_png_webp_returned_byte_for_byte(image_server, path, served, mime):
    # Content-Type is wrong on purpose: the type comes from the bytes.
    image_server.routes[path] = serve_bytes(served, "text/plain")
    url = image_server.url(path)
    result = guard.fetch(url, allow_loopback=True)
    assert isinstance(result, guard.Fetched)
    assert result.bytes == served
    assert result.mime == mime
    assert result.final_url == url
    _, headers = image_server.requests[0]
    assert headers["Host"] == f"127.0.0.1:{image_server.port}"
    assert headers["Accept"] == "image/avif,image/webp,image/png,image/jpeg,*/*;q=0.5"
    assert headers["User-Agent"] == "cover-fetcher/1"
    assert not {"Cookie", "Referer"} & set(headers)


def test_connection_close_reply_read(image_server):
    # A reply that closes the connection (Connection: close, or any HTTP/1.0
    # server) makes http.client close the socket after the headers; reading
    # the body must not then fail as "network" (seen in the stack, Task 3).
    def route(h):
        h.send_response(200)
        h.send_header("Content-Length", str(len(PNG)))
        h.send_header("Connection", "close")
        h.end_headers()
        h.wfile.write(PNG)
        h.close_connection = True

    image_server.routes["/close.png"] = route
    result = guard.fetch(image_server.url("/close.png"), allow_loopback=True)
    assert isinstance(result, guard.Fetched), result
    assert result.bytes == PNG


def test_bad_scheme_refused():
    assert guard.fetch("ftp://x/a.jpg") == guard.Refused("bad_scheme", None)


def test_private_address_refused(image_server, monkeypatch):
    """Every address is checked, not only the first: 127.0.0.1 is allowed
    here, 10.0.0.5 is not. Nothing is connected."""
    image_server.routes["/a.png"] = serve_bytes(PNG)
    connected = []

    def record(address, *args, **kwargs):
        connected.append(address)
        raise OSError("the test refuses every connection")

    monkeypatch.setattr(guard.socket, "create_connection", record)
    resolver = Resolver({"private.test": ["127.0.0.1", "10.0.0.5"]})
    result = guard.fetch(
        image_server.url("/a.png", host="private.test"),
        allow_loopback=True,
        resolver=resolver,
    )
    assert result == guard.Refused("private_address", None)
    assert resolver.calls == ["private.test"]
    assert connected == []
    assert image_server.requests == []


def test_tailscale_range_refused(image_server):
    resolver = Resolver({"tailnet.test": "100.101.1.1"})
    result = guard.fetch(
        image_server.url("/a.png", host="tailnet.test"),
        allow_loopback=True,
        resolver=resolver,
    )
    assert result == guard.Refused("private_address", None)
    assert image_server.requests == []


def test_loopback_refused_without_flag(image_server):
    image_server.routes["/a.png"] = serve_bytes(PNG)
    result = guard.fetch(image_server.url("/a.png"))
    assert result == guard.Refused("private_address", None)
    assert image_server.requests == []


def test_redirect_to_private_refused(image_server):
    def redirect(h):
        h.send_response(302)
        h.send_header("Location", "http://internal.test/")
        h.send_header("Content-Length", "0")
        h.end_headers()

    image_server.routes["/moved"] = redirect
    resolver = Resolver({"internal.test": "192.168.1.1"})
    result = guard.fetch(
        image_server.url("/moved"), allow_loopback=True, resolver=resolver
    )
    assert result == guard.Refused("private_address", None)
    assert "internal.test" in resolver.calls


def test_redirect_followed(image_server):
    def redirect(h):
        h.send_response(301)
        h.send_header("Location", "/a.png")
        h.send_header("Content-Length", "0")
        h.end_headers()

    image_server.routes["/old"] = redirect
    image_server.routes["/a.png"] = serve_bytes(PNG)
    result = guard.fetch(image_server.url("/old"), allow_loopback=True)
    assert result == guard.Fetched(PNG, "image/png", image_server.url("/a.png"))


def test_not_image_refused(image_server):
    image_server.routes["/page"] = serve_bytes(b"<!doctype html><p>hi", "image/png")
    result = guard.fetch(image_server.url("/page"), allow_loopback=True)
    assert result == guard.Refused("not_image", None)


def test_http_error(image_server):
    def forbidden(h):
        h.send_response(403)
        h.send_header("Content-Length", "0")
        h.end_headers()

    image_server.routes["/no"] = forbidden
    result = guard.fetch(image_server.url("/no"), allow_loopback=True)
    assert result == guard.Refused("not_found", 403)


def test_length_over_cap_refused_before_reading(image_server):
    image_server.routes["/big"] = _drip(
        "/big",
        image_server,
        b"\xff" * 4096,
        0.005,
        {"Content-Length": "11534336", "Content-Type": "image/jpeg"},
    )
    result = guard.fetch(image_server.url("/big"), allow_loopback=True)
    assert result == guard.Refused("too_large", None)
    assert image_server.done["/big"].wait(10)
    assert image_server.written["/big"] < 64 * 1024


def test_body_cut_at_cap_without_length(image_server):
    image_server.routes["/endless"] = _drip(
        "/endless",
        image_server,
        b"\xff\xd8\xff" + b"\x00" * 65533,
        0,
        {"Transfer-Encoding": "chunked", "Content-Type": "image/jpeg"},
    )
    result = guard.fetch(image_server.url("/endless"), allow_loopback=True)
    assert result == guard.Refused("too_large", None)
    assert image_server.done["/endless"].wait(10)


def _raw_drip(prefix: bytes):
    """A raw-socket server for one connection: it reads the request (or the
    TLS ClientHello), sends prefix, then one byte every 0.2 s for up to 5 s.
    Returns its port."""
    srv = socket.create_server(("127.0.0.1", 0))

    def run():
        with srv:
            conn, _ = srv.accept()
        with conn:
            conn.recv(65536)
            end = time.monotonic() + 5
            try:
                conn.sendall(prefix)
                while time.monotonic() < end:
                    conn.sendall(b"a")
                    time.sleep(0.2)
            except OSError:
                pass

    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


@pytest.mark.parametrize(
    ("scheme", "prefix"),
    [
        ("http", b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n\xff\xd8"),
        ("http", b"HTTP/1.1 200 OK\r\nX-Pad: "),
        ("http", b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n4;ext="),
        # A TLS record header promising 16 KiB, then the record dripped.
        ("https", b"\x16\x03\x03\x40\x00"),
    ],
    ids=["body", "headers", "chunk-size", "tls-handshake"],
)
def test_slow_body_times_out(monkeypatch, scheme, prefix):
    """The 30 s budget is total: a server dripping one byte at a time, in the
    body, the headers, a chunk-size line or the TLS handshake, is cut off at
    the deadline (patched to 1 s), not after each slow read."""
    monkeypatch.setattr(guard, "TOTAL_TIMEOUT_S", 1)
    port = _raw_drip(prefix)
    started = time.monotonic()
    result = guard.fetch(f"{scheme}://127.0.0.1:{port}/slow", allow_loopback=True)
    assert result == guard.Refused("timeout", None)
    assert time.monotonic() - started < 1.5


def test_loopback_to_redirects_connection(image_server, monkeypatch):
    """With loopback_to, a URL on localhost connects to that host instead,
    and the Host header stays the URL's. localhost resolves (by the stub) to
    127.0.0.9, so only the redirected connection reaches the server."""
    image_server.routes["/a.png"] = serve_bytes(PNG)
    connected = []
    real = socket.create_connection

    def record(address, *args, **kwargs):
        connected.append(address)
        return real(address, *args, **kwargs)

    monkeypatch.setattr(guard.socket, "create_connection", record)
    url = image_server.url("/a.png", host="localhost")
    result = guard.fetch(
        url,
        allow_loopback=True,
        resolver=Resolver({"localhost": "127.0.0.9"}),
        loopback_to="127.0.0.1",
    )
    assert result == guard.Fetched(PNG, "image/png", url)
    assert connected == [("127.0.0.1", image_server.port)]
    _, headers = image_server.requests[0]
    assert headers["Host"] == f"localhost:{image_server.port}"


class _Plain(socket.socket):
    def do_handshake(self):
        pass


def _tls_stub(monkeypatch) -> list[str]:
    """cryptography is not a dependency, so https is tested through a stub
    TLS context: it records server_hostname and leaves the socket plain (the
    local server speaks http). Returns the recorded names."""
    wrapped: list[str] = []

    class Context:
        def wrap_socket(self, sock, server_hostname, **_):
            wrapped.append(server_hostname)
            return _Plain(fileno=sock.detach())

    monkeypatch.setattr(guard.ssl, "create_default_context", Context)
    return wrapped


def test_https_wraps_with_url_hostname(image_server, monkeypatch):
    """https connects to the checked address and wraps the socket with
    server_hostname set to the URL's host."""
    image_server.routes["/a.png"] = serve_bytes(PNG)
    wrapped = _tls_stub(monkeypatch)
    url = f"https://images.test:{image_server.port}/a.png"
    result = guard.fetch(
        url, allow_loopback=True, resolver=Resolver({"images.test": "127.0.0.1"})
    )
    assert result == guard.Fetched(PNG, "image/png", url)
    assert wrapped == ["images.test"]
    _, headers = image_server.requests[0]
    assert headers["Host"] == f"images.test:{image_server.port}"


def test_deadline_before_handshake_times_out(monkeypatch):
    """The deadline passes while the socket is being wrapped, so the watchdog
    shuts the SSLSocket down as soon as it is watched, before its handshake (which then fails on the unwrapped
    socket, AttributeError): still Refused("timeout"), never an exception."""
    monkeypatch.setattr(guard, "TOTAL_TIMEOUT_S", 0.2)
    real = ssl.create_default_context()

    class Slow:
        def wrap_socket(self, sock, **kwargs):
            wrapped = real.wrap_socket(sock, **kwargs)
            time.sleep(0.4)  # the deadline passes with the plain socket detached
            return wrapped

    monkeypatch.setattr(guard.ssl, "create_default_context", Slow)
    with socket.create_server(("127.0.0.1", 0)) as srv:
        port = srv.getsockname()[1]
        result = guard.fetch(f"https://127.0.0.1:{port}/a.png", allow_loopback=True)
    assert result == guard.Refused("timeout", None)


def test_non_ascii_path_sent_percent_encoded(image_server):
    """A pasted URL may hold the path in plain Japanese: it is sent encoded."""
    image_server.routes["/%E8%A1%A8%E7%B4%99.png"] = serve_bytes(PNG)
    result = guard.fetch(image_server.url("/表紙.png"), allow_loopback=True)
    assert isinstance(result, guard.Fetched)
    assert result.bytes == PNG


def test_international_host_name_sent_as_idna(image_server, monkeypatch):
    """A host in Japanese goes on the wire (Host, and SNI) in its ASCII form."""
    image_server.routes["/a.png"] = serve_bytes(PNG)
    wrapped = _tls_stub(monkeypatch)
    url = f"https://表紙.test:{image_server.port}/a.png"
    result = guard.fetch(
        url, allow_loopback=True, resolver=Resolver({"xn--mb0ao5u.test": "127.0.0.1"})
    )
    assert result == guard.Fetched(PNG, "image/png", url)
    assert wrapped == ["xn--mb0ao5u.test"]
    _, headers = image_server.requests[0]
    assert headers["Host"] == f"xn--mb0ao5u.test:{image_server.port}"
