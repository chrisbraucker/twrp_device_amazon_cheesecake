from __future__ import annotations

import gzip
import hashlib
import lzma
import re
import struct
from pathlib import Path, PurePosixPath

from cheesecake_twrp.cpio import read_cpio, write_cpio
from cheesecake_twrp.fit import Fit

ASSETS = Path(__file__).resolve().parent / "assets"
RECOVERY_CONFIG = "cheesecake-pvt-recovery"
CANDIDATE_BOOT_LIMIT = 13_676_544
BOOT_SHA = "f58b26e7625c2302f120ec6c0f00bc6823cc5a29392bd6ef3bf611122881b8fd"


def rebuild(fit: Fit, edits: list[tuple[int, int, bytes]]) -> bytes:
    structure = bytearray(fit.struct)
    for start, end, value in sorted(edits, reverse=True):
        structure[start:end] = value
    shift = len(structure) - fit.sz
    header = bytearray(fit.data[: fit.so])
    for offset, value in [
        (4, fit.total + shift),
        (12, fit.st + shift),
        (36, len(structure)),
    ]:
        struct.pack_into(">I", header, offset, value)
    return bytes(header) + structure + fit.data[fit.st : fit.total]


def recovery(
    images: Path,
    ramdisk: Path,
    graphics: Path,
    serial: str,
    output: Path,
    fit_ramdisk_compression: str = "none",
) -> dict:
    require(re.fullmatch(r"[A-Za-z0-9_-]{4,64}", serial) is not None, "Invalid USB serial")
    require(fit_ramdisk_compression in {"none", "lzma"}, "Unsupported FIT ramdisk compression")
    require(output.is_dir() and not output.is_symlink(), "Output must be a new directory")
    require(not any(output.iterdir()), "Output directory must be empty")
    require(ramdisk.is_file() and not ramdisk.is_symlink(), "Ramdisk must be a regular file")
    require(graphics.is_file() and not graphics.is_symlink(), "Graphics library must be a regular file")
    stock = Fit(verified(images / "boot.img", BOOT_SHA))
    require(
        stock.prop("/images/ramdisk-1", "compression") == b"none\0",
        "Unexpected stock ramdisk compression",
    )
    entries = read_cpio(gzip.decompress(ramdisk.read_bytes()))
    library = graphics.read_bytes()
    require(len({name for name, _, _ in entries}) == len(entries), "TWRP ramdisk has duplicate paths")
    require(
        all(
            name == "TRAILER!!!"
            or (not PurePosixPath(name).is_absolute() and ".." not in PurePosixPath(name).parts)
            for name, _, _ in entries
        ),
        "TWRP ramdisk contains an unsafe path",
    )
    require(
        b"headless memory graphics" in library,
        "Build the headless TWRP graphics library",
    )
    headers = {name: header for name, header, _ in entries}
    require(
        {
            "init.recovery.usb.rc",
            "init.recovery.mt8519.rc",
            "prop.default",
            "sbin/libminuitwrp.so",
            "sbin/permissive.sh",
        }.issubset(headers),
        "Incomplete TWRP ramdisk",
    )
    require(
        stock.prop("/configurations", "default") == b"cheesecake-pvt\0",
        "Unexpected stock FIT default configuration",
    )
    config = "/configurations/" + RECOVERY_CONFIG
    require(config in stock.nodes, "Stock recovery FIT configuration is missing")
    require(config + "/signature-1" in stock.nodes, "Stock recovery FIT signature is missing")
    require(
        stock.prop(config, "kernel") == b"kernel-1\0"
        and stock.prop(config, "fdt") == b"fdt-dvt\0"
        and stock.prop(config, "ramdisk") == b"ramdisk-1\0",
        "Stock recovery FIT references differ",
    )
    signatures = [node for node in stock.nodes if node.endswith("/signature-1")]
    require(signatures, "Stock FIT has no configuration signatures")
    included = stock.prop(config + "/signature-1", "hashed-nodes").split(b"\0")
    require(
        b"/images/ramdisk-1" not in included
        and b"/images/ramdisk-1/hash-1" not in included,
        "Selected recovery ramdisk is covered by the stock signature",
    )

    changed = []
    for name, header, original_data in entries:
        data = original_data
        if name in {
            "sbin/libclang_rt.ubsan_standalone-arm-android.so",
            "sbin/python",
            "sbin/python3",
        } or name == "etc/python" or name.startswith("etc/python/"):
            continue
        if name == "init.recovery.usb.rc":
            data = (ASSETS / "usb.rc").read_bytes().replace(b"@SERIAL@", serial.encode())
        elif name == "prop.default":
            data += b"\nro.adb.secure=0\nro.twrp.headless=1\n"
        elif name == "sbin/libminuitwrp.so":
            data = library
        elif name == "TRAILER!!!":
            for helper, asset in (
                ("sbin/cheesecake-usb-bind.sh", "bind.sh"),
                ("sbin/cheesecake-storage-inventory.sh", "storage-inventory.sh"),
            ):
                changed.append(
                    (
                        helper,
                        headers["sbin/permissive.sh"],
                        (ASSETS / asset).read_bytes(),
                    )
                )
        changed.append((name, header, data))

    compressed = lzma.compress(write_cpio(changed), format=lzma.FORMAT_ALONE, preset=9)
    edits = []
    for node, prop, value in [
        ("/images/ramdisk-1", "data", compressed),
        ("/images/ramdisk-1", "compression", (fit_ramdisk_compression + "\0").encode()),
        ("/images/ramdisk-1/hash-1", "value", hashlib.sha256(compressed).digest()),
        ("/configurations", "default", (RECOVERY_CONFIG + "\0").encode()),
    ]:
        replacement, (start, end) = stock.prop_replace(node, prop, value)
        edits.append((start, end, replacement))
    built = rebuild(stock, edits)
    built += b"\0" * (-len(built) % 4096)
    require(len(built) <= CANDIDATE_BOOT_LIMIT, "Recovery exceeds the measured boot-slot capacity")
    final = Fit(built)
    for node in signatures:
        require(
            stock.signed_stream(node) == final.signed_stream(node),
            "Boot signature stream changed: " + node,
        )
    require(final.prop("/configurations", "default") == (RECOVERY_CONFIG + "\0").encode(), "Recovery is not the default FIT configuration")
    require(final.prop("/images/ramdisk-1", "compression") == (fit_ramdisk_compression + "\0").encode(), "Recovery ramdisk FIT compression differs")
    require(final.prop("/images/ramdisk-1", "data") == compressed, "Recovery ramdisk changed during FIT rebuild")
    require(
        final.prop("/images/ramdisk-1/hash-1", "value") == hashlib.sha256(compressed).digest(),
        "Recovery ramdisk hash differs",
    )
    image = output / "recovery.img"
    image.write_bytes(built)
    return {
        "name": image.name,
        "size": len(built),
        "sha256": sha(built),
        "ramdisk_compression": fit_ramdisk_compression,
    }


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verified(path: Path, checksum: str) -> bytes:
    require(path.is_file() and not path.is_symlink(), f"Input must be a regular file: {path}")
    data = path.read_bytes()
    require(sha(data) == checksum, f"Checksum mismatch: {path}")
    return data
