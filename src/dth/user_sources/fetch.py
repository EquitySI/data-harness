"""One answer from an address that a person or an agent gave.

SRC-1   only http and https to public addresses. Every request looks the name up, checks every address it has, and connects to one of those it checked: a
        redirect, or a name that means something else a moment later, gets no further than the first request.
SRC-2   limits on size, time and redirects. What is over a limit is an error, never a shorter answer.
SRC-6   a key is read from the environment when it is needed, goes to the host it is meant for and to no other, and is in no text that dth shows or keeps.
And robots.txt: read once per host and command, obeyed without an exception, its crawl delay kept.

No proxy, no cookies, no login. Standard library only, but for the certificates.
"""

from __future__ import annotations

import http.client
import io
import json
import os
import re
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from ipaddress import IPv6Address, ip_address, ip_network
from pathlib import Path
from typing import Mapping, Protocol
from urllib.parse import quote, quote_plus, urljoin, urlsplit

from .. import __version__, env
from . import robots
from .text import SourceError, plain, quoted

MB = 1_000_000
BLOCK = 1 << 16
AGENT = f"{robots.NAME}/{__version__} (open-data client)"
REDIRECTS = (301, 302, 303, 307, 308)
KEY_PREFIX = "DTH_KEY_"           # as in daemon.py; only a variable that was made for dth can be sent to a source
KEY_LENGTH = 8


@dataclass(frozen=True)
class Limits:
    size: int = 100 * MB          # bytes that are downloaded
    unpacked: int = 300 * MB      # bytes after ZIP or GZIP, and of the text in a table
    seconds: float = 300          # everything until the last byte, with waiting for a crawl delay
    redirects: int = 5
    rows: int = 5_000_000
    columns: int = 1_000


class Refused(SourceError):
    """dth does not go there, or does not take that much."""


class Meter:
    """Counts what was taken; more than the limit in total is refused."""

    def __init__(self, limit: int, what: str):
        self.limit, self.left, self.what = limit, limit, what

    def take(self, n: int) -> None:
        if n > self.left:
            raise Refused(f"the source has more than {self.limit:,} {self.what}, the limit of dth: nothing was stored")
        self.left -= n


# ------------------------------------------------------------------------------------------------ addresses (SRC-1)
NAT64 = ip_network("64:ff9b::/96")
CLOUD_HOST = ip_address("168.63.129.16")      # Azure answers virtual machines there; it looks like a public address


def is_public(address: str) -> bool:
    """Can anybody on the internet have this address? An IPv6 address that carries an IPv4 one is judged by that one."""
    try:
        ip = ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, IPv6Address):
        if ip.scope_id or ip.is_site_local or ip.teredo:
            return False
        inner = ip.ipv4_mapped or ip.sixtofour or (ip_address(int(ip) & 0xFFFFFFFF) if ip in NAT64 else None)
        if inner is not None:
            return is_public(str(inner))
    odd = ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified or ip == CLOUD_HOST
    return ip.is_global and not odd


@dataclass(frozen=True)
class Address:
    scheme: str
    host: str
    port: int
    target: str                   # path and query, as they are sent

    @property
    def origin(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{self.scheme}://{host}" + ("" if self.port == PORTS[self.scheme] else f":{self.port}")

    @property
    def url(self) -> str:
        return self.origin + self.target


PORTS = {"http": 80, "https": 443}


def parse(url: str) -> Address:
    if not url or len(url) > 8000 or any(c <= " " or c in "\\\x7f" for c in url):
        raise Refused("an address has no spaces, line breaks or backslashes, and at most 8,000 characters")
    try:
        parts = urlsplit(url)
        scheme, port = parts.scheme.lower(), parts.port
        host = (parts.hostname or "").rstrip(".")
        host = host if ":" in host else host.encode("idna").decode("ascii").lower()
    except ValueError:                                                     # UnicodeError is one too
        raise Refused(f"{quoted(url.partition('?')[0])} is not a valid address") from None
    if scheme not in PORTS:
        raise Refused("only http:// and https:// addresses are read")
    if "@" in parts.netloc:
        raise Refused("the address holds a user name or a password: dth takes no login")
    if not host or port == 0 or (":" not in host and not re.fullmatch(r"[a-z0-9_.-]+", host)):
        raise Refused(f"{quoted(url.partition('?')[0])} is not a valid address")
    target = quote(parts.path or "/", safe="/%:@!$&'()*+,;=~-._[]|") + (f"?{quote(parts.query, safe='/%:@!$&()*+,;=~-._?[]{}|')}" if parts.query else "")
    return Address(scheme, host, port or PORTS[scheme], target)


def test_hosts() -> frozenset[str]:
    """`ip:port` pairs of the servers of a test, which are not public. No command line option offers this."""
    return frozenset(p.strip() for p in env.get("TEST_SOURCE_HOSTS").split(",") if p.strip())


# ------------------------------------------------------------------------------------------------- keys (SRC-6)
@dataclass(frozen=True)
class Key:
    """The key of a source: the name of its variable is known to everybody, its value only here."""

    name: str
    value: str = field(repr=False)
    header: str = ""              # sent as this header, or ...
    param: str = ""               # ... as this parameter of the address

    @property
    def forms(self) -> tuple[str, ...]:
        """How the value can stand in a text, the longest first."""
        v = self.value
        found = {v, quote(v, safe=""), quote_plus(v), quote(v), quote(v, safe="").lower(), json.dumps(v)[1:-1], json.dumps(v, ensure_ascii=False)[1:-1]}
        return tuple(sorted(found, key=len, reverse=True))

    def within(self, text: str) -> bool:
        return any(form in text for form in self.forms)

    def redact(self, text: str) -> str:
        for form in self.forms:
            text = text.replace(form, "***")
        return text


def read_key(name: str, header: str, param: str) -> Key:
    """The key in the variable `name`. A `name` without the prefix is not repeated: a person may have typed the key itself."""
    if not re.fullmatch(KEY_PREFIX + r"[A-Za-z0-9_]{1,60}", name):
        raise Refused(f"--key-env takes the NAME of an environment variable that begins with {KEY_PREFIX}, never the key itself")
    value = os.environ.get(name, "").strip()
    if not value:
        raise Refused(f"the variable {name} is not set in this shell: it has to hold the key of the source")
    if bool(header) == bool(param):
        raise Refused("say where the key goes: --key-header NAME or --key-param NAME")
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,60}", header or param):
        raise Refused("the name of a header or parameter has only letters, digits, _ . and -")
    if header.lower() in ("host", "connection", "content-length", "transfer-encoding", "accept-encoding", "user-agent", "cookie"):
        raise Refused(f"the key cannot go into the header {header}")
    if len(value) < KEY_LENGTH or not value.isascii() or not value.isprintable():
        raise Refused(f"the value of {name} is not a key: it needs at least {KEY_LENGTH} characters that can be printed")
    return Key(name, value, header, param)


# ------------------------------------------------------------------------------------------------- the network
class Reply(Protocol):
    status: int
    headers: Mapping[str, str]    # names in lower case

    def read(self, n: int) -> bytes: ...            # b"" at the end; raises when the connection was cut
    def close(self) -> None: ...


class Net(Protocol):
    def lookup(self, host: str, port: int) -> list[str]: ...
    def get(self, ip: str, address: Address, headers: dict[str, str], seconds: float) -> Reply: ...
    def now(self) -> float: ...
    def wait(self, seconds: float) -> None: ...
    def last_request(self, origin: str) -> tuple[float, float]: ...                 # how many seconds ago, and the delay it asked for
    def note_request(self, origin: str, delay: float) -> None: ...


@dataclass(frozen=True)
class Answer:
    body: bytes
    media_type: str
    file_name: str                # of the address that answered in the end
    link: str                     # the header that can name a licence


class Visit:
    """The requests of one command. They share the time, and robots.txt is read once per host."""

    def __init__(self, net: Net | None = None, limits: Limits = Limits(), allowed: frozenset[str] | None = None):
        self.net, self.limits = net or RealNet(), limits
        self.allowed = test_hosts() if allowed is None else allowed
        self.until = self.net.now() + limits.seconds
        self.rules: dict[str, robots.Rules] = {}

    def fetch(self, url: str, key: Key | None = None) -> Answer:
        try:
            return self._fetch(parse(url), key)
        except SourceError as e:
            if key and key.within(str(e)):
                raise type(e)(key.redact(str(e))) from None
            raise

    def _fetch(self, address: Address, key: Key | None) -> Answer:
        origin = address.origin
        for _ in range(self.limits.redirects + 1):
            self._obey(address)
            reply = self._request(address, key if address.origin == origin else None)
            try:
                if reply.status not in REDIRECTS:
                    _explain(reply, address)
                    kind = reply.headers.get("content-type", "").partition(";")[0].strip().lower()
                    return Answer(self._body(reply, address), kind, address.target.partition("?")[0].rpartition("/")[2], reply.headers.get("link", ""))
                address = _next(address, reply)
            finally:
                reply.close()
        raise Refused(f"the address leads through more than {self.limits.redirects} redirects")

    # --- robots.txt
    def _obey(self, address: Address) -> None:
        if address.origin not in self.rules:
            self.rules[address.origin] = self._read_rules(address)
        rule = self.rules[address.origin].forbids(address.target)
        if rule:
            raise Refused(f"the robots.txt of {address.host} forbids this address to programs ({quoted(rule)}): dth does not read it")

    def _read_rules(self, address: Address) -> robots.Rules:
        at = Address(address.scheme, address.host, address.port, "/robots.txt")
        later = f"the robots.txt of {address.host} could not be read, so dth does not know whether it may read this address"
        for _ in range(self.limits.redirects + 1):
            try:
                reply = self._request(at, None)
            except Refused:
                raise
            except SourceError as e:
                raise Refused(f"{later}: {e}. Try again later") from None
            try:
                if reply.status in REDIRECTS:
                    at = _next(at, reply)
                    continue
                if 400 <= reply.status < 500:
                    return robots.Rules()
                if not 200 <= reply.status < 300:
                    raise Refused(f"{later}: it answered with the error {reply.status}. Try again later")
                text = b""
                while len(text) < robots.READ and (block := self._read(reply, at, BLOCK)):
                    text += block
                rules = robots.parse(text[:robots.READ].decode("utf-8", "replace"))
                self.net.note_request(address.origin, rules.delay)
                return rules
            finally:
                reply.close()
        raise Refused(f"{later}: it leads through more than {self.limits.redirects} redirects")

    # --- one request
    def _seconds(self) -> float:
        left = self.until - self.net.now()
        if left <= 0:
            raise Refused(f"the source needed more than {self.limits.seconds:g} seconds, the limit of dth: nothing was stored")
        return left

    def _request(self, address: Address, key: Key | None) -> Reply:
        self._keep_the_delay(address)
        self._seconds()
        try:
            found = self.net.lookup(address.host, address.port)
        except OSError:
            raise SourceError(f"the name {address.host} was not found") from None
        for ip in found:
            if not is_public(ip) and f"{ip}:{address.port}" not in self.allowed:
                raise Refused(f"{address.host} is not a public address: dth reads only what is on the internet")
        headers = {"User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "identity", "Connection": "close"}
        if key and key.header:
            headers[key.header] = key.value
        if key and key.param and not re.search(rf"[?&]{re.escape(key.param)}=", address.target):
            address = Address(address.scheme, address.host, address.port,
                              address.target + ("&" if "?" in address.target else "?") + f"{key.param}={quote(key.value, safe='')}")
        problem = "it has no address"
        for ip in found[:3]:
            try:
                return self.net.get(ip, address, headers, self._seconds())
            except (OSError, http.client.HTTPException) as e:
                problem = _problem(e)
        self._seconds()
        raise SourceError(f"{address.host} did not answer: {problem}")

    def _keep_the_delay(self, address: Address) -> None:
        ago, delay = self.net.last_request(address.origin)
        if ago < delay:
            if delay - ago > self._seconds():
                raise Refused(f"{address.host} asks programs to wait {delay:g} seconds between two requests, longer than dth takes: try again later")
            self.net.wait(delay - ago)
        if delay:
            self.net.note_request(address.origin, delay)

    def _read(self, reply: Reply, address: Address, n: int) -> bytes:
        self._seconds()
        try:
            return reply.read(n)
        except (OSError, http.client.HTTPException) as e:
            self._seconds()
            raise SourceError(f"the connection to {address.host} was cut before the end ({_problem(e)}): nothing was stored") from None

    def _body(self, reply: Reply, address: Address) -> bytes:
        meter, declared = Meter(self.limits.size, "bytes"), reply.headers.get("content-length", "")
        if declared.isascii() and declared.isdigit() and "transfer-encoding" not in reply.headers:
            Meter(self.limits.size, "bytes").take(int(declared[:20]))
        blocks = []
        while block := self._read(reply, address, min(BLOCK, meter.left + 1)):
            meter.take(len(block))
            blocks.append(block)
        body = b"".join(blocks)
        packed = reply.headers.get("content-encoding", "").strip().lower()
        if packed in ("", "identity"):
            return body
        if packed not in ("gzip", "x-gzip"):
            raise SourceError(f"{address.host} packs its answer in a way that dth did not ask for ({quoted(packed)})")
        from .formats import gunzip

        return gunzip(body, Meter(self.limits.unpacked, "bytes when unpacked"))


def _next(address: Address, reply: Reply) -> Address:
    new = parse(urljoin(address.url, reply.headers.get("location", "").strip()) if reply.headers.get("location") else "")
    if address.scheme == "https" and new.scheme == "http":
        raise Refused(f"{address.host} leads from https to http: dth does not follow")
    return new


def _explain(reply: Reply, address: Address) -> None:
    status = reply.status
    if status == 200:
        return
    if status in (401, 402, 403, 407, 451):
        raise Refused(f"{address.host} does not give this to everybody (HTTP {status}): dth gets round no login, payment or captcha. A key of your own goes in with --key-env")
    if status in (404, 410):
        raise SourceError(f"{address.host} has nothing at this address (HTTP {status})")
    if status == 429 or status >= 500:
        raise SourceError(f"{address.host} is busy or broken (HTTP {status}): try again later")
    raise SourceError(f"{address.host} answered with HTTP {status}, not with data")


def _problem(e: Exception) -> str:
    if isinstance(e, TimeoutError):
        return "it took too long"
    if isinstance(e, ssl.SSLCertVerificationError):
        return "its certificate is not valid"
    return plain(getattr(e, "strerror", None) or type(e).__name__, 60)


# --------------------------------------------------------------------------------------------- the real network
class _Timed(io.RawIOBase):
    """Reads a socket until a moment, however slowly the other side sends."""

    def __init__(self, sock: socket.socket, until: float):
        self.sock, self.until = sock, until

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        left = self.until - time.monotonic()
        if left <= 0:
            raise TimeoutError
        self.sock.settimeout(left)
        return self.sock.recv_into(buffer)

    def makefile(self, mode: str) -> io.BufferedReader:                     # what http.client.HTTPResponse asks a socket for
        return io.BufferedReader(self, BLOCK)


class RealReply:
    def __init__(self, sock: socket.socket, until: float, secure: bool):
        self.sock = sock
        self.response = http.client.HTTPResponse(_Timed(sock, until), method="GET")
        self.response.begin()
        self.status = self.response.status
        self.headers = {k.lower(): v for k, v in self.response.getheaders()}
        self.left = self.response.length
        # without a length, a plain connection that is cut looks like the end; TLS says when it is the end
        self.open_end = self.left is None and not self.response.chunked and not secure

    def read(self, n: int) -> bytes:
        block = self.response.read(n)
        if self.left is not None:
            self.left -= len(block)
            if not block and self.left > 0:
                raise http.client.IncompleteRead(b"", self.left)
        if not block and self.open_end:
            raise http.client.HTTPException("the server does not say where its answer ends")
        return block

    def close(self) -> None:
        self.response.close()
        self.sock.close()


class RealNet:
    """The internet. Connects to the address that was checked, never to a name."""

    def __init__(self, notes: Path | None = None):
        from ..paths import CACHE_DIR

        self.notes = notes or CACHE_DIR / "crawl_delay.json"               # when which host was asked last, only for hosts that want a delay
        self.guard = threading.Lock()

    def lookup(self, host: str, port: int) -> list[str]:
        return list(dict.fromkeys(str(found[4][0]) for found in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))

    def get(self, ip: str, address: Address, headers: dict[str, str], seconds: float) -> RealReply:
        until = time.monotonic() + seconds
        sock = socket.create_connection((ip, address.port), timeout=min(seconds, 30))
        try:
            sock.settimeout(seconds)
            if address.scheme == "https":
                sock = _certificates().wrap_socket(sock, server_hostname=address.host, suppress_ragged_eofs=False)
            lines = [f"GET {address.target} HTTP/1.1", f"Host: {address.origin.partition('://')[2]}", *(f"{k}: {v}" for k, v in headers.items())]
            sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
            return RealReply(sock, until, address.scheme == "https")
        except BaseException:
            sock.close()
            raise

    def now(self) -> float:
        return time.monotonic()

    def wait(self, seconds: float) -> None:
        time.sleep(seconds)

    def _noted(self) -> dict:
        try:
            return json.loads(self.notes.read_text())
        except (OSError, ValueError):
            return {}

    def last_request(self, origin: str) -> tuple[float, float]:
        last, delay = self._noted().get(origin, (0, 0))
        return max(0.0, time.time() - last), delay

    def note_request(self, origin: str, delay: float) -> None:
        with self.guard:
            noted = {k: v for k, v in self._noted().items() if k != origin and time.time() - v[0] < v[1]}
            if delay:
                noted[origin] = (time.time(), delay)
            elif not self.notes.exists():
                return
            try:
                self.notes.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.notes.with_name(f"{self.notes.name}.{os.getpid()}")
                tmp.write_text(json.dumps(noted))
                tmp.replace(self.notes)
            except OSError:
                pass


def _certificates() -> ssl.SSLContext:
    import certifi

    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    return context
