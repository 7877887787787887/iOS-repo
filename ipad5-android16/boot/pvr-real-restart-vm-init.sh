#!/bin/busybox sh
# Only the private test VM may run this init.
[ "$$" = 1 ] && [ "$0" = /j72t-ipc ] || exit 64
set -eu
bb=/bin/busybox
"$bb" mount -t proc proc /proc
"$bb" grep -qw 'j72vm.ipc=1' /proc/cmdline || exit 65
exec >/ipc-log 2>&1
finish() {
    rc=$?
    set +ex
    "$bb" cat /sm.log /allocator.log >>/ipc-log 2>/dev/null || :
    {
        printf 'J72IPC_%s\n' BEGIN
        "$bb" tail -c 12000 /ipc-log
        printf '\nRC=%s\nJ72IPC_%s\n' "$rc" END
    } >/ipc-report
    "$bb" reboot -f
}
trap finish EXIT
set -x
"$bb" mount -t devtmpfs devtmpfs /dev
"$bb" mount -t sysfs sysfs /sys
 "$bb" mkdir /dev/binderfs
 "$bb" mount -t binder binder /dev/binderfs
 [ -c /dev/binderfs/binder ] || /binder-create
 "$bb" ln -s /dev/binderfs/binder /dev/binder
 "$bb" chmod 666 /dev/binderfs/binder
for m in pci-host-generic vkms storage/nvme-core storage/nvme; do
    "$bb" insmod /$m.ko
done
for i in $("$bb" seq 1 100); do
    [ -b /dev/nvme0n1 ] && [ -b /dev/nvme0n2 ] && [ -b /dev/nvme0n3 ] && [ -c /dev/dri/card0 ] && break
    "$bb" sleep 0.05
done
for n in 1 2 3; do
    dev=nvme0n$n
    [ -b "/dev/$dev" ]
    id=$("$bb" cat "/sys/class/block/$dev/nsid")
    case "$id" in 1|2|3) ;; *) exit 66 ;; esac
    "$bb" ln -s "/dev/$dev" "/ipc-ns$id"
done
[ "$("$bb" cat /sys/class/nvme/nvme0/serial | "$bb" sed 's/ *$//')" = J72VMIPCTEST ]
[ -c /dev/dri/card0 ]
r=/ipc-root
"$bb" mkdir -p "$r"
ro() {
    "$bb" mount -t ext4 -o ro,noload "/ipc-ns$1" "$2"
}
ro 1 "$r"
ro 2 "$r/vendor"
for dir in apex data; do
    "$bb" mount -t tmpfs tmpfs "$r/$dir"
done
"$bb" mkdir "$r/apex/com.android.runtime"
ro 3 "$r/apex/com.android.runtime"
"$bb" mount --rbind /dev "$r/dev"
for d in proc sys; do
    "$bb" mount --bind "/$d" "$r/$d"
done
set +x
"$bb" mkdir -p /sys/fs/selinux
if "$bb" mount -t selinuxfs selinuxfs /sys/fs/selinux; then
    echo "SELINUX_FS_MOUNTED"
    "$bb" cat /sys/fs/selinux/enforce || :
    echo 0 > /sys/fs/selinux/enforce || :
    if [ -f "$r/vendor/etc/selinux/precompiled_sepolicy" ]; then
        /selinux-load "$r/vendor/etc/selinux/precompiled_sepolicy" && echo "SELINUX_POLICY_LOADED" || echo "SELINUX_POLICY_FAILED"
    fi
else
    echo "SELINUX_FS_MOUNT_FAILED"
fi
# Rebind after mounting selinuxfs so the chroot sees its nested mount.
"$bb" mount --rbind /sys "$r/sys"
# Match the pinned image configuration before applying device permissions
# to the ephemeral guest node. Do not edit the Android filesystem.
for rc in allocator.rc hwc3-drm.rc; do
    "$bb" awk '
        $1=="service" {services++}
        $1=="user" {users++; if (NF!=2 || $2!="system") exit 1}
        $1=="group" {groups++; if (NF!=3 || $2!="graphics" || $3!="drmrpc") exit 1}
        END {if (services!=1 || users!=1 || groups!=1) exit 1}
    ' "$r/vendor/etc/init/$rc"
done
"$bb" awk '
    index($1,"/dev/dri/")==1 {
        rules++
        if (NF!=4 || $1!="/dev/dri/*" || $2!="0666" || $3!="root" || $4!="graphics") exit 1
    }
    END {if (rules!=1) exit 1}
' "$r/system/etc/ueventd.rc" "$r"/vendor/etc/ueventd*.rc
echo "PASS image allocator composer system graphics drmrpc DRM 0666"
"$bb" cp /gralloc-ipc /ipc-user "$r/data/"
"$bb" chown 0:1003 /dev/dri/card0
"$bb" chmod 0600 /dev/dri/card0
"$bb" chroot "$r" /data/ipc-user deny
"$bb" chmod 0666 /dev/dri/card0
export LD_LIBRARY_PATH=/apex/com.android.runtime/lib64/bionic:/system/lib64:/vendor/lib64:/vendor/lib64/hw
"$bb" mkdir -p /dev/__properties__
"$bb" cp /property_info /dev/__properties__/property_info
"$bb" chmod 444 /dev/__properties__/property_info
"$bb" cp /property-init "$r/data/property-init"
"$bb" chroot "$r" /data/property-init
 "$bb" chroot "$r" /system/bin/servicemanager > /sm.log 2>&1 &
 smpid=$!
 "$bb" sleep 2
 echo "SERVICE_MANAGER_STARTED pid=$smpid"
 "$bb" cat /sm.log || :
 if ! kill -0 "$smpid" 2>/dev/null; then
   echo "SERVICE_MANAGER_FAILED"
   "$bb" dmesg | "$bb" tail -80
   exit 1
 fi
 "$bb" chroot "$r" /vendor/bin/hw/android.hardware.graphics.allocator-service.minigbm > /allocator.log 2>&1 &
 allocpid=$!
 "$bb" sleep 2
 echo "ALLOCATOR_STARTED pid=$allocpid"
 "$bb" cat /allocator.log || :
 if kill -0 "$allocpid" 2>/dev/null; then echo ALLOCATOR_ALIVE; else echo ALLOCATOR_DEAD; fi
 if kill -0 "$smpid" 2>/dev/null; then echo MANAGER_ALIVE; else echo MANAGER_DEAD; fi
 "$bb" timeout 3 "$bb" chroot "$r" /system/bin/service check android.hardware.graphics.allocator.IAllocator/default && echo SERVICE_CHECK_OK || echo SERVICE_CHECK_FAILED
"$bb" chroot "$r" /data/ipc-user /data/gralloc-ipc
if [ -x /pvr-hal-smoke ]; then
    for file in vulkan.j72s.so libvulkan_powervr_mesa.so libpowervr_rogue.so pvr-hal-smoke libj72t_mapper5.so; do
        "$bb" cp "/$file" "$r/data/$file"
    done
    export LD_LIBRARY_PATH=/data:/apex/com.android.runtime/lib64/bionic:/system/lib64:/vendor/lib64:/vendor/lib64/hw
    "$bb" chroot "$r" /data/ipc-user /data/pvr-hal-smoke
fi
if [ -x /adbe-buffers ]; then
    "$bb" cp /adbe-buffers "$r/data/"
    if [ -f /adbe-diagnostic ]; then
        # Exercise the diagnostic without a card1 before making the VM alias.
        if "$bb" chroot "$r" /data/ipc-user /data/adbe-buffers > /adbe-missing 2>&1; then
            echo "Unexpected success without display card" >&2
            exit 1
        fi
        "$bb" grep -Fq 'ADBE open display card:' /adbe-missing
        echo "PASS ADBE missing display card diagnostic"
    fi
    # The physical probe opens card1. Only the VM has a single card0.
    "$bb" ln -s card0 /dev/dri/card1
    printf 0 > "$r/data/j72t-cache-phase"
    "$bb" chmod 666 "$r/data/j72t-cache-phase"
    (
      phase="$r/data/j72t-cache-phase"
      for i in $("$bb" seq 1 500); do
        [ "$("$bb" cat "$phase")" = 1 ] && break
        "$bb" sleep 0.01
      done
      [ "$("$bb" cat "$phase")" = 1 ] || exit 1
      kill "$allocpid"
      stopped=0
      for i in $("$bb" seq 1 30); do
        result=$("$bb" timeout 1 "$bb" chroot "$r" /system/bin/service check android.hardware.graphics.allocator.IAllocator/default 2>/dev/null || :)
        case "$result" in *": not found") stopped=1; break ;; esac
        "$bb" sleep 0.1
      done
      [ "$stopped" = 1 ] || exit 1
      echo CACHE_ALLOCATOR_STOPPED
      printf 2 > "$phase"
      for i in $("$bb" seq 1 500); do
        [ "$("$bb" cat "$phase")" = 3 ] && break
        "$bb" sleep 0.01
      done
      [ "$("$bb" cat "$phase")" = 3 ] || exit 1
      "$bb" chroot "$r" /vendor/bin/hw/android.hardware.graphics.allocator-service.minigbm > /allocator-restart.log 2>&1 &
      restarted=0
      for i in $("$bb" seq 1 30); do
        result=$("$bb" timeout 1 "$bb" chroot "$r" /system/bin/service check android.hardware.graphics.allocator.IAllocator/default 2>/dev/null || :)
        case "$result" in *": found") restarted=1; break ;; esac
        "$bb" sleep 0.1
      done
      [ "$restarted" = 1 ] || exit 1
      echo CACHE_ALLOCATOR_RESTARTED
      printf 4 > "$phase"
    ) &
    "$bb" chroot "$r" /data/ipc-user /data/adbe-buffers
fi
if [ -x /ipc-flip ]; then
    if [ -f /j72t-vm-fence.ko ]; then
        "$bb" grep -qw 'j72vm.hold=1' /proc/cmdline
        "$bb" insmod /j72t-vm-fence.ko
        [ -c /dev/j72t-vm-fence ]
        "$bb" chown 1000:1003 /dev/j72t-vm-fence
    fi
    "$bb" cp /ipc-flip "$r/data/"
    "$bb" chroot "$r" /data/ipc-user /data/ipc-flip
fi
