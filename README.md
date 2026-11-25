# TWRP device tree for Amazon Cheesecake

This repository builds a headless TWRP ramdisk and packages it as an offline recovery candidate for the Echo Dot (5th Generation) with clock, codename **Cheesecake**.

The candidate is based on the locally pinned Fire OS NS65741/8149 OTA because the exact installed 0013222531716 OTA has not been found.

That makes the artifact suitable for static review only; it does not establish boot compatibility with the test unit.

The repository follows the source-sync and FIT packaging layout of `twrp_device_amazon_cannoli`, with Cheesecake-specific product names, boot hashes, configuration, and no writable partition mounts.

## Inputs and preparation

Use Python 3.10 or later, and provide the existing local OTA at `firmwares/update-kindle-cheesecake-NS65741_user_8149_0013222532484.bin`.

From this repository root, extract and verify its boot image:

```sh
python3 -m cheesecake_twrp.prepare work/inputs \
  --ota ../../firmwares/update-kindle-cheesecake-NS65741_user_8149_0013222532484.bin
```

The preparer accepts only that OTA's pinned SHA-256 and verifies the extracted `boot.img` against its pinned digest.

## TWRP ramdisk build

The source build uses the pinned TWRP manifest and the headless graphics patch.

Set the prepared stock-image and source-tree paths, then run `bash build.sh` when a build is desired:

```sh
export STOCK_IMAGES="$PWD/work/inputs/images"
export TWRP_TREE="$PWD/work/twrp"
bash build.sh
```

The build host needs `python-is-python3` because pinned compiler wrappers invoke `/usr/bin/python`.

The script syncs pinned source revisions, stages the device tree, extracts the pinned stock kernel, and builds only the recovery ramdisk and headless graphics library.

It does not flash or communicate with a device.

## Package an offline candidate

Supply the test device's serial when packaging so the recovery USB gadget identifies that unit:

```sh
PRODUCT="$TWRP_TREE/out/target/product/cheesecake"
CANDIDATE_SERIAL=REPLACE_WITH_TEST_DEVICE_SERIAL
python3 -m cheesecake_twrp.pack \
  --images "$STOCK_IMAGES" \
  --ramdisk "$PRODUCT/ramdisk-recovery.img" \
  --graphics "$PRODUCT/system/lib/libminuitwrp.so" \
  --serial "$CANDIDATE_SERIAL" \
  --output work/recovery-candidate
```

The packer changes the unsigned recovery ramdisk in the pinned FIT, retains the stock kernel and device tree, checks that every stock signature stream is unchanged, and enforces the test unit's Fastboot-reported boot-slot capacity of 13,676,544 bytes.

The output contains `recovery.img` and `recovery.json`, which bind the target serial and source image hashes to the candidate hash.

`cheesecake-os-builder` independently validates this package against the pinned stock boot image before it is considered for later integration.

## Read-only storage inventory

The recovery ramdisk includes `/sbin/cheesecake-storage-inventory.sh` for a manual first look after a RAM recovery boot.
It reports procfs and sysfs storage metadata, mounted filesystems, device properties, and recent kernel messages without opening block-device nodes or mounting filesystems.
Capture the output on the host with `adb -s "$SERIAL" exec-out sh /sbin/cheesecake-storage-inventory.sh > storage-inventory.txt`.
Review that metadata before attempting any raw reads or a backup.

## Current limits

The 8149 candidate is not proven compatible with the installed 0013222531716 firmware.

Fastboot reported both `boot_a` and `boot_b` as `0xD0B000` bytes on the test unit; other Cheesecake units need their own capacity readback.

The target's UBI layout, mount names, USB behavior, and boot acceptance remain unverified, so the recovery fstab intentionally defines no mount targets.

The 13,123,584-byte candidate with the read-only inventory helper is at `work/recovery-candidate-inventory/recovery.img`, passed the offline package checker, and leaves 552,960 bytes below the measured boot-slot capacity.
Its SHA-256 is `068233e8c2a9b8f379ce5717aba56f7d9de9cf97391a41bcfeb1acc4de1cf853`.

The candidate has not been booted or flashed on the device.

No Cheesecake recovery boot path or persistent installer is established by this repository stage.
