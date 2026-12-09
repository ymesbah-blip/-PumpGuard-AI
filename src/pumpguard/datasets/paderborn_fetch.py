"""Download Paderborn KAt archives from the Zenodo mirror, on any operating system.

Python counterpart of ``scripts/paderborn/fetch_real3.ps1`` (Windows only). It
downloads each ``<bearing>.rar`` of a task, resumes partial downloads, and keeps a
file only when its size and MD5 equal the pinned :data:`ZENODO_MANIFEST` values.
It also records the SHA-256 of each verified archive (PR #12 review, follow-up F1),
so later checks can use a strong hash.

It does **not** extract the RAR archives: the Python standard library cannot read
RAR, and extraction safety (follow-up F2) is a separate work item. Extract with
``tar -xf`` (Windows 10/11, bsdtar), 7-Zip or ``unrar``, then run
``pumpguard paderborn verify``.

Data licence: CC BY-NC 4.0 (Lessmeier et al., 2016), whatever the mirror's label
says. Nothing downloaded here belongs in Git.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, BinaryIO

from .paderborn_archives import ZENODO_MANIFEST, ArchiveSpec, _bearings_for

__all__ = ["download_archives", "hash_file"]

#: ``opener(url, start_byte)`` returns ``(stream, resumed)``. ``resumed`` is True when
#: the server honoured the byte range, so the stream continues the partial file.
Opener = Callable[[str, int], tuple[BinaryIO, bool]]

_CHUNK = 1 << 20


def _http_opener(url: str, start: int) -> tuple[BinaryIO, bool]:  # pragma: no cover (network)
    request = urllib.request.Request(url, headers={"User-Agent": "pumpguard-fetch"})
    if start > 0:
        request.add_header("Range", f"bytes={start}-")
    response = urllib.request.urlopen(request, timeout=60)  # noqa: S310 (https URL from manifest)
    return response, start > 0 and getattr(response, "status", 200) == 206


def hash_file(path: str | Path) -> tuple[str, str]:
    """(MD5, SHA-256) of a file in one pass."""
    md5 = hashlib.md5(usedforsecurity=False)
    sha = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest(), sha.hexdigest()


def _fetch_once(spec: ArchiveSpec, part: Path, opener: Opener) -> None:
    have = part.stat().st_size if part.is_file() else 0
    if have > spec.bytes:
        part.unlink()
        have = 0
    if have == spec.bytes:
        return
    stream, resumed = opener(spec.url, have)
    with stream, part.open("ab" if resumed else "wb") as out:
        shutil.copyfileobj(stream, out, _CHUNK)


def download_archives(
    dest: str | Path,
    *,
    task: str | None = "real3",
    bearings: Iterable[str] | None = None,
    manifest: dict[str, ArchiveSpec] = ZENODO_MANIFEST,
    retries: int = 3,
    opener: Opener = _http_opener,
    log: Callable[[str], None] = lambda _msg: None,
) -> list[dict[str, Any]]:
    """Download and verify the archives of ``task`` (or ``bearings``) into ``dest``.

    Returns one row per bearing with ``status``:

    - ``ok``: size and MD5 match the manifest (``md5`` and ``sha256`` recorded);
      ``action`` says whether it was ``already_present`` or ``downloaded``;
    - ``not_in_manifest``: the mirror lacks the archive (KA08);
    - ``failed``: no verified copy after ``retries`` attempts (``error`` says why).
      A failed download leaves no ``<bearing>.rar`` behind, only a ``.part`` file
      when a later resume is still possible.
    """
    if retries < 1:
        raise ValueError("retries must be >= 1")
    folder = Path(dest)
    folder.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for code in _bearings_for(task, bearings):
        spec = manifest.get(code)
        row: dict[str, Any] = {"bearing": code, "file": f"{code}.rar"}
        rows.append(row)
        if spec is None:
            row["status"] = "not_in_manifest"
            log(f"{code}: not in the mirror manifest, skipped")
            continue
        row.update(expected_bytes=spec.bytes, expected_md5=spec.md5)
        final = folder / spec.name
        if final.is_file() and final.stat().st_size == spec.bytes:
            md5, sha = hash_file(final)
            if md5 == spec.md5:
                row.update(status="ok", action="already_present", md5=md5, sha256=sha)
                log(f"{code}: already present, MD5 ok")
                continue
            log(f"{code}: existing file fails MD5, downloading again")
            final.unlink()
        part = folder / f"{spec.name}.part"
        row["status"], row["attempts"] = "failed", 0
        for attempt in range(1, retries + 1):
            row["attempts"] = attempt
            log(f"{code}: downloading ({spec.bytes / 1e6:.0f} MB), attempt {attempt}")
            try:
                _fetch_once(spec, part, opener)
            except (urllib.error.URLError, OSError) as exc:
                row["error"] = f"download error: {exc}"
                continue
            size = part.stat().st_size if part.is_file() else 0
            if size != spec.bytes:
                row["error"] = f"size {size} != expected {spec.bytes}"
                continue  # keep the .part file: the next attempt resumes it
            md5, sha = hash_file(part)
            if md5 != spec.md5:
                row["error"] = f"MD5 {md5} != expected {spec.md5}"
                part.unlink()
                continue
            part.replace(final)
            row.pop("error", None)
            row.update(status="ok", action="downloaded", md5=md5, sha256=sha)
            log(f"{code}: MD5 ok")
            break
        if row["status"] != "ok":
            log(f"{code}: FAILED ({row.get('error')})")
    return rows
