#!/usr/bin/env bash
# Modify only the private QEMU staging copy, after checking the input pair.
set -euo pipefail
[[ $# == 1 && -f $1 && ! -L $1 ]]
image=backing/j72t-android-paired/system.img
[[ -f $image && ! -L $image && $(stat -c %h "$image") == 1 ]]
echo "7f9a55db5cbb79161a214e838f017563b03ceeba8fe8aeecf6ebafe5b67cce4f  $image" | sha256sum -c -
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
install -m 755 "$1" "$temp/engine"
echo "9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765  $temp/engine" | sha256sum -c -
readelf -h "$temp/engine" | grep -F AArch64
printf 'u:object_r:surfaceflinger_exec:s0\0' > "$temp/label"
dest=/system/bin/surfaceflinger
debugfs -w -R "rm $dest" "$image"
debugfs -w -R "write $temp/engine $dest" "$image"
debugfs -w -R "sif $dest mode 0100755" "$image"
debugfs -w -R "sif $dest uid 0" "$image"
debugfs -w -R "sif $dest gid 2000" "$image"
debugfs -w -R "ea_set -f $temp/label $dest security.selinux" "$image"
debugfs -R "cat $dest" "$image" | cmp - "$temp/engine"
debugfs -R "ea_get -f /dev/stdout $dest security.selinux" "$image" | cmp - "$temp/label"
debugfs -R "stat $dest" "$image" | grep -E 'Type: regular +Mode: +0755'
debugfs -R "stat $dest" "$image" | grep -E 'User: +0 +Group: +2000 '
e2fsck -fn "$image"
