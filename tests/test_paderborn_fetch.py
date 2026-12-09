"""Tests for the cross-platform Paderborn downloader. No network access: a fake opener
stands in for HTTP, including range requests, truncated transfers and corrupt data."""

import hashlib
import io
import urllib.error

import pytest

from pumpguard.cli import main
from pumpguard.datasets import paderborn_fetch
from pumpguard.datasets.paderborn_archives import ArchiveSpec, verify_archives
from pumpguard.datasets.paderborn_fetch import download_archives, hash_file

CONTENT = {"K001": bytes(range(256)) * 300, "KA04": b"outer" * 9000}


def _manifest():
    return {
        code: ArchiveSpec(f"{code}.rar", len(data), hashlib.md5(data).hexdigest())
        for code, data in CONTENT.items()
    }


class FakeServer:
    """Serves CONTENT; optional per-call faults: 'truncate', 'corrupt', 'error', 'no_range'."""

    def __init__(self, faults=()):
        self.faults = list(faults)
        self.calls = []

    def __call__(self, url, start):
        code = url.split("/files/")[1].split(".rar")[0]
        self.calls.append((code, start))
        fault = self.faults.pop(0) if self.faults else None
        data = CONTENT[code]
        if fault == "error":
            raise urllib.error.URLError("connection reset")
        if fault == "corrupt":
            data = bytes(len(data))
        if fault == "no_range" or start == 0:
            body, resumed = data, False
        else:
            body, resumed = data[start:], True
        if fault == "truncate":
            body = body[: len(body) // 2]
        return io.BytesIO(body), resumed


def test_hash_file_matches_hashlib(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(CONTENT["K001"])
    md5, sha = hash_file(f)
    assert md5 == hashlib.md5(CONTENT["K001"]).hexdigest()
    assert sha == hashlib.sha256(CONTENT["K001"]).hexdigest()


def test_download_verifies_and_records_sha256(tmp_path):
    server = FakeServer()
    rows = download_archives(
        tmp_path, bearings=["K001", "KA04"], manifest=_manifest(), opener=server
    )
    assert [r["status"] for r in rows] == ["ok", "ok"]
    assert all(r["action"] == "downloaded" for r in rows)
    assert rows[0]["sha256"] == hashlib.sha256(CONTENT["K001"]).hexdigest()
    assert not list(tmp_path.glob("*.part"))
    checked = verify_archives(tmp_path, bearings=["K001", "KA04"], manifest=_manifest())
    assert [r["status"] for r in checked] == ["ok", "ok"]


def test_present_archive_is_not_downloaded_again(tmp_path):
    (tmp_path / "K001.rar").write_bytes(CONTENT["K001"])
    server = FakeServer()
    rows = download_archives(tmp_path, bearings=["K001"], manifest=_manifest(), opener=server)
    assert rows[0]["action"] == "already_present"
    assert server.calls == []


def test_truncated_transfer_is_resumed_with_a_range_request(tmp_path):
    server = FakeServer(faults=["truncate"])
    rows = download_archives(tmp_path, bearings=["K001"], manifest=_manifest(), opener=server)
    assert rows[0]["status"] == "ok"
    assert rows[0]["attempts"] == 2
    assert server.calls[0][1] == 0
    assert server.calls[1][1] == len(CONTENT["K001"]) // 2
    assert (tmp_path / "K001.rar").read_bytes() == CONTENT["K001"]


def test_server_ignoring_range_restarts_the_file(tmp_path):
    server = FakeServer(faults=["truncate", "no_range"])
    rows = download_archives(tmp_path, bearings=["K001"], manifest=_manifest(), opener=server)
    assert rows[0]["status"] == "ok"
    assert (tmp_path / "K001.rar").read_bytes() == CONTENT["K001"]


def test_corrupt_and_failed_downloads_never_leave_a_rar(tmp_path):
    server = FakeServer(faults=["corrupt", "error", "corrupt"])
    rows = download_archives(tmp_path, bearings=["K001"], manifest=_manifest(), opener=server)
    assert rows[0]["status"] == "failed"
    assert rows[0]["attempts"] == 3
    assert "MD5" in rows[0]["error"]
    assert not (tmp_path / "K001.rar").exists()


def test_existing_corrupt_archive_is_replaced(tmp_path):
    (tmp_path / "K001.rar").write_bytes(bytes(len(CONTENT["K001"])))
    rows = download_archives(tmp_path, bearings=["K001"], manifest=_manifest(), opener=FakeServer())
    assert rows[0]["action"] == "downloaded"
    assert (tmp_path / "K001.rar").read_bytes() == CONTENT["K001"]


def test_bearing_missing_from_mirror_is_reported(tmp_path):
    rows = download_archives(tmp_path, bearings=["KA08"], manifest=_manifest(), opener=FakeServer())
    assert rows == [{"bearing": "KA08", "file": "KA08.rar", "status": "not_in_manifest"}]


def test_validation(tmp_path):
    with pytest.raises(ValueError, match="retries"):
        download_archives(tmp_path, retries=0)
    with pytest.raises(ValueError, match="unknown task"):
        download_archives(tmp_path, task="nope")


def test_cli_fetch_exit_codes(tmp_path, monkeypatch, capsys):
    manifest = _manifest()
    real = paderborn_fetch.download_archives

    def fake(dest, **kw):
        return real(dest, bearings=["K001"], manifest=manifest, opener=FakeServer(), retries=1)

    monkeypatch.setattr(paderborn_fetch, "download_archives", fake)
    assert main(["paderborn", "fetch", str(tmp_path)]) == 0
    assert "CC BY-NC 4.0" in capsys.readouterr().out

    def failing(dest, **kw):
        return real(
            dest, bearings=["KA04"], manifest=manifest, opener=FakeServer(["corrupt"]), retries=1
        )

    monkeypatch.setattr(paderborn_fetch, "download_archives", failing)
    assert main(["paderborn", "fetch", str(tmp_path / "b")]) == 1
