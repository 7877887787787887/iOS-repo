#!/bin/bash
set -euo pipefail
tools=$(cd "$(dirname "$0")" && pwd)
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
image=$1
test -s "$image"
props=$(debugfs -R 'cat /build.prop' "$image" 2>/dev/null)
fstab=$(debugfs -R 'cat /etc/fstab.j72s.zram' "$image" 2>/dev/null)
init=$(debugfs -R 'cat /etc/init/init.j72s.memory.rc' "$image" 2>/dev/null)
for property in ro.config.low_ram=true dalvik.vm.heapgrowthlimit=128m dalvik.vm.heapsize=256m; do
    grep -Fxq "$property" <<< "$props"
done
grep -Eq '^[[:space:]]*/dev/block/zram0[[:space:]].*zramsize=805306368([,[:space:]]|$)' <<< "$fstab"
grep -Eq '^[[:space:]]*swapon_all /vendor/etc/fstab.j72s.zram[[:space:]]*$' <<< "$init"
printf '%s\n' 'Verified AOSP low-RAM mode, Android Go app heap limits and 768 MiB zram in vendor.img.'
bash "$tools/verify-vendor-drivers.sh" "$image"
