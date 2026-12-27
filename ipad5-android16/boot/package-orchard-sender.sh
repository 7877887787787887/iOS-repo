#!/usr/bin/env bash
# Assemble private host artifacts only. Never mount a partition or install a boot entry.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Expected ORCHARD_BUILD ORIGINAL_INITRD CLANG_BIN NEW_OUTPUT" >&2; exit 2; }
here=$(dirname "$(realpath "$0")")
build=$(realpath -e "$1")
original=$(realpath -e "$2")
strip=$(realpath -e "$3")/llvm-strip
out=$(realpath -m "$4")
[[ ! -e $out ]]
python3 -B "$here/check-orchard-sender.py" "$build"
release=$(cat "$build/include/config/kernel.release")
old=7.3.0-rc1-orchard-apple-16k
work=$(mktemp -d "$(dirname "$out")"/.sender-XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
cp "$original" original.gz
echo 'e47998756978958ebea045638b0c7d3929d66a1a19d34cb6a69be9f8db186501  original.gz' | sha256sum -c -
mkdir -p result/boot ram
mods="result/lib/modules/$release"
mkdir -p "$mods"
cp "$build"/modules.builtin{,.modinfo} "$mods/"
sed -e 's|^|kernel/|' -e 's/\.o$/.ko/' "$build/modules.order" >"$mods/modules.order"
while read -r file; do
    path=${file#kernel/}
    mkdir -p "$(dirname "$mods/$file")"
    "$strip" --strip-debug "$build/$path" -o "$mods/$file"
    chmod 644 "$mods/$file"
done <"$mods/modules.order"
depmod -b "$work/result" -e -F "$build/System.map" "$release" 2>depmod.log
if [[ -s depmod.log ]]; then cat depmod.log >&2; exit 1; fi
[[ $(wc -l <"$mods/modules.dep") == 209 ]]
cp "$build/arch/arm64/boot/Image.gz" result/boot/linux
cp "$build/arch/arm64/boot/dts/apple/s8003-j72t.dtb" result/boot/
(
    cd ram
    gzip -dc ../original.gz | cpio -id --no-absolute-filenames --no-preserve-owner
    mv "lib/modules/$old" "lib/modules/$release"
    cd "lib/modules/$release"
    for name in nvme nvme-apple nvme-core; do
        path=kernel/drivers/nvme/host/$name.ko
        test -f "$path"
        cp "$work/$mods/$path" "$path"
        grep -Fx "$(grep -F "$path:" "$work/$mods/modules.dep")" modules.dep
    done
)
(
    cd ram
    test -x init && test -x bin/busybox
    find . -exec touch -h -d @0 {} +
    find . -print0 | LC_ALL=C sort -z | cpio --null --reproducible -o -H newc --owner=0:0 | gzip -n -1 >../result/boot/initrd
)
mkdir check
(cd check && gzip -dc ../result/boot/initrd | cpio -id --no-absolute-filenames --no-preserve-owner)
diff -qr ram check
(
    cd result
    printf '%s\n' 'Host only. Normal Orchard root bundle. The separate RAM trial is required for storage handoff.' >HOST-ONLY.txt
    find boot lib HOST-ONLY.txt -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum >SHA256SUMS
    sha256sum --quiet -c SHA256SUMS
)
mv -T result "$out"
echo "PASS private Orchard initrd, three storage modules and 209 indexed kernel modules"
