#!/bin/bash
set -eo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
: "${TWRP_TREE:=$ROOT/work/twrp}"
: "${JOBS:=4}"
: "${STOCK_IMAGES:?Set STOCK_IMAGES to the extracted 8349 images directory}"
if [ ! -x /usr/bin/python ]; then
 echo "Install python-is-python3; pinned compiler wrappers require /usr/bin/python." >&2
 exit 1
fi
if [ ! -d "$TWRP_TREE/.repo" ]; then
 mkdir -p "$TWRP_TREE" "$ROOT/work/manifest"
 cp "$ROOT/manifests/pinned.xml" "$ROOT/work/manifest/default.xml"
 git -C "$ROOT/work/manifest" init -q
 git -C "$ROOT/work/manifest" add default.xml
 git -C "$ROOT/work/manifest" -c user.name=Builder -c user.email=builder@localhost commit -qm 'Pinned Cheesecake TWRP source'
 (cd "$TWRP_TREE" && repo init -u "$ROOT/work/manifest" --depth=1 && repo sync -c -j"$JOBS")
fi
python3 "$ROOT/verify_sources.py" "$TWRP_TREE"
for mapping in 'build/make:build-make.patch' 'build/soong:build-soong.patch' 'bootable/recovery:headless.patch'; do
 target=${mapping%:*};patch=${mapping#*:}
 if git -C "$TWRP_TREE/$target" apply --check "$ROOT/patches/$patch"; then
  git -C "$TWRP_TREE/$target" apply "$ROOT/patches/$patch"
 else
  git -C "$TWRP_TREE/$target" apply --reverse --check "$ROOT/patches/$patch"
 fi
done
mkdir -p "$TWRP_TREE/device/amazon/cheesecake/prebuilts" "$TWRP_TREE/.host-compat/lib"
DEVICE_TREE="$TWRP_TREE/device/amazon/cheesecake"
if [ "$ROOT" != "$(cd "$DEVICE_TREE" && pwd)" ]; then
 for file in AndroidProducts.mk BoardConfig.mk omni_cheesecake.mk vendorsetup.sh; do
  cp -a "$ROOT/$file" "$DEVICE_TREE/$file"
 done
 cp -a "$ROOT/recovery/." "$DEVICE_TREE/recovery/"
fi
python3 - "$ROOT" "$TWRP_TREE" "$STOCK_IMAGES" <<'PY'
import sys
from pathlib import Path
root, tree, images = map(Path, sys.argv[1:])
sys.path.insert(0, str(root))
from cheesecake_twrp.fit import Fit
from cheesecake_twrp.images import BOOT_SHA, verified
boot = Fit(verified(images / "boot.img", BOOT_SHA))
(tree / "device/amazon/cheesecake/prebuilts/zImage").write_bytes(
    boot.prop("/images/kernel-1", "data")
)
PY
for library in tinfo ncurses; do
 ln -sfn "$TWRP_TREE/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.15-4.8/sysroot/usr/lib/lib${library}.so.5.9" "$TWRP_TREE/.host-compat/lib/lib${library}.so.5"
done
export LD_LIBRARY_PATH="$TWRP_TREE/.host-compat/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export LC_ALL=C
if [ ! -x "$TWRP_TREE/.host-compat/python2/bin/python2.7" ]; then
 curl -fL https://www.python.org/ftp/python/2.7.18/Python-2.7.18.tgz \
  -o "$TWRP_TREE/.host-compat/Python-2.7.18.tgz"
 (cd "$TWRP_TREE/.host-compat" && \
  echo 'da3080e3b488f648a3d7a4560ddee895284c3380b11d6de75edb986526b9a814  Python-2.7.18.tgz' | sha256sum -c - && \
  tar xzf Python-2.7.18.tgz && cd Python-2.7.18 && \
  CFLAGS="-O2 -std=gnu99" ./configure --prefix="$TWRP_TREE/.host-compat/python2" --without-ensurepip && \
  make -j"$JOBS" && make install)
fi
export PATH="$TWRP_TREE/.host-compat/python2/bin:$PATH"
python2.7 -c 'import zlib'
cd "$TWRP_TREE"
source build/envsetup.sh
lunch omni_cheesecake-eng
make -j"$JOBS" "$ANDROID_PRODUCT_OUT/ramdisk-recovery.img" \
 "$ANDROID_PRODUCT_OUT/system/lib/libminuitwrp.so"
printf '\nRecovery ramdisk built. Package it with python3 -m cheesecake_twrp.pack.\n'
