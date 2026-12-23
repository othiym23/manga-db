"""Fetch one image URL safely, or say why not (cover-attach D5).

The host is resolved once and every address checked; the connection then goes
to the checked address, so DNS can't change in between. https wraps that
socket with server_hostname set to the URL's host, so SNI and the certificate
check are the name's. Each redirect, up to MAX_REDIRECTS, is checked the same
way. The type comes from the first bytes, never from Content-Type.

TOTAL_TIMEOUT_S is total: a watchdog shuts the socket down at the deadline,
so a server dripping its handshake, headers or body a byte at a time can't
hold the fetcher (which serves one request at a time) past it.
"""

import http.client
import ipaddress
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit

CONNECT_TIMEOUT_S = 10
TOTAL_TIMEOUT_S = 30
MAX_BYTES = 10 * 1024 * 1024  # well above any cover; one PostgREST read
MAX_REDIRECTS = 5
CHUNK = 64 * 1024
REDIRECTS = {301, 302, 303, 307, 308}
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")  # CGNAT, the tailnet's range
LOOPBACK_HOSTS = {"127.0.0.1", "localhost"}
URL_SAFE = "!#$%&'()*+,/:;=?@[]~"
HEADERS = {
    "Accept": "image/avif,image/webp,image/png,image/jpeg,*/*;q=0.5",
    "User-Agent": "cover-fetcher/1",
}


@dataclass(frozen=True)
class Fetched:
    bytes: bytes
    mime: str
    final_url: str


@dataclass(frozen=True)
class Refused:
    reason: str  # a cover_fetch_refusal label
    http_status: int | None = None


def sniff(data: bytes) -> str | None:
    """The MIME type from the first bytes: the three 書影.image_mime allows."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _blocked(address: str, allow_loopback: bool) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if allow_loopback and ip.is_loopback:
        return False
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or (ip.version == 4 and ip in TAILSCALE)
    )


class _Refusal(Exception):
    def __init__(self, reason: str, http_status: int | None = None) -> None:
        self.refused = Refused(reason, http_status)


def fetch(
    url: str,
    *,
    allow_loopback: bool = False,
    resolver=socket.getaddrinfo,
    loopback_to: str | None = None,
) -> Fetched | Refused:
    """GET url and return its bytes unchanged, or the refusal.

    allow_loopback lets loopback addresses through (tests only). loopback_to,
    for the stack tests, connects a URL on 127.0.0.1 or localhost to that host
    instead (the fetcher's container to the test machine), keeping the URL's
    Host header.
    """
    deadline = time.monotonic() + TOTAL_TIMEOUT_S
    watchdog = _Watchdog(deadline)
    try:
        result = _follow(url, deadline, watchdog, allow_loopback, resolver, loopback_to)
    except Exception as error:
        # Cut off at the deadline, the socket may fail in any way (an
        # SSLSocket shut down from the watchdog's thread raises AttributeError
        # or ValueError): that is a timeout, whatever its type.
        if watchdog.expired:
            result = Refused("timeout")
        else:
            result = _refusal_for(error)
    finally:
        watchdog.cancel()
    # A read cut off at the deadline may also end early as if complete.
    return Refused("timeout") if watchdog.expired else result


def _refusal_for(error: BaseException) -> Refused:
    """The refusal for an error before the deadline; anything unexpected is
    raised again (drain records it)."""
    if isinstance(error, _Refusal):
        return error.refused
    if isinstance(error, TimeoutError):
        return Refused("timeout")
    if isinstance(error, (OSError, http.client.HTTPException)):
        return Refused("network")
    raise error


def _follow(url, deadline, watchdog, allow_loopback, resolver, loopback_to):
    status = None
    for _ in range(MAX_REDIRECTS + 1):
        result = _get(url, deadline, watchdog, allow_loopback, resolver, loopback_to)
        if isinstance(result, Fetched):
            return result
        url, status = result
    # Past MAX_REDIRECTS: refused as the HTTP answer it kept giving.
    return Refused("not_found", status)


class _Watchdog:
    """Shuts the current socket down at the deadline, from a timer thread,
    and remembers that it did, so the error that follows reads as timeout."""

    def __init__(self, deadline: float) -> None:
        self.expired = False
        self.sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._timer = threading.Timer(max(0.0, deadline - time.monotonic()), self._fire)
        self._timer.daemon = True
        self._timer.start()

    def watch(self, sock: socket.socket) -> None:
        with self._lock:
            self.sock = sock
            if self.expired:
                self._cut()

    def _fire(self) -> None:
        with self._lock:
            self.expired = True
            self._cut()

    def _cut(self) -> None:
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def cancel(self) -> None:
        self._timer.cancel()


def _remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise _Refusal("timeout")
    return left


def _get(
    url, deadline, watchdog, allow_loopback, resolver, loopback_to
) -> Fetched | tuple[str, int]:
    """One request: the result, or a redirect's next URL and status."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise _Refusal("bad_scheme") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise _Refusal("bad_scheme")
    try:
        # The ASCII (IDNA) form goes to the resolver, the Host header and SNI.
        host = parts.hostname.encode("idna").decode("ascii")
    except UnicodeError:
        raise _Refusal("bad_scheme") from None
    port = port or (443 if parts.scheme == "https" else 80)

    # The resolver can't be interrupted, so the watchdog doesn't bound it: the
    # system resolver's own timeout does (a few seconds per attempt), and the
    # time it takes still counts, since the deadline was set before it.
    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise _Refusal("network") from None
    addresses = [info[4][0] for info in infos]
    if not addresses:
        raise _Refusal("network")
    if any(_blocked(a, allow_loopback) for a in addresses):
        raise _Refusal("private_address")

    target = addresses[0]
    if loopback_to and host in LOOPBACK_HOSTS:
        target = loopback_to
    sock = socket.create_connection(
        (target, port), timeout=min(CONNECT_TIMEOUT_S, _remaining(deadline))
    )
    watchdog.watch(sock)
    try:
        if parts.scheme == "https":
            # wrap_socket detaches the plain socket: watch the wrapped one
            # before the handshake starts.
            sock = ssl.create_default_context().wrap_socket(
                sock, server_hostname=host, do_handshake_on_connect=False
            )
            watchdog.watch(sock)
            sock.do_handshake()
        name = f"[{host}]" if ":" in host else host
        default = 443 if parts.scheme == "https" else 80
        host_header = name if port == default else f"{name}:{port}"
        conn = http.client.HTTPConnection(host, port)
        conn.sock = sock
        # Only what HTTP can't carry is encoded (a pasted path in plain
        # Japanese, a space); existing %XX escapes are kept.
        path = quote(parts.path or "/", safe=URL_SAFE)
        if parts.query:
            path += "?" + quote(parts.query, safe=URL_SAFE)
        sock.settimeout(_remaining(deadline))
        conn.request("GET", path, headers={"Host": host_header, **HEADERS})
        sock.settimeout(_remaining(deadline))
        resp = conn.getresponse()

        if resp.status in REDIRECTS:
            location = resp.getheader("Location")
            if not location:
                raise _Refusal("not_found", resp.status)
            return urljoin(url, location), resp.status
        if not 200 <= resp.status < 300:
            raise _Refusal("not_found", resp.status)

        length = resp.getheader("Content-Length")
        if length and length.isdigit() and int(length) > MAX_BYTES:
            raise _Refusal("too_large")
        body = bytearray()
        # Once the body is read, http.client closes its file; on a reply that
        # closes the connection, that closes sock too (EBADF on the next
        # settimeout): stop when the response is closed, not at an empty read.
        while not resp.isclosed():
            sock.settimeout(_remaining(deadline))
            chunk = resp.read1(CHUNK)
            if not chunk:
                break
            body += chunk
            if len(body) > MAX_BYTES:
                raise _Refusal("too_large")
        data = bytes(body)
        mime = sniff(data)
        if mime is None:
            raise _Refusal("not_image")
        return Fetched(data, mime, url)
    finally:
        sock.close()
