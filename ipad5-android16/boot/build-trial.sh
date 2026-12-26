#!/usr/bin/env bash
# Assemble a local J72t trial only. Never install a loader entry or write a block device.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
tablet=0
if [[ ${1:-} == --tablet-host ]]; then
    [[ $# == 4 ]] || { echo 'Usage: build-trial.sh --tablet-host INPUTS NEW_OUTPUT VERIFIED_EXPORT' >&2; exit 2; }
    tablet=1
    shift
fi
[[ $# == 2 || $# == 3 ]] || { echo 'Usage: build-trial.sh INPUTS NEW_OUTPUT [VERIFIED_EXPORT]' >&2; exit 2; }
inputs=$(realpath "$1")
out=$(realpath -m "$2")
[[ ! -e $out && ! -L $out ]]
export_dir=
if [[ $# == 3 ]]; then export_dir=$(realpath "$3"); fi
cd "$inputs"
release=7.3.0-rc1
echo '61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  pkg/bin/busybox' | sha256sum -c -
if [[ $(sha256sum Image.gz | cut -d' ' -f1) == 38633b2a9e311d441ca856f54622e7081e6b03c746d5dce747e3c8cbd7af99c1 ]]; then
release=7.3.0-rc1-j72t-android-dev16k
sha256sum -c <<'HASHES'
e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358  s8003-j72t.dtb
03b58a71498a0c13b70e83d89208b16080ee35fcfc9eae2e9421d83ca64885ff  j72t-internal-nvme-overlay.tar.gz
HASHES
else
sha256sum -c <<'HASHES'
3aa14d6bc30f8627a5fc8f890da43190d78f88f41919adb7eaaff0abef01fd96  Image.gz
432bb97972e1b954c9c48b58d402fa71aa7db01d7a8ed026e6463162b69d4a9f  s8003-j72t.dtb
54dc165c1956811f4e3067ced9024e97b24dfb25e027195cc9d0cb12128d3b44  j72t-internal-nvme-overlay.tar.gz
HASHES
fi
if [[ $tablet == 1 ]]; then
    [[ $release == 7.3.0-rc1-j72t-android-dev16k && -f $export_dir/HOST-ONLY.txt && -f $export_dir/INCOMPLETE ]]
    echo "20116650065ef1d4373775d195ffe6e842cd20643479d0c6153a394d85cc6276  $here/../j72t-ui-product/fstab.j72t" | sha256sum -c -
fi
[[ $(fdtget s8003-j72t.dtb / compatible) == 'apple,j72t apple,s8003'* ]]
grep -Exq '[0-9a-f]{64}' omarchy.uuid.sha256
gzip -t Image.gz
runner=()
if [[ $(uname -m) != aarch64 ]]; then runner=(qemu-aarch64); fi
for script in j72t-preinit restore-volatile; do
    "${runner[@]}" pkg/bin/busybox sh -n "$here/$script"
done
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
    tar -xOzf j72t-internal-nvme-overlay.tar.gz "./lib/modules/${release}_16k/kernel/drivers/nvme/host/$name.ko" > "$root/storage/$name.ko"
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
      if [[ $release == 7.3.0-rc1-j72t-android-dev16k ]]; then
          if [[ $tablet == 1 ]]; then
              sha256sum -c <<'HASHES'
bdce1d1861891ec736c928fe2ce54407d29e3125794f2970294a2a97bbabac2e  system.img
0768fd8af3745f3cc61ccafb6ee3db2aa2f4d38028a5164d03aa22f202b78638  vendor.img
237cae5c35278a282cda8732b4693d55c4627d09c95578674c9d8f52fc67c896  init
HASHES
              cp HOST-ONLY.txt "$tmp/trial/"
          else
              sha256sum -c <<'HASHES'
b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac  system.img
e2f7e9b6103d11d489d94bb997e3f0954edea4d3cea939b1433c85ad96b2ffa7  vendor.img
237cae5c35278a282cda8732b4693d55c4627d09c95578674c9d8f52fc67c896  init
HASHES
          fi
          for name in nvme-core nvme; do
              cmp "$root/storage/$name.ko" "first-stage-inputs/early-storage/lib/modules/${release}_16k/kernel/drivers/nvme/host/$name.ko"
          done
          echo 'Host only. Live DTB, storage and recovery unverified.' > "$tmp/trial/INCOMPLETE"
      fi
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
      chmod 400 "$root/images.sha256"
      cp "$root/images.sha256" "$tmp/trial/images.sha256"
    )
fi
readelf -h "$root/init" | grep -q AArch64
readelf -lW "$root/init" | awk '/INTERP/{exit 1} /LOAD/{n++; if ($NF!="0x4000") exit 1} END{if(!n)exit 1}'
install -m644 "$here/../j72t-ui-product/fstab.j72t" "$root/fstab.j72t"
chmod 755 "$root" "$root"/{dev,proc,sys,mnt,system,vendor,first_stage_ramdisk,debug_ramdisk,second_stage_resources}
(cd "$root" && find . -print0 | sort -z | cpio --null -o -H newc --owner=0:0 | gzip -n -6) > "$tmp/trial/initrd"
(cd "$tmp/check" && gzip -dc ../trial/initrd | cpio -id --no-absolute-filenames)
diff -qr --no-dereference "$root" "$tmp/check"
cp Image.gz "$tmp/trial/linux"
cp s8003-j72t.dtb "$tmp/trial/"
echo 'rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t' > "$tmp/trial/required-args.txt"
(cd "$tmp/trial" && sha256sum linux initrd s8003-j72t.dtb required-args.txt > SHA256SUMS && sha256sum -c SHA256SUMS)
mv -T "$tmp/trial" "$out"
