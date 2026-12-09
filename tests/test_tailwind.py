import hashlib

import pytest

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
