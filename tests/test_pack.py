import gzip
import hashlib
import lzma
import struct

import pytest

from cheesecake_twrp import images
from cheesecake_twrp.cpio import read_cpio, write_cpio
from cheesecake_twrp.fit import Fit


def stock_fit():
    strings = bytearray()

    def prop(name, value):
        offset = len(strings)
        strings.extend(name.encode() + b"\0")
        return (
            struct.pack(">III", 3, len(value), offset)
            + value
            + b"\0" * (-len(value) % 4)
        )

    def node(name, properties=b"", children=b""):
        encoded = name.encode() + b"\0"
        return (
            struct.pack(">I", 1)
            + encoded
            + b"\0" * (-len(encoded) % 4)
            + properties
            + children
            + struct.pack(">I", 2)
        )

    kernel = node("kernel-1", prop("data", b"stock kernel"))
    fdt = node("fdt-dvt", prop("data", b"stock device tree"))
    ramdisk = node(
        "ramdisk-1",
        prop("data", b"stock ramdisk") + prop("compression", b"none\0"),
        node("hash-1", prop("value", b"\0" * 32)),
    )
    config = node(
        images.RECOVERY_CONFIG,
        prop("kernel", b"kernel-1\0")
        + prop("fdt", b"fdt-dvt\0")
        + prop("ramdisk", b"ramdisk-1\0"),
        node(
            "signature-1",
            prop("hashed-nodes", b"/images/kernel-1\0/images/fdt-dvt\0")
            + prop("hashed-strings", struct.pack(">II", 0, 0)),
        ),
    )
    structure = node(
        "",
        children=node("images", children=kernel + fdt + ramdisk)
        + node("configurations", prop("default", b"cheesecake-pvt\0"), config),
    ) + struct.pack(">I", 9)
    offset = 56
    total = offset + len(structure) + len(strings)
    return (
        struct.pack(
            ">10I",
            0xD00DFEED,
            total,
            offset,
            offset + len(structure),
            40,
            17,
            16,
            0,
            len(strings),
            len(structure),
        )
        + b"\0" * 16
        + structure
        + strings
    )


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    stock = stock_fit()
    (source / "boot.img").write_bytes(stock)
    monkeypatch.setattr(images, "BOOT_SHA", hashlib.sha256(stock).hexdigest())
    header = b"070701" + b"00000000" * 13
    contents = {
        "init.recovery.usb.rc": b"old USB setup",
        "init.recovery.mt8519.rc": b"board setup",
        "prop.default": b"ro.product.device=cheesecake\n",
        "sbin/libminuitwrp.so": b"old graphics",
        "sbin/permissive.sh": b"#!/sbin/sh\n",
        "sbin/python3": b"unused interpreter",
        "etc/python/site.py": b"unused library",
        "TRAILER!!!": b"",
    }
    ramdisk = tmp_path / "ramdisk.gz"
    ramdisk.write_bytes(
        gzip.compress(
            write_cpio([(name, header, data) for name, data in contents.items()])
        )
    )
    graphics = tmp_path / "graphics.so"
    graphics.write_bytes(b"headless memory graphics")
    output = tmp_path / "output"
    output.mkdir()
    return source, ramdisk, graphics, output


@pytest.mark.parametrize("compression", ["none", "lzma"])
def test_recovery_preserves_signed_images_and_replaces_ramdisk(inputs, compression):
    source, ramdisk, graphics, output = inputs
    record = images.recovery(source, ramdisk, graphics, "TEST1234", output, compression)
    data = (output / "recovery.img").read_bytes()
    stock, built = Fit((source / "boot.img").read_bytes()), Fit(data)
    signature = "/configurations/" + images.RECOVERY_CONFIG + "/signature-1"
    assert stock.signed_stream(signature) == built.signed_stream(signature)
    for name in ("kernel-1", "fdt-dvt"):
        assert built.prop("/images/" + name, "data") == stock.prop(
            "/images/" + name, "data"
        )
    assert built.prop("/configurations", "default") == b"cheesecake-pvt-recovery\0"
    assert (
        built.prop("/images/ramdisk-1", "compression") == (compression + "\0").encode()
    )
    compressed = built.prop("/images/ramdisk-1", "data")
    assert (
        built.prop("/images/ramdisk-1/hash-1", "value")
        == hashlib.sha256(compressed).digest()
    )
    entries = {name: body for name, _, body in read_cpio(lzma.decompress(compressed))}
    assert entries["sbin/libminuitwrp.so"] == graphics.read_bytes()
    assert b"TEST1234" in entries["init.recovery.usb.rc"]
    assert b"ro.adb.secure=0" in entries["prop.default"]
    assert (
        entries["sbin/cheesecake-storage-inventory.sh"]
        == (images.ASSETS / "storage-inventory.sh").read_bytes()
    )
    assert (
        entries["sbin/cheesecake-usb-bind.sh"]
        == (images.ASSETS / "bind.sh").read_bytes()
    )
    assert "sbin/python3" not in entries and "etc/python/site.py" not in entries
    assert record["size"] == len(data) and len(data) % 4096 == 0
    assert record["sha256"] == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("serial", ["", "a", "bad serial", "x" * 65, "test;reboot"])
def test_recovery_refuses_unsafe_serial(inputs, serial):
    source, ramdisk, graphics, output = inputs
    with pytest.raises(ValueError, match="Invalid USB serial"):
        images.recovery(source, ramdisk, graphics, serial, output)
    assert not list(output.iterdir())


def test_recovery_refuses_wrong_stock(inputs):
    source, ramdisk, graphics, output = inputs
    (source / "boot.img").write_bytes(b"wrong stock firmware")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        images.recovery(source, ramdisk, graphics, "TEST1234", output)
    assert not list(output.iterdir())


@pytest.mark.parametrize("name", ["../escape", "/absolute/path", "sbin/../../escape"])
def test_recovery_refuses_unsafe_archive_paths(inputs, name):
    source, ramdisk, graphics, output = inputs
    header = b"070701" + b"00000000" * 13
    ramdisk.write_bytes(
        gzip.compress(
            write_cpio(
                [
                    (name, header, b"unsafe"),
                    ("TRAILER!!!", header, b""),
                ]
            )
        )
    )
    with pytest.raises(ValueError, match="unsafe path"):
        images.recovery(source, ramdisk, graphics, "TEST1234", output)
    assert not list(output.iterdir())
