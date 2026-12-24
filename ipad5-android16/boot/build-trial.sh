#!/usr/bin/env bash
# Assemble a local J72t trial only. Never install a loader entry or write a block device.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
[[ $# == 2 || $# == 3 ]] || { echo 'Usage: build-trial.sh INPUTS NEW_OUTPUT [VERIFIED_EXPORT]' >&2; exit 2; }
inputs=$(realpath "$1")
out=$(realpath -m "$2")
[[ ! -e $out && ! -L $out ]]
export_dir=
if [[ $# == 3 ]]; then export_dir=$(realpath "$3"); fi
cd "$inputs"
sha256sum -c <<'HASHES'
61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  pkg/bin/busybox
3aa14d6bc30f8627a5fc8f890da43190d78f88f41919adb7eaaff0abef01fd96  Image.gz
432bb97972e1b954c9c48b58d402fa71aa7db01d7a8ed026e6463162b69d4a9f  s8003-j72t.dtb
54dc165c1956811f4e3067ced9024e97b24dfb25e027195cc9d0cb12128d3b44  j72t-internal-nvme-overlay.tar.gz
HASHES
[[ $(fdtget s8003-j72t.dtb / compatible) == 'apple,j72t apple,s8003'* ]]
grep -Exq '[0-9a-f]{64}' omarchy.uuid.sha256
gzip -t Image.gz
pkg/bin/busybox sh -n "$here/j72t-preinit"
tmp=$(mktemp -d "$(dirname "$out")/.trial-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
root=$tmp/root
mkdir -p "$root"/{dev,proc,sys,mnt,backing,bin,storage,system,vendor,first_stage_ramdisk} "$tmp/trial" "$tmp/check"
install -m755 pkg/bin/busybox "$root/bin/busybox"
ln -s busybox "$root/bin/sh"
install -m755 "$here/j72t-preinit" "$root/j72t-preinit"
install -m755 "$here/restore-volatile" "$root/restore-volatile"
mkdir "$root/volatile" "$root/metadata" "$root/data"
# FirstStageMain mounts these before /system becomes the new root.
mkdir "$root/debug_ramdisk" "$root/second_stage_resources"
python3 "$here/pack-volatile.py" "$root/templates"
install -m400 omarchy.uuid.sha256 "$root/"
for name in nvme-core nvme; do
    tar -xOzf j72t-internal-nvme-overlay.tar.gz "./lib/modules/7.3.0-rc1_16k/kernel/drivers/nvme/host/$name.ko" > "$root/storage/$name.ko"
    readelf -h "$root/storage/$name.ko" | grep -q AArch64
done
if [[ -z $export_dir ]]; then
    echo '237cae5c35278a282cda8732b4693d55c4627d09c95578674c9d8f52fc67c896  init' | sha256sum -c -
    install -m755 init "$root/init"
    echo 'Incomplete trial. Image hashes absent. No launch.' > "$tmp/trial/INCOMPLETE"
else
    (
      cd "$export_dir"
      sha256sum --strict -c SHA256SUMS
      (cd first-stage-inputs && sha256sum --strict -c SHA256SUMS)
      for item in Image.gz s8003-j72t.dtb j72t-internal-nvme-overlay.tar.gz; do
          cmp "kernel/$item" "$inputs/$item"
      done
      python3 - "$root" <<'PY'
from pathlib import Path
import hashlib, json, sys
manifest = json.loads(Path("first-stage-inputs/first-stage-inputs.json").read_text())
if manifest["board"] != "apple,j72t" or manifest["transport"] != "internal-nvme":
    raise SystemExit("Wrong board or storage transport")
with (Path(sys.argv[1]) / "images.sha256").open("x") as out:
    for key, name in (("system","system.img"), ("vendor","vendor.img"), ("init","init")):
        with open(name, "rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        if digest != manifest[key + "_sha256"]:
            raise SystemExit("First-stage digest mismatch for " + name)
        if key != "init":
            print(digest, name, sep="  ", file=out)
PY
      install -m755 init "$root/init"
    )
fi
readelf -h "$root/init" | grep -q AArch64
readelf -lW "$root/init" | awk '/INTERP/{exit 1} /LOAD/{n++; if ($NF!="0x4000") exit 1} END{if(!n)exit 1}'
cat > "$root/fstab.j72t" <<'FSTAB'
/dev/block/loop0 /system ext4 ro,noload wait,first_stage_mount
/dev/block/loop1 /vendor ext4 ro,noload wait,first_stage_mount
/dev/block/loop2 /data ext4 noatime,nosuid,nodev wait,first_stage_mount
/dev/block/loop3 /metadata ext4 noatime,nosuid,nodev wait,first_stage_mount
FSTAB
chmod 755 "$root" "$root"/{dev,proc,sys,mnt,system,vendor,first_stage_ramdisk,debug_ramdisk,second_stage_resources}
(cd "$root" && find . -print0 | sort -z | cpio --null -o -H newc --owner=0:0 | gzip -n -6) > "$tmp/trial/initrd"
(cd "$tmp/check" && gzip -dc ../trial/initrd | cpio -id --no-absolute-filenames)
diff -qr --no-dereference "$root" "$tmp/check"
cp Image.gz "$tmp/trial/linux"
cp s8003-j72t.dtb "$tmp/trial/"
echo 'rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t' > "$tmp/trial/required-args.txt"
(cd "$tmp/trial" && sha256sum linux initrd s8003-j72t.dtb required-args.txt > SHA256SUMS && sha256sum -c SHA256SUMS)
mv -T "$tmp/trial" "$out"
