# Sourced only by the final init in RAM. The caller supplies the two
# verified block names. This helper cannot pivot a running desktop.
release_old_mounts() {
    local root boot root_id boot_id
    [ "$$" = 1 ] && [ "$PWD" = / ] || return 1
    "$bb" grep -Eq '^[^ ]+ / (tmpfs|ramfs|rootfs) ' /proc/mounts || return 1
    case "$1:$2" in
        nvme0n1p3:nvme0n1p2)
            [ "$("$bb" uname -r)" = 7.3.0-rc1-orchard-j72t-ans-16k ] || return 1
            [ -r /sys/kernel/kexec/j72t_ans_status ] || return 1
            [ "$("$bb" cat /sys/class/block/nvme0n1/nsid)" = 1 ] || return 1
            "$bb" grep -qx PARTNAME=omarchy-a /sys/class/block/nvme0n1p3/uevent || return 1
            [ "$("$bb" cat /sys/class/block/nvme0n1p3/start)" = 94799872 ] || return 1
            [ "$("$bb" cat /sys/class/block/nvme0n1p3/size)" = 155199488 ] || return 1
            ;;
        zram0:zram1)
            [ ! -e /dev/nvme0n1 ] || return 1
            "$bb" tr '\000' '\n' </proc/device-tree/compatible | "$bb" grep -qx linux,dummy-virt || return 1
            ;;
        *) return 1 ;;
    esac
    root=$1
    boot=$2
    root_id=$("$bb" cat "/sys/class/block/$root/dev") || return 1
    boot_id=$("$bb" cat "/sys/class/block/$boot/dev") || return 1
    [ "$root_id" != "$boot_id" ] || return 1
    # Match device numbers even if the filesystem was mounted by UUID.
    # Refuse aliases, nested mounts, or a writable old root or boot.
    "$bb" awk -v r="$root_id" -v b="$boot_id" '
        $3==r || $3==b || $5=="/old" || index($5,"/old/")==1 {
            if ($4 != "/" || $6 !~ /^ro(,|$)/) exit 1
            if ($3==r && $5=="/old" && / - ext4 /) roots++
            else if ($3==b && $5=="/old/boot" && / - vfat /) boots++
            else exit 1
        }
        END { if (roots!=1 || boots>1) exit 1; print boots+0 }
    ' /proc/self/mountinfo >/release-count || return 1
    if [ "$("$bb" cat /release-count)" = 1 ]; then
        "$bb" umount /old/boot || return 1
    fi
    "$bb" umount /old || return 1
    "$bb" awk -v r="$root_id" -v b="$boot_id" '
        $3==r || $3==b || $5=="/old" || index($5,"/old/")==1 { exit 1 }
    ' /proc/self/mountinfo
}
