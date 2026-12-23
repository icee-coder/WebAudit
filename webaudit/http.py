"""Bounded HTTP transport with per-hop validation and DNS pinning."""
import asyncio
import http.client
import io
import ipaddress
import logging
import socket
import ssl
import time
import zlib
from urllib.parse import urlsplit, urlunsplit, urljoin, quote

from .models import Response

USER_AGENT = "WebAudit/1.0"
log = logging.getLogger(__name__)


def normalize(url: str) -> str:
    if not isinstance(url, str) or any(ord(c) < 32 or ord(c) == 127 for c in url):
        raise ValueError("Недопустимые символы URL")
    p = urlsplit(url.strip())
    if p.scheme.lower() not in ("http", "https") or not p.hostname:
        raise ValueError("Нужен абсолютный URL с http:// или https://")
    if p.username is not None or p.password is not None:
        raise ValueError("URL с учётными данными запрещён")
    host = p.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    if not host or "%" in host or "\\" in host or any(c.isspace() for c in host):
        raise ValueError("Недопустимое имя хоста")
    port = p.port
    scheme = p.scheme.lower()
    authority = f"[{host}]" if ":" in host else host
    if port is not None and port != (443 if scheme == "https" else 80):
        authority += f":{port}"
    path = quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = quote(p.query, safe="%/?@:!$&'()*+,;=-._~")
    return urlunsplit((scheme, authority, path, query, ""))


def origin(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


def public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if isinstance(ip, ipaddress.IPv6Address):
        transition = ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "::/96")
        if any(ip in ipaddress.ip_network(net) for net in transition):
            return False
    return ip.is_global and not ip.is_multicast


def resolve(host: str, port: int, allow_private: bool) -> list[str]:
    addresses = list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM)))
    if not addresses or (not allow_private and any(not public_ip(a) for a in addresses)):
        raise ValueError("Локальные, служебные и непубличные адреса запрещены")
    return addresses


class PinnedConnection(http.client.HTTPConnection):
    def __init__(self, host, port, addresses, timeout, tls):
        super().__init__(host, port, timeout=timeout)
        self.addresses = addresses
        self.tls = tls

    def connect(self):
        last_error = None
        for address in self.addresses:
            try:
                sock = socket.create_connection((address, self.port), self.timeout)
                if self.tls:
                    try:
                        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)
                    except BaseException:
                        sock.close()
                        raise
                self.sock = sock
                return
            except OSError as exc:
                last_error = exc
        raise last_error or OSError("Нет доступных адресов")


class PrefixReader(io.RawIOBase):
    """Put the measured first byte back in the HTTP response stream."""
    def __init__(self, prefix, stream):
        self.prefix = prefix
        self.stream = stream

    def readable(self):
        return True

    def readinto(self, buffer):
        if not len(buffer):
            return 0
        if self.prefix:
            buffer[0] = self.prefix[0]
            self.prefix = b""
            return 1
        return self.stream.readinto1(buffer)

    def close(self):
        if not self.closed:
            self.stream.close()
        super().close()


def request_once(url, config, limit):
    p = urlsplit(url)
    port = p.port or (443 if p.scheme == "https" else 80)
    start = time.monotonic()
    conn = None
    response = None
    try:
        addresses = resolve(p.hostname, port, config.allow_private)
        conn = PinnedConnection(p.hostname, port, addresses, config.timeout, p.scheme == "https")
        conn.connect()
        days = None
        if p.scheme == "https":
            expiry = conn.sock.getpeercert().get("notAfter")
            if expiry:
                days = int((ssl.cert_time_to_seconds(expiry) - time.time()) // 86400)
        path = p.path + ("?" + p.query if p.query else "")
        conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate",
                                          "Accept": "*/*", "Connection": "close"})
        response = http.client.HTTPResponse(conn.sock, method="GET")
        first = response.fp.read(1)
        ttfb = time.monotonic() - start
        response.fp = io.BufferedReader(PrefixReader(first, response.fp))
        response.begin()
        headers = response.getheaders()
        raw = response.read(limit + 1)
        response.close()
        truncated = len(raw) > limit
        body = raw[:limit]
        encoding = response.getheader("Content-Encoding", "").lower()
        if encoding in ("gzip", "deflate"):
            decoder = zlib.decompressobj(31 if encoding == "gzip" else zlib.MAX_WBITS)
            body = decoder.decompress(body, limit + 1)
            truncated = truncated or len(body) > limit or not decoder.eof
            body = body[:limit]
        return Response(url, response.status, headers, body, time.monotonic()-start,
                        ttfb, certificate_days=days, truncated=truncated, wire_bytes=len(raw))
    except (OSError, ValueError, http.client.HTTPException, zlib.error) as exc:
        return Response(url, elapsed=time.monotonic()-start, error=f"{type(exc).__name__}: {exc}")
    finally:
        if response:
            response.close()
        if conn:
            conn.close()


class HttpClient:
    def __init__(self, config):
        self.config = config
        self.semaphore = asyncio.Semaphore(config.concurrency)
        self.locks = {}
        self.next_request = {}
        self.delays = {}
        self.robots = None

    async def once(self, url, limit):
        site = origin(url)
        lock = self.locks.setdefault(site, asyncio.Lock())
        async with self.semaphore:
            async with lock:
                delay = self.next_request.get(site, 0) - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                self.next_request[site] = time.monotonic() + max(self.config.interval, self.delays.get(site, 0))
            result = await asyncio.to_thread(request_once, url, self.config, limit)
            log.debug("%s: status=%s, time=%.2fs", site, result.status, result.elapsed)
            return result

    async def get(self, url, limit=None, respect_robots=True, scope=None):
        limit = limit or self.config.max_bytes
        try:
            current = normalize(url)
        except ValueError as exc:
            return Response(str(url), error=str(exc))
        visited = []
        started = time.monotonic()
        while True:
            if scope and origin(current) != scope:
                return Response(current, redirects=visited, error="Редирект за пределы разрешённого origin")
            if current in visited:
                return Response(current, redirects=visited, error="Цикл перенаправлений")
            if respect_robots and self.robots and not await self.robots.allowed(current):
                _, robot_result = await self.robots.load(origin(current))
                reason = ("robots.txt недоступен: " + robot_result.error if robot_result.error else
                          f"robots.txt: HTTP {robot_result.status}" if robot_result.status in (401, 403, 429) or robot_result.status >= 500
                          else "Запрещено robots.txt")
                return Response(current, redirects=visited, error=reason)
            for attempt in range(self.config.retries + 1):
                result = await self.once(current, limit)
                if not (result.error or result.status in (502, 503, 504)) or attempt == self.config.retries:
                    break
                if "запрещены" in result.error or "CERTIFICATE_VERIFY_FAILED" in result.error:
                    break
                await asyncio.sleep(min(0.5 * (attempt + 1), 2))
            if result.status not in (301, 302, 303, 307, 308):
                result.redirects = visited
                result.elapsed = time.monotonic() - started
                return result
            location = result.header("location")
            if not location:
                result.redirects = visited
                result.error = "Редирект без Location"
                return result
            visited.append(current)
            if len(visited) > self.config.max_redirects:
                return Response(current, redirects=visited, error="Превышен лимит редиректов")
            try:
                current = normalize(urljoin(current, location))
            except ValueError as exc:
                return Response(current, redirects=visited, error=f"Небезопасный редирект: {exc}")
