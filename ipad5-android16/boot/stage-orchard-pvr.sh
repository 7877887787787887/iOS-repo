#!/usr/bin/env bash
# Create a separate development image pair. Never modify an existing pair.
set -euo pipefail
umask 077
[[ $# == 0 && $EUID == 0 && $(uname -r) == 7.3.0-rc1-orchard-apple-16k ]]
[[ $(tr '\0' '\n' </proc/device-tree/compatible | head -2) == $'apple,j72t\napple,s8003' ]]
[[ $(findmnt -no SOURCE /) =~ ^/dev/(nvme0n[1-7])p3$ ]]
disk=${BASH_REMATCH[1]}
[[ $(cat "/sys/class/block/$disk/nsid") == 1 && $(cat /sys/kernel/kexec/loaded) == 0 ]]
[[ $(findmnt -n -o FSTYPE -T .) == tmpfs && $(stat -c %u:%a .) == 0:700 ]]
from=/j72t-android-stage-5a8935f7-98d32674
to=/j72t-android-stage-5a8935f7-5584243c
[[ ! -e $to && ! -L $to && $(realpath -e "$from") == "$from" ]]
[[ $(stat -c %u:%a "$from") == 0:700 && $(stat -c %d "$from") == "$(stat -c %d /)" ]]
[[ $(df -B1 --output=avail / | tail -1) -gt 3221225472 ]]
for file in "$from/system.img" vendor.img images.sha256; do
    [[ -f $file && ! -L $file && $(stat -c %u "$file") == 0 ]]
done
echo 'a8335561e42e34a994bc1e81029b94d48b54c4bf1eaea92aa343a0afe3bbed44  images.sha256' | sha256sum -c -
echo '5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a  vendor.img' | sha256sum -c -
tmp=$(mktemp -d /.j72t-pvr.XXXXXXXX)
trap 'rm -f -- "$tmp/system.img" "$tmp/vendor.img"; rmdir -- "$tmp"' EXIT
cp --sparse=always --reflink=never "$from/system.img" vendor.img "$tmp/"
chmod 0400 "$tmp"/{system,vendor}.img
(cd "$tmp"; sha256sum -c -) <images.sha256
sync -f "$tmp"
mv -Tn -- "$tmp" "$to"
[[ ! -e $tmp ]]
trap - EXIT
sync -f "$to"
echo "Created independent J72t PowerVR image pair. Boot selection unchanged."
