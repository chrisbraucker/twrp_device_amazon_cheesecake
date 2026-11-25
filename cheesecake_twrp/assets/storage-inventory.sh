#!/sbin/sh
set -eu

read_file() {
    printf '\n--- %s ---\n' "$1"
    if [ -r "$1" ]; then
        cat "$1"
    else
        printf 'unavailable\n'
    fi
}

printf 'CHEESECAKE_READ_ONLY_INVENTORY=1\n'
for property in ro.product.device ro.build.fingerprint ro.twrp.version; do
    printf '\n--- %s ---\n' "$property"
    getprop "$property"
done

id
for path in /proc/cmdline /proc/mtd /proc/partitions /proc/mounts /proc/filesystems; do
    read_file "$path"
done

for root in /sys/class/mtd /sys/class/ubi /sys/block; do
    printf '\n--- %s ---\n' "$root"
    [ -d "$root" ] || continue
    for path in "$root"/*; do
        [ -d "$path" ] || continue
        printf '\n%s\n' "$path"
        for field in name size erasesize writesize mtd_num total_eraseblocks \
            avail_eraseblocks data_bytes reserved_ebs usable_eb_size upd_marker; do
            if [ -r "$path/$field" ]; then
                printf '%s=' "$field"
                cat "$path/$field"
            fi
        done
    done
done

printf '\n--- recent kernel log ---\n'
dmesg | tail -n 250
