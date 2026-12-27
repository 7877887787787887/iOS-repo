#!/bin/sh
# Read only. Check the physical J72t storage topology independently of
# the kernel's disk count. This cannot detect all users of a disk.
set -eu
sys=${1:-/sys}
set -- "$sys"/block/nvme*
test "$#" = 7
ctrl=$1/device
seen=0
for disk do
    test "$disk/device" -ef "$ctrl"
    IFS= read -r id < "$disk/nsid"
    case "$id" in [1-7]) ;; *) exit 1 ;; esac
    seen=$((seen | (1 << id)))
done
test "$seen" = 254
check_field() {
    IFS= read -r value < "$1"
    test "$value" = "$2"
}
check_field "$ctrl/transport" pcie
pci="$ctrl/device"
check_field "$pci/vendor" 0x106b
check_field "$pci/device" 0x2002
check_field "$pci/class" 0x018002
group="$pci/iommu_group"
IFS= read -r domain < "$group/type"
case "$domain" in DMA|DMA-FQ) ;; *) exit 1 ;; esac
set -- "$group"/devices/*
test "$#" = 1
test "$1" -ef "$pci"
check_field "$ctrl/state" live
