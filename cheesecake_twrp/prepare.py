"""Extract the pinned boot image from the local 8349 candidate OTA."""

import argparse
from pathlib import Path

from cheesecake_twrp.firmware import firmware
from cheesecake_twrp.images import BOOT_SHA, verified
from cheesecake_twrp.ota import extract


def prepare(work: Path, ota: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    images = work / "images"
    images.mkdir(exist_ok=True)
    extract(update=firmware(ota), wanted=("boot",), work=images)
    verified(images / "boot.img", BOOT_SHA)
    print("8349 candidate boot image ready in", images)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--ota", required=True, type=Path)
    args = parser.parse_args()
    prepare(args.directory.resolve(), args.ota.resolve())
