#!/usr/bin/env bash
# Run from a private trial directory on the J72t under Orchard.
set -euo pipefail
[[ $EUID == 0 ]]
exec unshare --mount --propagation private bash -se <<'CHECK'
set -euo pipefail
[[ $(tr '\0' '\n' </sys/firmware/devicetree/base/compatible |head -2) == $'apple,j72t\napple,s8003' ]]
test "$(findmnt -n -o FSTYPE -T /tmp)" = tmpfs
test "$(sha256sum pkg/bin/busybox|cut -d' ' -f1)" = 61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb
base=$PWD
bb=$PWD/pkg/bin/busybox
work=$(mktemp -d /tmp/j72t-loop.XXXXXXXX)
cd "$work"
loops=()
cleanup(){
 cd /
 for item in data metadata volatile system vendor backing; do if mountpoint -q "$work/$item"; then umount "$work/$item"; fi; done
 for ((i=${#loops[@]}-1; i>=0; i--)); do losetup -d "${loops[i]}"; done
 if [[ $work =~ ^/tmp/j72t-loop\.[A-Za-z0-9]{8}$ ]]; then rm -rf --one-file-system "$work"; fi
}
trap cleanup EXIT
mkdir -p tree/j72t-android system vendor backing
for part in system vendor; do
 mkdir "src-$part"
 echo "j72t-$part" > "src-$part/marker"
 mkfs.ext4 -q -b 4096 -d "src-$part" "tree/j72t-android/$part.img" 12M
done
(cd tree/j72t-android; sha256sum system.img vendor.img) > expected
mkfs.ext4 -q -b 4096 -d tree disk.img 48M
dev=/dev/loop7
losetup --read-only "$dev" disk.img
loops+=("$dev")
"$bb" mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$dev" backing
(cd backing/j72t-android;"$bb" sha256sum -c "$work/expected")
for part in system vendor; do
 dev=$(losetup -f)
 [[ "$dev" == /dev/loop$((${#loops[@]}-1)) ]]
 "$bb" losetup -r "$dev" "backing/j72t-android/$part.img"
 loops+=("$dev")
 test "$("$bb" blockdev --getro "$dev")" = 1
done
"$bb" umount -l backing
for i in 1 2; do
 part=system; if [[ $i = 2 ]];then part=vendor;fi
 dev=${loops[i]}
 "$bb" mount -t ext4 -o ro,noload "$dev" "$part"
 test "$(cat "$part/marker")" = "j72t-$part"
 test "$(findmnt -n -o OPTIONS "$part"|cut -d, -f1)" = ro
 echo "PASS $dev $part after backing detach"
done
mkdir volatile data metadata
"$bb" mount -t tmpfs -o size=432m,nosuid,nodev,noexec tmpfs "$work/volatile"
"$bb" sh "$base/restore-volatile" "$bb" "$base/templates" "$work/volatile"
du -h volatile/*
for part in data metadata;do
 dev=$(losetup -f)
 [[ "$dev" == /dev/loop$((${#loops[@]}-1)) ]]
 "$bb" losetup "$dev" "$work/volatile/$part.img"
 loops+=("$dev")
 test "$("$bb" blockdev --getro "$dev")" = 0
done
"$bb" umount -l volatile
for i in 4 3;do
 part=data; if [[ $i = 4 ]];then part=metadata;fi
 dev=${loops[i]}
 "$bb" mount -t ext4 -o noatime,nosuid,nodev "$dev" "$work/$part"
 echo "$part-trial" > "$part/check"
 umount "$work/$part"
 "$bb" mount -t ext4 -o noatime,nosuid,nodev "$dev" "$work/$part"
 test "$(cat "$part/check")" = "$part-trial"
 echo "PASS $dev $part write and remount"
done
df -h data metadata
CHECK
