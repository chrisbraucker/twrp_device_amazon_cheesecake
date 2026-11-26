"""Package a source-built headless recovery ramdisk in the pinned Cheesecake FIT."""

import argparse
import hashlib
import json
from pathlib import Path

from cheesecake_twrp.firmware import OTA_SHA
from cheesecake_twrp.fit import Fit
from cheesecake_twrp.images import BOOT_SHA, recovery, sha, verified


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("images", "ramdisk", "graphics", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--fit-ramdisk-compression", choices=("none", "lzma"), default="none")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)

    stock = Fit(verified(args.images / "boot.img", BOOT_SHA))
    image = recovery(
        args.images,
        args.ramdisk,
        args.graphics,
        args.serial,
        args.output,
        args.fit_ramdisk_compression,
    )
    sources = {
        "ota_sha256": OTA_SHA,
        "stock_boot_sha256": BOOT_SHA,
        "kernel_sha256": sha(stock.prop("/images/kernel-1", "data")),
        "fdt_sha256": sha(stock.prop("/images/fdt-dvt", "data")),
        "stock_ramdisk_sha256": sha(stock.prop("/images/ramdisk-1", "data")),
        "ramdisk_sha256": hashlib.sha256(args.ramdisk.read_bytes()).hexdigest(),
        "graphics_sha256": hashlib.sha256(args.graphics.read_bytes()).hexdigest(),
        "manifest_sha256": hashlib.sha256(
            (Path(__file__).resolve().parents[1] / "manifests/pinned.xml").read_bytes()
        ).hexdigest(),
    }
    manifest = {
        "format": 1,
        "product": "cheesecake",
        "build": "NS6575/8349",
        "candidate": True,
        "serial": args.serial,
        "image": image,
        "sources": sources,
    }
    (args.output / "recovery.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("Offline recovery candidate ready in", args.output)


if __name__ == "__main__":
    main()
