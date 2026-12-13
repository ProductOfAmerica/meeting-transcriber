"""Pinned, sha256-verified downloads. Import-safe."""
from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
from pathlib import Path

from .procs import Cancelled


def verify_sha256(path: Path, want: str) -> None:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    got = h.hexdigest()
    if got != want:
        raise RuntimeError(
            "Download integrity check FAILED for " + Path(path).name + ".\n"
            "expected sha256 " + want + "\n"
            "got      sha256 " + got + "\n"
            "The pinned download was moved, corrupted, or tampered with. "
            "Not proceeding.")


def download(url, dest, want_sha, on_pct=None, cancelled=None) -> None:
    """Download url to dest through dest.part, continuing a dest.part an
    interrupted attempt left; verify sha256 before the file appears at dest.
    cancelled() -> bool is polled between chunks."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    have = tmp.stat().st_size if tmp.is_file() else 0
    headers = {"User-Agent": "Transcribe-setup"}
    if have:
        headers["Range"] = f"bytes={have}-"
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                   timeout=60)
    except urllib.error.HTTPError as exc:
        if not (have and exc.code == 416):
            raise
        r = None            # nothing after the bytes we have: verify them
    if r is not None:
        with r:
            # A server that ignores Range sends the whole file (200).
            resumed = r.status == 206
            done = have if resumed else 0
            total = done + int(r.headers.get("Content-Length") or 0)
            with open(tmp, "ab" if resumed else "wb") as f:
                while True:
                    if cancelled is not None and cancelled():
                        raise Cancelled()
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if total and on_pct:
                        on_pct(done * 100.0 / total)
    try:
        verify_sha256(tmp, want_sha)
    except RuntimeError:
        tmp.unlink()        # never continue from bytes that don't verify
        if not have:
            raise
        # The bytes kept may be another pin's, or past the file's end: start
        # over once, and report only a fresh download that fails.
        return download(url, dest, want_sha, on_pct, cancelled)
    tmp.replace(dest)
