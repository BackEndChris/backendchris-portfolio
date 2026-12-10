import hashlib
import io

import pytest

from scripts import tailwind
from scripts.tailwind import SHA256, ChecksumError, asset_name, verify


def test_matching_file_is_accepted(tmp_path):
    binary = tmp_path / "tool"
    binary.write_bytes(b"content")
    verify(binary, hashlib.sha256(b"content").hexdigest())


def test_tampered_file_is_rejected(tmp_path):
    binary = tmp_path / "tool"
    binary.write_bytes(b"tampered")
    with pytest.raises(ChecksumError):
        verify(binary, hashlib.sha256(b"content").hexdigest())


def test_every_pin_is_a_sha256_and_this_platform_is_pinned():
    assert all(len(digest) == 64 and int(digest, 16) >= 0 for digest in SHA256.values())
    assert asset_name() in SHA256


def test_download_has_a_timeout_and_is_verified_before_use(tmp_path, monkeypatch):
    seen = {}

    def fake_urlopen(url, timeout):
        seen["timeout"] = timeout
        return io.BytesIO(b"not the real binary")

    monkeypatch.setattr(tailwind, "ROOT", tmp_path)
    monkeypatch.setattr(tailwind.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ChecksumError):
        tailwind.ensure_binary()
    assert seen["timeout"] > 0
    assert not (tmp_path / "bin" / f"{tailwind.VERSION}-{asset_name()}").exists()
