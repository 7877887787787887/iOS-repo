#!/usr/bin/env bash
# Modify only the private QEMU staging copy, after checking the input pair.
set -euo pipefail
[[ ( $# == 1 || $# == 2 ) && -f $1 && ! -L $1 ]]
image=backing/j72t-android-paired/system.img
source_sha=7f9a55db5cbb79161a214e838f017563b03ceeba8fe8aeecf6ebafe5b67cce4f
startup_sha=5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae
if [[ ${2:-} == --startup ]]; then
    # The archived low-RAM image already contains the patched PSI library.
    image=backing/j72t-android/system.img
    source_sha=$startup_sha
    set -- "$1"
fi
[[ -f $image && ! -L $image && $(stat -c %h "$image") == 1 ]]
echo "$source_sha  $image" | sha256sum -c -
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
install -m 755 "$1" "$temp/engine"
echo "9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765  $temp/engine" | sha256sum -c -
readelf -h "$temp/engine" | grep -F AArch64
if [[ $# == 2 ]]; then
    [[ -f $2 && ! -L $2 ]]
    install -m 644 "$2" "$temp/services"
    echo "e3e43b12d17a3e067a887b932feefdbb59e09b1afaf469d9518bbb4230fa7273  $temp/services" | sha256sum -c -
    server=/system/lib64/libandroid_servers.so
    debugfs -R "cat $server" "$image" > "$temp/old"
    echo "ef9e354fc4c83dc5bda1b28395da617c601cfcd0887e817916976aa253045591  $temp/old" | sha256sum -c -
    printf 'u:object_r:system_lib_file:s0\0' > "$temp/server.label"
    debugfs -R "ea_get -f /dev/stdout $server security.selinux" "$image" | cmp - "$temp/server.label"
fi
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
if [[ $# == 2 ]]; then
    debugfs -w -R "rm $server" "$image"
    debugfs -w -R "write $temp/services $server" "$image"
    debugfs -w -R "sif $server mode 0100644" "$image"
    debugfs -w -R "sif $server uid 0" "$image"
    debugfs -w -R "sif $server gid 0" "$image"
    debugfs -w -R "ea_set -f $temp/server.label $server security.selinux" "$image"
    debugfs -R "cat $server" "$image" | cmp - "$temp/services"
    debugfs -R "ea_get -f /dev/stdout $server security.selinux" "$image" | cmp - "$temp/server.label"
    debugfs -R "stat $server" "$image" | grep -E 'Type: regular +Mode: +0644'
    debugfs -R "stat $server" "$image" | grep -E 'User: +0 +Group: +0 '
fi
e2fsck -fn "$image"
