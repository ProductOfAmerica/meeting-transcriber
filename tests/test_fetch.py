"""Downloads continue where an interrupted attempt stopped."""
import hashlib
import http.server
import threading

import pytest

from backend import fetch, models

BODY = bytes(range(256)) * 4096          # 1 MiB
SHA = hashlib.sha256(BODY).hexdigest()


@pytest.fixture
def server():
    """A local server for BODY that honours Range unless told not to."""
    seen = {"ranges": [], "honour_range": True}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rng = self.headers.get("Range")
            seen["ranges"].append(rng)
            start = 0
            if rng and seen["honour_range"]:
                start = int(rng.removeprefix("bytes=").rstrip("-"))
                if start >= len(BODY):
                    self.send_response(416)
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range",
                                 f"bytes {start}-{len(BODY) - 1}/{len(BODY)}")
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(len(BODY) - start))
            self.end_headers()
            self.wfile.write(BODY[start:])

        def log_message(self, *_a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{httpd.server_port}/model.bin"
    yield seen
    httpd.shutdown()


def test_a_fresh_download_is_verified_and_moved_into_place(server, tmp_path):
    dest = tmp_path / "model.bin"
    fetch.download(server["url"], dest, SHA)
    assert dest.read_bytes() == BODY
    assert server["ranges"] == [None]
    assert not (tmp_path / "model.bin.part").exists()


def test_a_partial_download_continues_from_its_last_byte(server, tmp_path):
    (tmp_path / "model.bin.part").write_bytes(BODY[:300000])
    pct = []
    fetch.download(server["url"], tmp_path / "model.bin", SHA, pct.append)
    assert (tmp_path / "model.bin").read_bytes() == BODY
    assert server["ranges"] == ["bytes=300000-"]
    assert pct[-1] == 100.0 and pct[0] > 300000 * 100 / len(BODY)


def test_a_server_that_ignores_range_restarts_the_file(server, tmp_path):
    server["honour_range"] = False
    (tmp_path / "model.bin.part").write_bytes(BODY[:300000])
    fetch.download(server["url"], tmp_path / "model.bin", SHA)
    assert (tmp_path / "model.bin").read_bytes() == BODY


def test_a_whole_part_file_is_verified_without_downloading(server, tmp_path):
    (tmp_path / "model.bin.part").write_bytes(BODY)
    fetch.download(server["url"], tmp_path / "model.bin", SHA)
    assert (tmp_path / "model.bin").read_bytes() == BODY
    assert server["ranges"] == [f"bytes={len(BODY)}-"]


def test_kept_bytes_that_fail_verification_are_downloaded_again(server,
                                                                  tmp_path):
    (tmp_path / "model.bin.part").write_bytes(b"x" * 300000)  # another file's
    fetch.download(server["url"], tmp_path / "model.bin", SHA)
    assert (tmp_path / "model.bin").read_bytes() == BODY
    assert server["ranges"] == ["bytes=300000-", None]


def test_a_part_longer_than_the_file_is_downloaded_again(server, tmp_path):
    (tmp_path / "model.bin.part").write_bytes(BODY + b"extra")
    fetch.download(server["url"], tmp_path / "model.bin", SHA)
    assert (tmp_path / "model.bin").read_bytes() == BODY


def test_a_fresh_download_that_fails_verification_is_reported(server,
                                                              tmp_path):
    with pytest.raises(RuntimeError, match="integrity"):
        fetch.download(server["url"], tmp_path / "model.bin", "0" * 64)
    assert server["ranges"] == [None]
    assert not (tmp_path / "model.bin.part").exists()


def test_a_retried_model_fetch_keeps_the_files_it_finished(tmp_path,
                                                          monkeypatch):
    spec = models.ModelSpec(name="m", repo="r/m", revision="0" * 40,
                            files=(("a", "1" * 64), ("b", "2" * 64)), size=2)
    calls = []

    def download(url, dest, sha, on_pct=None, cancelled=None):
        calls.append(dest.name)
        if dest.name == "b" and calls.count("b") == 1:
            raise OSError("connection reset")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"ok")
    monkeypatch.setattr(models._fetch, "download", download)
    with pytest.raises(OSError):
        models.fetch(tmp_path, [spec])
    models.fetch(tmp_path, [spec])
    assert calls == ["a", "b", "b"]
    assert sorted(p.name for p in spec.dir(tmp_path).iterdir()) == ["a", "b"]
