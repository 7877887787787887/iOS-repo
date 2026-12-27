#!/usr/bin/env bash
# Run inside the extracted, private benchmark directory on J72t Omarchy.
set -euo pipefail
sudo -n unshare --mount --propagation private --pid --fork --kill-child --net bash -se <<'TEST'
set -euo pipefail
umask 077
ulimit -c 0
[[ $(tr '\0' '\n' </proc/device-tree/compatible | head -2) == $'apple,j72t\napple,s8003' ]]
[[ $(cat /sys/devices/system/cpu/online) == 0-1 ]]
[[ $(findmnt -n -o FSTYPE -T /run) == tmpfs ]]
[[ $(awk '/MemAvailable/ {print $2}' /proc/meminfo) -gt 600000 ]]
stage=/j72t-android-stage-5a8935f7-98d32674
[[ ! -L $stage && $(stat -c '%u:%a' "$stage") == 0:700 ]]
work=$(mktemp -d /run/j72t-verify.XXXXXXXX)
trap 'if mountpoint -q "$work"; then umount -R "$work"; fi; rmdir "$work"' EXIT
(
mount -t tmpfs -o size=16m,nosuid,nodev tmpfs "$work"
cp -R -- bin templates baseline restore-volatile "$work/"
cd "$work"
[[ -z $(find . ! -type f ! -type d -print -quit) ]]
sha256sum -c - <<'HASH'
ab947e7b962ae4768395181260b3e4d806bafc25e550a9f7800464aa2e54731e  baseline
8a54be7a94a1036be8785fbad4ac4925fe2d71e17cc1ed7be24e771275ad8d46  restore-volatile
61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  bin/busybox
6e3a6cfe80874b535f7f3e83d7cdcbc92b4371008ef8d57fc7d85c96977f53cd  bin/verify-images
HASH
find templates -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | grep '^f59103c2f0f300959b958ca83557c148f53f441f7b2230b96efe7783b2ca0f89  -$'
cat >images.sha256 <<'HASH'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3  vendor.img
HASH
mkdir dev dest
touch dev/null
chmod -R a+rX .
mount --bind /dev/null dev/null
for image in system.img vendor.img; do
    [[ -f $stage/$image && ! -L $stage/$image && $(stat -c '%u:%a' "$stage/$image") == 0:400 ]]
    touch "$image"
    mount --bind "$stage/$image" "$image"
    mount -o remount,bind,ro,nodev,noexec,nosuid "$image"
done
for mode in fast baseline parallel serial; do
    mount -t tmpfs -o size=432m,mode=700,uid=65534,gid=65534,nodev,noexec,nosuid tmpfs dest
    start=$(date +%s%N)
    script=restore-volatile
    core=0
    case $mode in
        baseline) script=baseline ;;
        parallel) taskset -c 0 chroot . /bin/verify-images /images.sha256 & pid=$!
                  core=1 ;;
        serial) taskset -c 0 chroot . /bin/verify-images /images.sha256 ;;
    esac
    taskset -c "$core" setpriv --no-new-privs chroot --userspec=65534:65534 --groups=65534 . \
        /bin/busybox sh "/$script" /bin/busybox /templates /dest
    if [[ $mode == parallel ]]; then wait "$pid"; fi
    echo "$mode $(( ($(date +%s%N)-start)/1000000 )) ms"
    umount dest
done
)
TEST
