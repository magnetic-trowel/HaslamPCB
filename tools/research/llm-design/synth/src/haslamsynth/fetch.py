# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One gentle HTTP client for every haslamsynth command that fetches (`jlc`, `parts search`, `datasheet`,
`fp-fetch`); FRICTION #28 (obd-solar run: bursts of searches and retry loops against hosts that had said 429).

Rules, in the order a request meets them:

0. Only `https://` URLs to a public host (url_problem); redirects are followed here, not by urllib, so every hop
   meets this rule, the dead-host list and the throttle (at most MAX_HOPS). A body over MAX_BYTES is not read.
1. Cache: every successful response is stored under `~/.cache/haslamsynth/http/` (`HASLAMSYNTH_CACHE`
   moves the root), keyed by sha256(method, URL, body). A hit is returned without touching the network,
   unless it is older than the caller's `max_age` (seconds; None = keep for ever).
2. Refusals are remembered too (`<key>.fail.json`, kept FAIL_TTL seconds): a host that answered 403/404 or
   timed out is not asked the same thing again by the next command; `refresh=True` asks anyway. A `Retry-After`
   above MAX_WAIT is remembered for as long as it asks.
   Within one process, a host that timed out, refused the connection or asked for a long wait is not contacted
   again at all.
3. Throttle: at least MIN_INTERVAL seconds between requests to one host, across processes (a stamp file per
   host under the cache root, read and rewritten under a file lock).
4. Retries: at most TRIES attempts in all, only for 429/500/502/503/504 and dropped connections; the wait is
   the server's `Retry-After` (seconds or HTTP date) or 2, 4 s; a `Retry-After` above MAX_WAIT ends the
   attempt instead of sleeping. 403/404/other statuses and timeouts are not retried.

The User-Agent names the tool, no personal data. Failures raise FetchError with the URL, the status and why.
"""
from __future__ import annotations

import email.utils
import fcntl
import hashlib
import ipaddress
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .quote import one_line

USER_AGENT = f"Mozilla/5.0 (compatible; haslamsynth/{__version__}; KiCad design tool)"
MIN_INTERVAL = 1.0
TRIES = 3
MAX_WAIT = 120.0
FAIL_TTL = 6 * 3600
RETRY_STATUS = {429, 500, 502, 503, 504}
REDIRECT_STATUS = {301, 302, 303, 307, 308}
MAX_HOPS = 5
MAX_BYTES = 50 << 20  # one response: datasheet PDFs (the largest reference manuals stay below), API JSON
ALLOW_HOSTS = set()  # loopback hosts the tests serve from (over http too); nothing else adds to it


def cache_root():
    return Path(os.environ.get("HASLAMSYNTH_CACHE") or Path.home() / ".cache" / "haslamsynth")


def url_problem(url):
    """Why url may not be fetched, or None: it must be https:// to a public host name or a global IP literal.

    Only the literal host is checked: a public name that resolves to a private address (DNS rebinding) is out of
    scope. The same rule as haslambench.manifest.check_url; the two packages install apart, so each has it."""
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").rstrip(".")
    if host in ALLOW_HOSTS:
        return None
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        try:  # 127.1, 0x7f.1 and 2130706433 reach an IPv4 address too
            ip = ipaddress.ip_address(socket.inet_aton(host))
        except OSError:
            ip = None
    public = ip.is_global and not ip.is_multicast if ip else "." in host and not host.endswith(".localhost")
    return None if u.scheme == "https" and public else "only https:// URLs to a public host are fetched"


class FetchError(RuntimeError):
    """ttl: seconds the failure is remembered for this URL (None: not remembered)."""
    def __init__(self, url, status=None, reason="", cached=False, ttl=None):
        self.url, self.status, self.reason, self.cached, self.ttl = url, status, reason, cached, ttl
        s = f"HTTP {status}" if status else "no response"
        super().__init__(f"{url}: {s} ({reason})" + (" [remembered from an earlier try; --refresh asks again]"
                                                      if cached else ""))


@dataclass
class Response:
    url: str
    status: int
    headers: dict
    body: bytes
    from_cache: bool = False
    fetched_at: float = field(default_factory=time.time)

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    @property
    def content_type(self):
        return (self.headers.get("content-type") or "").split(";")[0].strip().lower()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None  # a 3xx comes back as an HTTPError; Client.request follows it


_opener = urllib.request.build_opener(_NoRedirect)


def _urllib_transport(method, url, headers, body, timeout):
    """(status, headers, body) of one exchange, redirects not followed; raises urllib/socket errors and FetchError
    for a body over MAX_BYTES. Tests replace Client.transport."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with _opener.open(req, timeout=timeout) as r:
            status, rh, data = r.status, r.headers, r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        status, rh, data = e.code, e.headers or {}, e.read(MAX_BYTES + 1) or b""
    if len(data) > MAX_BYTES:
        raise FetchError(url, status, f"body larger than {MAX_BYTES >> 20} MiB; not read further")
    return status, {k.lower(): v for k, v in rh.items()}, data


def retry_after(value, now=None):
    """Seconds to wait from a Retry-After header (delta-seconds or HTTP date); None if absent or unreadable."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        t = email.utils.parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError):
        return None
    return max(0.0, t - (time.time() if now is None else now))


class Client:
    def __init__(self, root=None, min_interval=MIN_INTERVAL, tries=TRIES, timeout=30, sleep=time.sleep,
                 clock=time.time, log=None):
        self.root = Path(root) if root else cache_root()
        self.dir = self.root / "http"
        self.min_interval, self.tries, self.timeout = min_interval, tries, timeout
        self.sleep, self.clock = sleep, clock
        self.log = log or (lambda msg: None)
        self.transport = _urllib_transport
        self.dead_hosts = {}          # host -> reason, this process only
        self.requests = 0             # network requests actually sent

    # -- cache ---------------------------------------------------------------------------------------
    def key(self, method, url, body=None):
        h = hashlib.sha256(f"{method} {url}\n".encode() + (body or b"")).hexdigest()
        return h[:2], h

    def _paths(self, method, url, body):
        sub, h = self.key(method, url, body)
        d = self.dir / sub
        return d / f"{h}.body", d / f"{h}.json", d / f"{h}.fail.json"

    def cached(self, method, url, body=None, max_age=None):
        bp, mp, _ = self._paths(method, url, body)
        if not (bp.exists() and mp.exists()):
            return None
        meta = json.loads(mp.read_text())
        if max_age is not None and self.clock() - meta.get("fetched_at", 0) > max_age:
            return None
        return Response(url, meta["status"], meta.get("headers", {}), bp.read_bytes(), True, meta.get("fetched_at", 0))

    def _store(self, method, url, body, resp):
        bp, mp, fp = self._paths(method, url, body)
        bp.parent.mkdir(parents=True, exist_ok=True)
        bp.write_bytes(resp.body)
        keep = {k: v for k, v in resp.headers.items() if k in ("content-type", "content-disposition", "last-modified")}
        mp.write_text(json.dumps(dict(url=url, method=method, status=resp.status, headers=keep,
                                      fetched_at=resp.fetched_at), indent=1))
        fp.unlink(missing_ok=True)

    def forget(self, method, url, body=None):
        """Drop a cached answer (e.g. a 200 whose body says the call failed)."""
        for p in self._paths(method, url, body):
            p.unlink(missing_ok=True)

    def _remember_failure(self, method, url, body, err):
        _, _, fp = self._paths(method, url, body)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(dict(url=url, status=err.status, reason=err.reason, at=self.clock(), ttl=err.ttl)))

    def _remembered_failure(self, method, url, body):
        _, _, fp = self._paths(method, url, body)
        if not fp.exists():
            return None
        f = json.loads(fp.read_text())
        if self.clock() - f.get("at", 0) > (f.get("ttl") or FAIL_TTL):
            return None
        return FetchError(url, f.get("status"), f.get("reason", ""), cached=True)

    # -- throttle ------------------------------------------------------------------------------------
    def _throttle(self, host):
        stamp = self.root / "throttle" / host
        stamp.parent.mkdir(parents=True, exist_ok=True)
        with open(stamp, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)  # held through the wait: another process reads the stamp only after ours
            f.seek(0)
            try:
                last = float(f.read() or 0)
            except ValueError:
                last = 0.0
            wait = last + self.min_interval - self.clock()
            if wait > 0:
                self.sleep(wait)
            f.seek(0)
            f.truncate()
            f.write(repr(self.clock()))

    # -- requests ------------------------------------------------------------------------------------
    def request(self, method, url, body=None, headers=None, max_age=None, cache=True, refresh=False, timeout=None):
        problem = url_problem(url)
        if problem:
            raise FetchError(url, None, problem)
        if cache and not refresh:
            hit = self.cached(method, url, body, max_age)
            if hit is not None:
                return hit
            prev = self._remembered_failure(method, url, body)
            if prev is not None:
                raise prev
        hdrs = {"User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})}
        try:
            cur, m, b = url, method, body
            for _ in range(MAX_HOPS + 1):
                status, rh, data = self._send(m, cur, hdrs, b, timeout or self.timeout)
                if status not in REDIRECT_STATUS:
                    break
                nxt = urllib.parse.urljoin(cur, rh.get("location") or "")
                problem = url_problem(nxt) if nxt != cur else "redirect without a new Location"
                if problem:
                    raise FetchError(url, status, f"redirected to {nxt}: {problem}")
                if status not in (307, 308):
                    m, b = "GET", None  # as browsers and urllib do
                cur = nxt
            else:
                raise FetchError(url, status, f"more than {MAX_HOPS} redirects")
        except FetchError as err:
            if cache and err.ttl:
                self._remember_failure(method, url, body, err)
            raise
        resp = Response(url, status, rh, data, False, self.clock())
        if cache:
            self._store(method, url, body, resp)
        return resp

    def _send(self, method, url, hdrs, body, timeout):
        """(status, headers, body) of a 2xx or redirect answer to one URL, with the dead-host list, throttle and
        retries; else FetchError."""
        host = urllib.parse.urlsplit(url).hostname.lower()
        if host in self.dead_hosts:
            raise FetchError(url, None, f"{host} already failed in this run: {self.dead_hosts[host]}; not asked again")
        err = None
        for attempt in range(self.tries):
            self._throttle(host)
            self.requests += 1
            self.log(f"  GET {url}" if method == "GET" else f"  {method} {url}")
            try:
                status, rh, data = self.transport(method, url, hdrs, body, timeout)
            except (socket.timeout, TimeoutError) as e:
                err = FetchError(url, None, f"timed out after {timeout:g} s ({e}); a stalled host is not retried",
                                 ttl=FAIL_TTL)
                self.dead_hosts[host] = "timed out"
                break
            except (urllib.error.URLError, ConnectionError, OSError) as e:
                reason = getattr(e, "reason", e)
                if isinstance(reason, (socket.timeout, TimeoutError)):
                    err = FetchError(url, None, f"timed out ({reason}); a stalled host is not retried", ttl=FAIL_TTL)
                    self.dead_hosts[host] = "timed out"
                    break
                err = FetchError(url, None, f"connection failed: {reason}")
                if isinstance(reason, (ConnectionRefusedError, socket.gaierror)):
                    self.dead_hosts[host] = str(reason)
                    break
                wait = 2.0 * 2 ** attempt
            else:
                if 200 <= status < 300 or status in REDIRECT_STATUS:
                    return status, rh, data
                err = FetchError(url, status, _status_reason(status, rh, data),
                                 ttl=FAIL_TTL if status in (403, 404, 410, 451) else None)
                if status not in RETRY_STATUS:
                    break
                ra = retry_after(rh.get("retry-after"), self.clock())
                if ra is not None and ra > MAX_WAIT:
                    err = FetchError(url, status, f"server asks to wait {ra:.0f} s (> {MAX_WAIT:.0f} s); try later",
                                     ttl=ra)
                    self.dead_hosts[host] = f"asked to wait {ra:.0f} s"
                    break
                wait = max(ra or 0.0, 2.0 * 2 ** attempt)
            if attempt + 1 < self.tries:
                self.log(f"  {err}; waiting {wait:.0f} s (try {attempt + 2} of {self.tries})")
                self.sleep(wait)
        raise err

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    @staticmethod
    def json_body(payload):
        return json.dumps(payload, sort_keys=True).encode()

    def post_json(self, url, payload, headers=None, **kw):
        body = self.json_body(payload)
        return self.request("POST", url, body=body,
                            headers={"Content-Type": "application/json", "Accept": "application/json",
                                     **(headers or {})}, **kw)


def _status_reason(status, headers, data):
    if status == 403:
        return "forbidden: this host refuses this client (seen for LCSC datasheet URLs from cloud hosts)"
    if status == 404:
        return "not found"
    if status == 429:
        return "rate limited"
    return one_line(data[:120].decode("utf-8", "replace"), 120) or "error"     # the server's words, on our line


_default = None


def client(log=None):
    """The process-wide client (one throttle and dead-host list per process)."""
    global _default
    if _default is None:
        _default = Client(log=log)
    elif log is not None:
        _default.log = log
    return _default
