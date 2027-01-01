#!/bin/bash
# Read-only analysis of the tablet321 pair. libsepol.a exports transition_sid.
set -euo pipefail
[[ $# == 1 ]] || { echo "Usage: $0 PAIR" >&2; exit 64; }
pair=$(realpath "$1")
here=$(dirname "$(realpath "$0")")
export PATH="/usr/sbin:$PATH"
umask 077
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
for img in system vendor; do
    [[ -f "$pair/$img.img" ]]
    ln -s "$pair/$img.img" "$img.img"
done
sha256sum -c <<'SUM'
7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774  system.img
2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae  vendor.img
SUM
for part in system system_ext product; do
    name=$part
    if [[ $part == system ]]; then name=plat; fi
    file=$name"_sepolicy_and_mapping.sha256"
    supplied=$(debugfs -R "cat /$part/etc/selinux/$file" system.img)
    expected=$(debugfs -R "cat /etc/selinux/precompiled_sepolicy.$file" vendor.img)
    [[ $supplied =~ ^[a-f0-9]{64}$ && $supplied == "$expected" ]] || {
        echo "Missing or mismatched $part policy metadata" >&2
        exit 1
    }
    echo "PASS $part policy metadata"
done
debugfs -R 'dump /etc/selinux/precompiled_sepolicy policy' vendor.img
echo 'eabf50183ca4932ff491ff3a29deb022a8d056b145cfd0a75d64e12fcf8aef3e  policy' | sha256sum -c
label() {
    debugfs -R "ea_get -f /dev/stdout $2 security.selinux" "$1.img" | tr -d '\000'
}
sf=$(label system /system/bin/surfaceflinger)
alloc=$(label vendor /bin/hw/android.hardware.graphics.allocator-service.minigbm)
comp=$(label vendor /bin/hw/android.hardware.composer.hwc3-service.drm)
cc -std=c11 -O2 -Wall -Werror "$here/graphics-transitions.c" -Wl,-Bstatic -lsepol -Wl,-Bdynamic -o transitions
./transitions policy "$sf" "$alloc" "$comp"
rc=0
./transitions policy "$sf" "$comp" "$alloc" >negative.log 2>&1 || rc=$?
[[ $rc == 2 ]] && grep -q 'Unexpected init transition' negative.log || exit 1
echo 'PASS rejected swapped allocator and composer labels'
python3 -IB "$here/check-graphics-policy.py" policy
python3 -IB "$here/audit-app-graphics-policy.py" policy
