# TWRP device tree for Amazon Cheesecake

This repository builds a headless TWRP ramdisk and packages it as an offline recovery candidate for the Echo Dot (5th Generation) with clock, codename **Cheesecake**.

The 8349 recovery FIT has booted into TWRP 3.7.0_9-0 on one Cheesecake unit through an A-side Volume Up hook.
ADB confirmed root, `ro.boot.slot_suffix=_b`, and a RAM-backed recovery with no persistent filesystems mounted.
This is a single-unit recovery result, not a general firmware compatibility claim or a Hassmic port.

The repository follows the source-sync and FIT packaging layout of `twrp_device_amazon_cannoli`, with Cheesecake-specific product names, boot hashes, configuration, and no writable partition mounts.

## Inputs and preparation

Use Python 3.10 or later, and provide the existing local OTA at `firmwares/update-kindle-cheesecake-NS6575_user_8349_0013323246980.bin`.

From this repository root, extract and verify its boot image:

```sh
python3 -m cheesecake_twrp.prepare work/inputs-8349 \
  --ota ../../firmwares/update-kindle-cheesecake-NS6575_user_8349_0013323246980.bin
```

The preparer accepts only that OTA's pinned SHA-256 and verifies the extracted `boot.img` against its pinned digest.
The OTA SHA-256 is `5d500609b358f49cdaac6b8331a453f80922b398371d7fef86f61189258c5d5f`, and the boot image SHA-256 is `f58b26e7625c2302f120ec6c0f00bc6823cc5a29392bd6ef3bf611122881b8fd`.

## TWRP ramdisk build

The source build uses the pinned TWRP manifest and the headless graphics patch.

Set the prepared stock-image and source-tree paths, then run `bash build.sh` when a build is desired:

```sh
export STOCK_IMAGES="$PWD/work/inputs-8349/images"
export TWRP_TREE="$PWD/work/twrp"
bash build.sh
```

The build host needs `python-is-python3` because pinned compiler wrappers invoke `/usr/bin/python`.

The script syncs pinned source revisions, stages the device tree, extracts the pinned stock kernel, and builds only the recovery ramdisk and headless graphics library.
The device config excludes TWRP's optional Python runtime to keep the ramdisk within the measured boot-slot size.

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
  --output work/recovery-candidate-cannoli-parity
```

The packer changes the unsigned recovery ramdisk in the pinned FIT, retains the stock kernel and device tree, checks that every stock signature stream is unchanged, and enforces the test unit's Fastboot-reported boot-slot capacity of 13,676,544 bytes.
Its USB init follows Cannoli's ConfigFS/FunctionFS and delayed UDC-bind flow, adds the MT8519 `cmode 1` setup to the generic USB init imported unconditionally by `/init.rc`, and preserves the stock FIT `compression=none` property while passing the LZMA initramfs to the kernel.
Use `--fit-ramdisk-compression lzma` to make U-Boot decompress that same initramfs instead.

The output contains `recovery.img` and `recovery.json`, which bind the target serial and source image hashes to the candidate hash.
The first 8349 candidate built from the retained TWRP ramdisk and graphics output is `work/recovery-candidate-8349/recovery.img`, size 12,767,232 bytes, SHA-256 `52f99d95cfb88dab731576fa002c9505100e09c18c10ce669f858c932796b115`.
The prior `c584…` candidate is based on the 8149 kernel and stock ramdisk and is not accepted by the 8349 validator.

`cheesecake-os-builder` independently validates this package against the pinned stock boot image before it is considered for later integration.

## Read-only storage inventory

The recovery ramdisk includes `/sbin/cheesecake-storage-inventory.sh` for a manual first look after a RAM recovery boot.
It reports procfs and sysfs storage metadata, mounted filesystems, device properties, and recent kernel messages without opening block-device nodes or mounting filesystems.
Capture the output on the host with `adb -s "$SERIAL" exec-out sh /sbin/cheesecake-storage-inventory.sh > storage-inventory.txt`.
Review that metadata before attempting any raw reads or a backup.

The candidate has a comment-only `recovery.fstab` and no `twrp.fstab` or `twrp.flags`, so TWRP's automatic partition-mount calls have no block partitions to mount and its startup log/settings paths remain in the RAM root filesystem.
The recovery init mounts pseudo-filesystems and writes runtime USB, procfs, and sysfs settings.
The first device-tested candidate replaced TWRP's generated legacy `android_usb` init script with a ConfigFS gadget whose kernel support is unconfirmed.
The previous legacy-USB candidate used the legacy `android_usb` interface found in both the generated TWRP script and pinned stock recovery init, but it did not expose ADB.
The recovery candidate applies the MT8519 FunctionFS compatibility property and `cmode 1` setup used by Cannoli TWRP and selected by Cheesecake stock recovery.
The candidate DVT FDT describes pstore as ramoops in reserved RAM, but that DTB is not confirmed as the active device tree.
The newer serial-bound RAM U-Boot candidate suppresses the IDME fallback and eligible `misc` update paths and forces Fastboot `boot` to use the downloaded FIT.
Host-native Firebreak loaded it through D7/D5 on 2026-11-26 and returned the expected Fastboot metadata; BL2's conditional antirollback/eFuse update path remains unresolved.

## Current limits

The exact stock firmware installed on the test unit is unknown, and the recovery boot has not been repeated.
Ordinary A boot with the v7 A-side loader and recovery support on other Cheesecake units remain unverified.

Fastboot reported both `boot_a` and `boot_b` as `0xD0B000` bytes on the test unit; other Cheesecake units need their own capacity readback.

The recovered logical UBI layout and mounted filesystems were inspected on the test unit, and the recovery fstab intentionally defines no persistent mount targets.
There is no persistent installer in this repository.

## Earlier candidate attempts

The following entries record unsuccessful RAM-boot candidates tested before the A-side recovery hook reached TWRP.

The first ConfigFS candidate with the read-only inventory helper is at `work/recovery-candidate-inventory/recovery.img`, measures 13,123,584 bytes, and has SHA-256 `068233e8c2a9b8f379ce5717aba56f7d9de9cf97391a41bcfeb1acc4de1cf853`.
Fastboot accepted its RAM boot request, but no recovery ADB device appeared during a 25-second wait.
The previous legacy-USB candidate is at `work/recovery-candidate-legacy-usb/recovery.img`, measures 13,119,488 bytes, has SHA-256 `216d542b18014be21ce045def8a0288998ea97b594cfee73cbd905b99650f2cb`, and passed the offline package checker.
Fastboot accepted its RAM boot request, but no ADB device appeared during an 80-second wait and the device returned to Fastboot.
The Fastboot button is mechanically held active, so that return does not establish whether recovery started.
The device-tested `cmode 1` candidate is at `work/recovery-candidate-legacy-usb-cmode/recovery.img`, measures 12,767,232 bytes, and has SHA-256 `2f6b6d2973ad092a71949b61879896fd110604d22f1757402c082015c2c8c6ca`.
On 2026-11-26, guarded Fastboot accepted its RAM boot request, but no recovery ADB gadget appeared before the unit returned to Fastboot.
The host trace at `../../research/udev-monitor-recovery-cmode.log` shows the transient MediaTek preloader followed by Amazon Fastboot; the Fastboot button is mechanically held active, so this does not establish whether the recovery kernel or userspace started.
Static review found that generated `/init.rc` imports `init.recovery.${ro.hardware}.rc`, while the candidate FDT has no Android hardware property and its default bootargs omit `androidboot.hardware`.
U-Boot may supply `androidboot.hardware=mt8519` through its unreadable runtime `bootargs` value, so whether the MT8519 init file ran remains unknown.
The unconditional-init follow-up candidate is at `work/recovery-candidate-legacy-usb-init-unconditional/recovery.img`, measures 12,763,136 bytes, and has SHA-256 `2f698efb11afce76dbcb620c8e1982a1c11774cb310041ba1138af940c9115f3`.
It moves `cmode 1` and FunctionFS compatibility setup to the generic USB init imported unconditionally by `/init.rc` and passed the offline package checker.
The user ran it on 2026-11-26, but the device returned to Fastboot without exposing recovery ADB.
The latest udev trace shows the MediaTek preloader followed by Amazon Fastboot, with no recovery ADB gadget enumeration.
The new `work/recovery-candidate-cannoli-parity/recovery.img` is 12,763,136 bytes with SHA-256 `c584c1b09d2642e4a6fff92fd6cdb2aa188bf7f9fc2ded4adcc583d7615bba3e` and passed the independent OS-builder validator.
Fastboot accepted its RAM-boot request on 2026-11-26, but no recovery ADB gadget appeared during a 45-second wait and the device returned to Fastboot.
The udev trace records a preloader interval followed by Fastboot; it does not establish whether the recovery kernel or userspace started.
The U-Boot-decompressed variant at `work/recovery-candidate-cannoli-usb-uboot-lzma/recovery.img` is 12,763,136 bytes with SHA-256 `746a8d4879682b72cc8d62960345c0ec93e47fd4625d34cf3054daf0119a5917` and passed independent validation.
It also returned to Fastboot without recovery ADB during a 45-second wait.

Fastboot accepted a RAM boot request for the first ConfigFS candidate and returned `Sending 'boot.img' ... OKAY` and `Booting OKAY`.
No recovery ADB device appeared, and the user observed LEDs consistent with the regular OS before returning the unit to Fastboot.
The user mechanically holds the Fastboot button active, so return to Fastboot after a reset is expected and does not identify why recovery failed to expose ADB.
The pinned U-Boot checks `fastboot_bootcmd` before its default `do_bootm` path, but the runtime variable is unknown because Fastboot returns `Variable not implemented` for `getvar fastboot_bootcmd` and `getvar bootcmd`.
The RELA table initializes the default `do_bootm` argument vector to receive the Fastboot buffer address, and U-Boot resets if `do_bootm` returns, so the observed OS boot does not identify whether the image was redirected or rejected.
This repository contains no persistent installer.
