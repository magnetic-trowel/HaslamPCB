# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every fetched URL is https:// to a public host (redirects too), downloads are capped, a hash mismatch leaves no
file and no digest, retries are bounded and one host sees one connection at a time. Served from loopback only."""
import hashlib
import http.server
import io
import threading
import urllib.error
import zipfile

import pytest

from haslambench import fetch, manifest


class Server(http.server.ThreadingHTTPServer):
    """path -> [(status, headers, body)], answered in order (the last one repeats)."""
    def __init__(self, routes):
        self.routes, self.hits, self.active, self.most = routes, [], 0, 0
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", 0), Handler)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        s = self.server
        with s.lock:
            s.hits.append(self.path)
            s.active += 1
            s.most = max(s.most, s.active)
            answers = s.routes[self.path]
            status, headers, body = answers.pop(0) if len(answers) > 1 else answers[0]
        threading.Event().wait(0.05)  # (not time.sleep, which tests patch) long enough for a second connection to overlap if one were allowed
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        with s.lock:
            s.active -= 1

    def log_message(self, *a):
        pass


@pytest.fixture
def serve(monkeypatch):
    monkeypatch.setattr(manifest, "TEST_HOSTS", {"127.0.0.1"})
    monkeypatch.setattr(fetch, "_host_locks", {})
    servers = []

    def start(routes):
        s = Server(routes)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        servers.append(s)
        return s
    yield start
    for s in servers:
        s.shutdown()
        s.server_close()


@pytest.mark.parametrize("url", ["file:///etc/hostname", "http://github.com/o/r", "ftp://ftp.example.org/a",
                                 "https://127.0.0.1/a", "https://0x7f.1/a", "https://localhost/a",
                                 "https://169.254.169.254/latest/meta-data", "https://10.0.0.1/a", "https://[::1]/a",
                                 "https://user@192.168.1.1/a", "https://intranet/a"])
def test_only_https_to_public_hosts_is_fetched(tmp_path, url):
    with pytest.raises(manifest.ManifestError, match="not an https:// URL on a public host"):
        fetch._download(url, tmp_path / "a")
    assert not (tmp_path / "a").exists()
    with pytest.raises(manifest.ManifestError):
        manifest.validate(dict(id="b", repo=url, commit="0" * 40, pcb_path="b.kicad_pcb", license="MIT"))
    with pytest.raises(manifest.ManifestError, match=r"file_urls\[kicad_pro\]"):
        manifest.validate(dict(id="b", repo="https://zenodo.org/b.kicad_pcb", archive_sha256="0" * 64,
                               pcb_path="b.kicad_pcb", license="MIT",
                               file_urls={"kicad_pro": {"url": url, "sha256": "0" * 64}}))


def test_file_url_in_a_row_reads_nothing(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("s3cret")
    e = dict(id="b", repo=secret.as_uri(), archive_sha256="0" * 64, pcb_path="b.kicad_pcb", license="MIT")
    (tmp_path / "c").mkdir()
    with pytest.raises(manifest.ManifestError):
        fetch._zip_fetch(e, {"kicad_pcb": "b.kicad_pcb"}, tmp_path / "c")
    assert list((tmp_path / "c").iterdir()) == []


def test_every_redirect_hop_meets_the_rule(tmp_path, serve):
    s = serve({"/a": [(302, {"Location": "https://10.1.2.3/secret"}, b"")],
               "/b": [(302, {"Location": "http://localhost:1/x"}, b"")],
               "/c": [(302, {"Location": "/d"}, b"")], "/d": [(200, {}, b"board")]})
    for p in ("/a", "/b"):
        with pytest.raises(manifest.ManifestError, match="redirect"):
            fetch._download(s.url + p, tmp_path / "x")
        assert not (tmp_path / "x").exists()
    assert fetch._download(s.url + "/c", tmp_path / "x") and (tmp_path / "x").read_bytes() == b"board"


def test_an_oversized_body_is_cut_off(tmp_path, serve, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)
    s = serve({"/big": [(200, {}, b"x" * 5000)], "/ok": [(200, {}, b"x" * 1000)]})
    with pytest.raises(ValueError, match="larger than"):
        fetch._download(s.url + "/big", tmp_path / "big")
    assert not (tmp_path / "big").exists()
    assert fetch._download(s.url + "/ok", tmp_path / "ok")


def test_zip_member_over_the_cap_is_not_read(tmp_path, serve, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("b.kicad_pcb", b"0" * 5000)  # compresses to a few bytes: a zip bomb in miniature
    blob = buf.getvalue()
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)
    s = serve({"/a.zip": [(200, {}, blob)]})
    e = dict(id="b", repo=s.url + "/a.zip", archive_sha256=hashlib.sha256(blob).hexdigest(), pcb_path="b.kicad_pcb")
    with pytest.raises(ValueError, match="larger than"):
        fetch._zip_fetch(e, {"kicad_pcb": "b.kicad_pcb"}, tmp_path)
    assert not (tmp_path / "b.kicad_pcb").exists()


def test_hash_mismatch_deletes_the_file_and_names_no_digest(tmp_path, serve):
    body = b"not what the manifest pinned"
    s = serve({"/a.zip": [(200, {}, body)]})
    e = dict(id="b", repo=s.url + "/a.zip", archive_sha256="ab" * 32, pcb_path="b.kicad_pcb")
    with pytest.raises(ValueError, match="sha256 mismatch") as err:
        fetch._zip_fetch(e, {"kicad_pcb": "b.kicad_pcb"}, tmp_path)
    assert hashlib.sha256(body).hexdigest()[:8] not in str(err.value)
    assert list(tmp_path.iterdir()) == []


def test_retries_are_capped_and_retry_after_is_honoured(tmp_path, serve, monkeypatch):
    slept = []
    monkeypatch.setattr(fetch.time, "sleep", slept.append)
    s = serve({"/busy": [(503, {"Retry-After": "30"}, b"")], "/later": [(429, {"Retry-After": "3600"}, b"")],
               "/flaky": [(429, {"Retry-After": "7"}, b""), (200, {}, b"board")]})
    with pytest.raises(urllib.error.HTTPError):
        fetch._download(s.url + "/busy", tmp_path / "a")
    assert s.hits.count("/busy") == fetch.TRIES == 3 and slept == [30, 30]
    slept.clear()
    with pytest.raises(urllib.error.HTTPError):  # a wait past the budget is not shortened: the file is given up
        fetch._download(s.url + "/later", tmp_path / "a")
    assert s.hits.count("/later") == 1 and slept == []
    assert fetch._download(s.url + "/flaky", tmp_path / "a") and slept == [7]


def test_one_connection_per_host_at_a_time(tmp_path, serve):
    s = serve({f"/{i}": [(200, {}, b"x")] for i in range(6)})
    ts = [threading.Thread(target=fetch._download, args=(f"{s.url}/{i}", tmp_path / str(i))) for i in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(s.hits) == 6 and s.most == 1


@pytest.mark.parametrize("repo,commit", [("https://github.com/o/r", "--upload-pack=touch PWNED;"),
                                         ("https://github.com/o/r", "HEAD"),
                                         ("/tmp/local-repo", "0" * 40), ("file:///tmp/r", "0" * 40),
                                         ("--upload-pack=touch PWNED;", "0" * 40)])
def test_git_fetch_refuses_option_shaped_or_local_arguments(tmp_path, monkeypatch, repo, commit):
    ran = []
    monkeypatch.setattr(fetch.subprocess, "run", lambda *a, **k: ran.append(a))
    with pytest.raises(ValueError):
        fetch._git_fetch(repo, commit, {"kicad_pcb": "b.kicad_pcb"}, tmp_path)
    assert ran == []
