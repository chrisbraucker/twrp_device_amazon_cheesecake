"""Verify the local Cheesecake NS6575/8349 OTA candidate."""

import hashlib
from pathlib import Path

OTA_SHA = "5d500609b358f49cdaac6b8331a453f80922b398371d7fef86f61189258c5d5f"


def firmware(path: Path) -> Path:
    if not path.is_file() or path.is_symlink():
        raise ValueError("OTA must be a regular local file")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != OTA_SHA:
        raise ValueError("OTA checksum differs from the pinned 8349 candidate")
    return path
