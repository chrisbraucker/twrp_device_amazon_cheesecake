"""Verify the local Cheesecake NS65741/8149 OTA candidate."""

import hashlib
from pathlib import Path

OTA_SHA = "26be0733f2183b1388763f7b329f67394f6adf93e3c4952d04b03095c6bc77de"


def firmware(path: Path) -> Path:
    if not path.is_file() or path.is_symlink():
        raise ValueError("OTA must be a regular local file")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != OTA_SHA:
        raise ValueError("OTA checksum differs from the pinned 8149 candidate")
    return path
