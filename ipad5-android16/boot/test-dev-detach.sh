#!/usr/bin/env bash
# Private namespace and private root, using only ephemeral mounts.
set -euo pipefail
bb=$(realpath -e "$1")
test "$(sha256sum "$bb" | cut -d' ' -f1)" = 61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb
src=$(realpath -e "$(dirname "$0")/trace-dev-detach.sh")
if [[ ${2:-} != --child ]]; then
    export PARENT_NS=$(readlink /proc/self/ns/mnt)
    exec unshare --mount --propagation private bash "$0" "$bb" --child
fi
[[ $(readlink /proc/self/ns/mnt) != "$PARENT_NS" ]]
root=$(mktemp -d /run/j72t-devcheck-XXXXXXXX)
trap 'umount -R "$root" && rmdir "$root"' EXIT
mount -t tmpfs -o size=6m tmpfs "$root"
mkdir "$root"/{dev,proc}
cp "$bb" "$root/busybox"
cp "$src" "$root/detach"
mount -t proc proc "$root/proc"
for mode in normal held wrong nested; do
    cat >"$root/test" <<'TEST'
set -eu
bb=/busybox
dev_removed=0
if [ "$1" = wrong ]; then
    "$bb" mount -t tmpfs tmpfs /dev
else
    "$bb" mount -t devtmpfs devtmpfs /dev
fi
if [ "$1" = nested ]; then
    "$bb" mount -t tmpfs tmpfs /dev/shm
fi
if [ "$1" = held ]; then
    exec 7</dev/null
    if "$bb" umount /dev; then exit 9; fi
fi
trap 'echo "mode=$1 last=$stage removed=$dev_removed"' EXIT
. /detach
test "$dev_removed" = 1
"$bb" mount -t tmpfs -o nosuid,mode=0755 tmpfs /dev
"$bb" umount /dev
TEST
    result=0
    log=$(chroot "$root" /busybox sh /test "$mode") || result=$?
    echo "$log"
    if [[ $mode == normal || $mode == held ]]; then
        [[ $result == 0 && $log == "mode=$mode last=dev-check removed=1" ]]
    else
        [[ $result == 1 && $log == "mode=$mode last=dev-layout removed=0" ]]
        umount -R "$root/dev"
    fi
done
