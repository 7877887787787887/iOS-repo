#!/usr/bin/env bash
# Offline only. Retain the exact trial kernel, boot arguments and Android pair.
# QEMU virt needs a PCI host driver and its own ext4 partition identity.
set -euo pipefail
umask 077
if [[ ${J72T_VM_VOLUME_GROUPS:-0} != 0 ]]; then
    [[ ${J72T_VM_VOLUME_GROUPS} == 1 && -n ${J72T_VM_FREQ:-} ]] || exit 2
fi
extended=()
limit=385
cores=1
ipad_vm=0
timed_entry=0
recovery=
dual_image=
dual_sha=
observe_recovery=()
case ${1:-} in
    --vm-dual-failure|--vm-dual-timed|--vm-dual-service-failure|--vm-dual-service-timed)
        cores=2
        dual_image=$(realpath -e "$2")
        dual_sha=$3
        [[ $dual_sha =~ ^[0-9a-f]{64}$ ]]
        recovery=$1
        shift 3 ;;
    --vm-failure) recovery=$1; shift ;;
esac
if [[ -n $recovery ]]; then
    timed_entry=1
    observe_recovery=("$recovery")
    [[ $# == 5 || ( $# == 6 && $recovery == --vm-dual-timed ) ]] || {
        echo "Recovery test needs TRIAL PAIR PCI INITRD_SHA VKMS [dual-timed VM vendor]" >&2
        exit 2
    }
    if [[ $recovery == *-failure ]]; then limit=145; fi
    if [[ $recovery == --vm-dual-service-timed ]]; then limit=490; fi
fi
if [[ ${1:-} == --vm-timed-entry ]]; then
    timed_entry=1
    shift
    [[ $# == 5 ]] || { echo "Timed entry needs VKMS and the unchanged vendor" >&2; exit 2; }
fi
if [[ ${1:-} == --vm-entry || ${1:-} == --vm-dual || ${1:-} == --vm-six || ${1:-} == --vm-j72t ]]; then
    if [[ $1 == --vm-j72t ]]; then cores=2; ipad_vm=1; fi
    if [[ $1 == --vm-six ]]; then cores=6; fi
    if [[ $1 == --vm-dual ]]; then cores=2; fi
    shift
    if [[ -n ${J72T_VM_PACKAGE:-} ]]; then
        [[ $# == 5 && $ipad_vm == 1 && -n ${J72T_VM_H4_CHECK:-} &&
           ( -z ${J72T_VM_RESTORE:-} || ${J72T_VM_PACKAGE_DEVICES:-0} == 1 ) && -z ${J72T_VM_SERVICE_KERNEL:-} &&
           ${J72T_VM_SINGLE_CPU:-0} == 0 ]] || exit 2
        timed_entry=1
    else
        [[ $# == 6 ]] || { echo "Entry simulation needs VKMS and the VM vendor" >&2; exit 2; }
    fi
    extended=(--vm-entry)
    limit=2400
    if [[ -n ${J72T_VM_H4_CHECK:-} ]]; then
        limit=110
        if [[ ${J72T_VM_FILES_TEST:-0} == 1 ]]; then limit=160; fi
        if [[ ${J72T_VM_SHORTCUT_TEST:-0} == 1 ]]; then limit=220; fi
        # The optional 37 s recording follows the driver checks. This does
        # not change the 30 s boot measurement or the guest's return timer.
        if [[ ${J72T_VM_RECORD_TOUR:-0} == 1 && -n ${J72T_VM_CLOCK_CANVAS:-} &&
              ( -n ${J72T_VM_AUDIO_WAKE:-} || ${J72T_VM_BOUND_TABLET:-0} == 1 ) &&
              ${J72T_VM_DISPLAY_CYCLE:-0} == 1 ]]; then
            limit=265
        fi
        # Additional gestures run after the measured launcher frame.
        if [[ ${J72T_VM_NAV_TEST:-0} == 1 || ${J72T_VM_SWIPE_TEST:-0} == 1 ]]; then
            limit=170
        fi
    fi
fi
case ${J72T_VM_SINGLE_CPU:-0} in
    0) ;;
    1)
        [[ $ipad_vm == 1 && -n ${J72T_VM_H4_CHECK:-} && ${J72T_VM_INTERACTIVE:-0} == 0 ]] || exit 2
        cores=1
        limit=170
        ;;
    *) exit 2 ;;
esac
[[ $# -ge 4 && $# -le 6 ]] || { echo "Usage: $0 [--vm-entry|--vm-dual|--vm-six|--vm-j72t|--vm-timed-entry] PRIVATE_TRIAL PAIR PCI_MODULE TRUSTED_INITRD_SHA256 [VKMS_MODULE [VM_VENDOR]]" >&2; exit 2; }
if [[ -n ${J72T_VM_ADBE:-} ]]; then
    [[ -n ${J72T_VM_BGRA:-} && ${J72T_VM_INTERACTIVE:-0} == 0 && ! -L $J72T_VM_ADBE ]] || exit 2
    J72T_VM_ADBE=$(realpath -e "$J72T_VM_ADBE")
    export J72T_VM_ADBE
fi
if [[ -n ${J72T_VM_BGRA:-} ]]; then
    [[ ${J72T_VM_MOTION:-0} == 1 && ${J72T_VM_KMS_ALLOCATOR:-0} == 1 && ! -L $J72T_VM_BGRA ]] || exit 2
    J72T_VM_BGRA=$(realpath -e "$J72T_VM_BGRA")
    export J72T_VM_BGRA
fi
if [[ ${J72T_VM_HOLD_DEV:-0} != 0 ]]; then
    [[ ${J72T_VM_HOLD_DEV} == 1 && ${J72T_VM_MOTION:-0} == 1 ]] || exit 2
fi
if [[ ${J72T_VM_SETTINGS:-0} != 0 ]]; then
    [[ ${J72T_VM_SETTINGS} == 1 && ${J72T_VM_MOTION:-0} == 1 ]] || exit 2
fi
if [[ ${J72T_VM_MOTION:-0} != 0 ]]; then
    [[ ${J72T_VM_MOTION} == 1 && $ipad_vm == 1 && ${J72T_VM_HOME:-0} == 1 &&
       -n ${J72T_VM_TOUCH:-} ]] || exit 2
fi
if [[ ${J72T_VM_INTERACTIVE:-0} != 0 ]]; then
    [[ ${J72T_VM_INTERACTIVE} == 1 && $ipad_vm == 1 && ${J72T_VM_HOME:-0} == 1 &&
        -n ${J72T_VM_TOUCH:-} && ${J72T_VM_ACCEL:-tcg} == kvm ]] || exit 2
fi
if [[ -n ${J72T_VM_TOUCH:-} ]]; then
    [[ ${J72T_VM_INPUT:-0} == 1 ]] || exit 2
    J72T_VM_TOUCH=$(realpath -e "$J72T_VM_TOUCH")
    export J72T_VM_TOUCH
fi
if [[ ${J72T_VM_INPUT:-0} != 0 ]]; then
    [[ ${J72T_VM_INPUT} == 1 && $ipad_vm == 1 && -n ${VM_PL061:-} ]] || exit 2
fi
if [[ ${J72T_VM_HOME:-0} != 0 ]]; then
    [[ ${J72T_VM_HOME} == 1 && $ipad_vm == 1 && ${J72T_VM_KMS_ALLOCATOR:-0} == 1 &&
       -n ${VM_DISPLAY_DONOR:-} ]] || exit 2
fi
case ${J72T_VM_KMS_ALLOCATOR:-0} in
    0) ;;
    1) [[ $ipad_vm == 1 ]] || exit 2 ;;
    *) exit 2 ;;
esac
accel=${J72T_VM_ACCEL:-tcg}
case "$accel" in
    tcg) ;;
    kvm)
        [[ $ipad_vm == 1 && $(uname -m) == aarch64 && -r /dev/kvm && -w /dev/kvm ]] ||
            { echo "KVM needs the J72t portrait profile on an ARM64 KVM host" >&2; exit 2; }
        ;;
    *) echo "Unknown J72T_VM_ACCEL" >&2; exit 2 ;;
esac
display=
donor=
wake=()
if [[ -n ${VM_PL061:-} ]]; then
    [[ $cores == 2 || $ipad_vm == 1 ]] || { echo "Wake button requires --vm-dual or the J72t profile" >&2; exit 2; }
    VM_PL061=$(realpath -e "$VM_PL061")
    export VM_PL061
    wake=(-qmp unix:wake.sock,server=on,wait=off)
fi
if [[ $# -ge 5 ]]; then display=$(realpath -e "$5"); fi
if [[ $# == 6 ]]; then donor=$(realpath -e "$6"); fi
if [[ -n ${VM_DISPLAY_DONOR:-} ]]; then
    [[ $ipad_vm == 1 ]] || exit 2
    VM_DISPLAY_DONOR=$(realpath -e "$VM_DISPLAY_DONOR")
    export VM_DISPLAY_DONOR
fi
if [[ -n ${J72T_VM_RESTORE:-} ]]; then
    [[ $ipad_vm == 1 ]] || exit 2
    J72T_VM_RESTORE=$(realpath -e "$J72T_VM_RESTORE")
    export J72T_VM_RESTORE
fi
if [[ -n ${VM_CHUNK_CHECK:-} ]]; then
    [[ $cores == 6 && -n $donor ]] || exit 2
    VM_CHUNK_CHECK=$(realpath -e "$VM_CHUNK_CHECK")
    export VM_CHUNK_CHECK
fi
trial=$(realpath "$1")
pair=$(realpath "$2")
pci=$(realpath "$3")
src=$(dirname "$(realpath "$0")")
if [[ -n ${VM_SWITCH_INPUTS:-} ]]; then
    [[ -n ${ANS_VM_BUILD:-} && -n ${VM_SWITCH_CLANG:-} && $recovery == --vm-dual-* ]] || exit 2
    VM_SWITCH_INPUTS=$(realpath -e "$VM_SWITCH_INPUTS")
    VM_SWITCH_CLANG=$(realpath -e "$VM_SWITCH_CLANG")
    observe_recovery+=(--switch)
fi
if [[ -n ${ANS_VM_BUILD:-} ]]; then
    [[ $recovery == --vm-dual-* ]] || exit 2
    ANS_VM_BUILD=$(realpath -e "$ANS_VM_BUILD")
    export ANS_VM_BUILD
    [[ "$dual_image" == "$ANS_VM_BUILD/arch/arm64/boot/Image.gz" ]] || exit 2
    python3 -B "$src/check-ans-kernel.py" "$ANS_VM_BUILD"
fi
tmp=$(mktemp -d /dev/shm/j72t-staged-XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
if [[ -n ${J72T_VM_LAUNCH_START:-} ]]; then read -r stamp _ < /proc/uptime; echo "H4 host timing stage $stamp"; fi
echo "Private guest: $tmp"
prepared=${J72T_VM_PREPARED:-}
if [[ -n $prepared ]]; then
    [[ ${J72T_VM_SUBMITTED_PCM:-} == active && $accel == kvm && $ipad_vm == 1 &&
       $cores == 2 && -n ${J72T_VM_H4_CHECK:-} && -n ${J72T_VM_PACKAGE:-} ]]
fi
if [[ -n $prepared && $prepared != create ]]; then
    python3 -IB "$src/prepared-h4.py" "$OLDPWD"
    echo "H4 prepared input checks begin"
    cat preparation.log
    echo "H4 prepared input checks end"
    extended+=(--portrait)
    read -r stamp _ < /proc/uptime
    echo "H4 host timing filesystem $stamp"
else
if [[ $prepared == create ]]; then exec 3>&1; exec >preparation.log; fi
mkdir -p extra fs
python3 -B - "$src" "$trial" "$pair" "$pci" "$4" "$display" "$donor" "$cores" "$recovery" "$dual_image" "$dual_sha" "$ipad_vm" <<'PY'
import os, runpy, shutil, sys, uuid
from pathlib import Path
src, trial, pair, pci = map(Path, sys.argv[1:5])
tool = runpy.run_path(str(src / "prepare-return.py"))
c = tool["checks"]
require = c["require"]
sha = tool["sha"]
linux = (trial / "linux").read_bytes()
initrd = (trial / "initrd").read_bytes()
mode = sys.argv[9]
package_home = bool(os.getenv("J72T_VM_PACKAGE"))
if package_home:
    require(not mode and sys.argv[12] == "1" and not sys.argv[7] and sys.argv[8] == "2",
            "Expected packaged portrait H4")
direct_init = os.getenv("J72T_VM_DIRECT_INIT", "0")
bound_launch = os.getenv("J72T_VM_BOUND_LAUNCH", "0")
paired = (package_home and bound_launch == "1" and os.getenv("J72T_VM_PACING") == "check"
          and os.getenv("J72T_VM_FILES_TEST") == "1" and not os.getenv("J72T_VM_FALLBACK_APK"))
driver_probe = (package_home and bound_launch == "1" and os.getenv("J72T_VM_PACING") == "trace"
                and os.getenv("J72T_VM_FILES_TEST") == "1" and not os.getenv("J72T_VM_FALLBACK_APK")
                and bool(os.getenv("J72T_VM_DUAL_DRIVER")))
require(bound_launch in ("0", "1") and (bound_launch == "0" or
        (direct_init == "1" and os.getenv("J72T_VM_PACKAGE_DOTS", "0") == "0"
         and os.getenv("J72T_VM_PRELOAD_GL", "0") == "0" and
         (paired or driver_probe or not os.getenv("J72T_VM_DUAL_DRIVER")))),
        "Bound launch requires direct init without duplicate edits")
require(direct_init in ("0", "1") and (direct_init == "0" or package_home or
        mode == "--vm-dual-service-failure"), "Unexpected direct init profile")
packaged = package_home or (mode == "--vm-dual-service-failure" and
                            (direct_init == "1" or sys.argv[5] == "ea703e58237a08a473065a8c194cfe35e2b49a1d1d61d53c1730de595e138495"))
tablet_package = os.getenv("J72T_VM_BOUND_TABLET", "0")
tap = os.getenv("J72T_VM_TAP")
bounded_pcm = os.getenv("J72T_VM_BOUNDED_PCM", "0")
dma_pcm = os.getenv("J72T_VM_DMA_PCM", "0")
clock_pcm = os.getenv("J72T_VM_CLOCK_PCM", "0")
timing_pcm = os.getenv("J72T_VM_TIMING_PCM", "0")
resume_pcm = os.getenv("J72T_VM_RESUME_PCM", "0")
require(resume_pcm == "0" or (resume_pcm == "1" and timing_pcm == "1"),
        "Resume test requires refill timing")
require(timing_pcm == "0" or (timing_pcm == "1" and clock_pcm == "1"),
        "Refill timing requires clocked DMA")
submitted_pcm = os.getenv("J72T_VM_SUBMITTED_PCM", "0")
require(submitted_pcm == "0" or (submitted_pcm in ("1", "steady", "active") and dma_pcm == "reserve"),
        "Submission tracking requires reserved DMA")
require(dma_pcm != "reserve" or resume_pcm == "1", "Reserved DMA requires timed resume")
require(clock_pcm == "0" or (clock_pcm == "1" and dma_pcm in ("fine", "reserve")),
        "Clock pacing requires fine DMA observation")
require(dma_pcm == "0" or (dma_pcm in ("1", "fine", "reserve") and bounded_pcm == "stream"),
        "DMA observation requires streaming audio")
require(bounded_pcm == "0" or (bounded_pcm in ("1", "repeat", "pattern", "stream") and tap == "packaged-pcm"),
        "Bounded PCM requires the packaged tablet audio profile")
require(tap is None or (tablet_package == "1" and os.getenv("J72T_VM_DISPLAY_CYCLE") == "1" and (
        (tap in ("stock", "aidl", "packaged") and os.getenv("J72T_VM_TAP_DEX") and not os.getenv("J72T_VM_PCM"))
        or (tap == "packaged-pcm" and os.getenv("J72T_VM_PCM") and not os.getenv("J72T_VM_TAP_DEX")))),
        "Expected an isolated tablet audio test")
layer_cache = os.getenv("J72T_VM_LAYER_CACHE", "default")
require(layer_cache == "default" or (layer_cache in ("on", "off") and tablet_package == "1"
        and os.getenv("J72T_VM_REPRIME") == "1" and os.getenv("J72T_VM_DISPLAY_CYCLE") == "1"),
        "Expected the bound tablet display cycle for layer caching")
sf_overlap = os.getenv("J72T_VM_SF_OVERLAP", "0")
require(sf_overlap in ("0", "1") and (sf_overlap == "0" or
        (tablet_package == "1" and os.getenv("J72T_VM_PCM") and os.getenv("J72T_VM_DISPLAY_CYCLE") == "1")),
        "SurfaceFlinger overlap test requires the complete bound PCM guest")
require(tablet_package in ("0", "1"), "Invalid tablet package flag")
tablet_spec = None
if tablet_package == "1":
    require(packaged and paired and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1"
            and os.getenv("J72T_VM_SERVICE_CHECK") == "1" and os.getenv("J72T_VM_CLOCK_CANVAS") == "bound"
            and not any(os.getenv("J72T_VM_" + key) for key in (
                "UI_DRIVER", "DUAL_DRIVER", "HWC_TEST", "CAMERA", "AUDIO_WAKE", "DROPBOX",
                "PRESS", "VIDEO_CODECS", "MEDIA_PROFILE", "SCHEDULER", "FREQ", "EVENT")),
            "Expected the dedicated tablet package test")
    bound_codec = tap in ("packaged", "packaged-pcm")
    tablet_spec = runpy.run_path(str(src / ("h4-tablet-codec.py" if bound_codec else "h4-tablet-package.py")))
    print("VM H4 bound tablet required")
if packaged:
    spec = runpy.run_path(str(src / "bind-h4-dual.py"))
    expected_initrd = spec["DUAL_INITRD"]
    if direct_init == "1":
        expected_initrd = spec["LAUNCH_INITRD" if bound_launch == "1" else "DIRECT_INITRD"]
        if tablet_spec:
            expected_initrd = tablet_spec["INITRD"]
        print("VM only: direct init after verified cleanup")
    require(sys.argv[5] == expected_initrd and sha(linux) == spec["KERNEL"]
            and (package_home or sys.argv[11] == spec["KERNEL"]) and not os.getenv("ANS_VM_BUILD")
            and not os.getenv("VM_SWITCH_INPUTS"), "Expected unmodified dual H4 kernel")
dev = packaged or sha(linux) == tool["DEV_TIMER"]
timer = tool["DEV_TIMER"] if dev else tool["TIMER"]
if packaged:
    timer = spec["KERNEL"]
if dev:
    require(sha((trial / tool["BOARD"]).read_bytes()) == tool["ORCHARD_DTB"], "Orchard DTB mismatch")
hashes, files, needed = c["verify_inputs"](linux, initrd, timer, sys.argv[5])
if packaged:
    expected_pair = spec["LAUNCH"] if bound_launch == "1" else spec["service"]["ADBE"]
    if tablet_spec:
        expected_pair = tablet_spec["PAIR"]
    require(hashes == expected_pair and sha(files["orchard/return"]) == tool["HELPER"]
            and spec["CHECK"] in files["j72t-preinit"], "Unexpected H4 recovery package")
else:
    tool["check_tools"](linux, files["orchard/return"], dev)
require(sha(files["orchard/Image"]) == tool["ORCHARD_IMAGE"] and "orchard/armed" not in files,
        "Unexpected recovery profile")
args = (trial / "required-args.txt").read_bytes()
base = b"rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t nr_cpus=1 j72t_return=300"
trace = b" console=tty0 fbcon=nodefer loglevel=7"
if packaged:
    require(sha(args) == "508ba1bf8f7ca710411518d7ed0c91b3ac5d36da885c87419eff00000033919c",
            "Unexpected H4 command line")
else:
    require(args in [base + suffix + b"\n" for suffix in (b"", trace, trace + b" j72t.usbtrace=1")],
            "Unexpected command line")
Path("args").write_bytes(args)
Path("Image").write_bytes(c["verified_bytes"](linux, timer, "timer"))
if mode and not packaged:
    pins = runpy.run_path(str(src / "bind-pvr-recovery.py"))
    variants = {pins["PVR_INITRD"]: pins["PVR"], pins["XRGB_INITRD"]: pins["XRGB"]}
    require(dev and sys.argv[5] in (pins["BASE_INITRD"], *variants),
            "Expected the USB recovery trial")
    if sys.argv[5] in variants:
        require(hashes["vendor.img"] == variants[sys.argv[5]] and not sys.argv[7],
                "Packaged PowerVR recovery requires the unmodified vendor image")
service_path = os.getenv("J72T_VM_SERVICE_KERNEL")
service_sha = "7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1"
if service_path:
    require(not mode and sys.argv[8] == "2" and sys.argv[12] == "1"
            and os.environ.get("J72T_VM_H4_CHECK") and os.environ.get("J72T_VM_ADBE"),
            "Service kernel requires dual H4 VM")
if mode.startswith("--vm-dual-") or service_path:
    kernel, pin = (service_path, service_sha) if service_path else (sys.argv[10], sys.argv[11])
    dual = c["verified_bytes"](Path(kernel).read_bytes(), pin, "dual timer")
    if service_path or mode.startswith("--vm-dual-service-"):
        require(pin == service_sha
                and dual[56:60] == b"ARMd" and b"420-dual" in dual
                and b"J72t dual timed trial enabled for 420 seconds" in dual,
                "Wrong H4 dual service kernel")
    else:
        require(dual[56:60] == b"ARMd" and b"J72t dual timed trial enabled for 300 seconds" in dual
            and b"300-dual" in dual and b"Linux version 7.3.0-rc1-j72t-android-dev16k " in dual,
            "Wrong dual-CPU test kernel")
    Path("Image").write_bytes(dual)
    if os.getenv("ANS_VM_BUILD"):
        storage = Path("extra/storage")
        storage.mkdir()
        modules = Path(os.environ["ANS_VM_BUILD"]) / "drivers/nvme/host"
        for module in ("nvme-core.ko", "nvme.ko"):
            shutil.copyfile(modules / module, storage / module)
        print("VM only: replacing both storage modules with the paired kernel build")
input_policy = False
wake_policy = os.getenv("J72T_VM_WAKE_POLICY")
if wake_policy:
    require(os.getenv("J72T_VM_SCHEDULER") and os.getenv("J72T_VM_DISPLAY_CYCLE") == "1"
            and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1", "Expected H4 wake trace kernel and display cycle")
if os.getenv("J72T_VM_SCHEDULER"):
    path = Path(os.environ["J72T_VM_SCHEDULER"])
    require(package_home and bound_launch == "1" and not mode and not service_path
            and os.getenv("J72T_VM_H4_CHECK") and os.getenv("J72T_VM_FORMAT_SERVICE")
            and path.is_absolute() and not path.is_symlink() and path.is_file()
            and 0 < path.stat().st_size < 16 << 20, "Expected H4 scheduler VM profile")
    data = path.read_bytes()
    traced = "5cd0c1de28efa01db3d69b5c7b6a2bd1f40b697a82b6676950b8d032ee008545"
    stats = "aee29c8d811224a75d48012c44c612913eb46d6dc6292eb7751ed787a4db6973"
    hid = "74eb93fb6ad71d267483867a526cc1f1db8552ac39cda98f08ce08ff2bd5ce02"
    pin = sha(data)
    require(pin in ("6cc665d2b00e6a77dd1daa7b6195aad537031289bc7875387ec4994f2ea415c7", traced, stats, hid),
            "Unreviewed H4 scheduling kernel")
    variant = c["verified_bytes"](data, pin, "scheduling")
    if wake_policy:
        require(pin in (traced, stats, hid), "Wake labels need the companion tracing kernel")
    input_policy = pin == hid
    if input_policy:
        require(b"J72VM HID read=" in variant and os.getenv("J72T_VM_TOUCH"),
                "Expected the instrumented H4 input kernel")
        print("VM H4 USB HID tracing verified")
    if pin in (stats, hid):
        require(wake_policy and b"J72VM sleep active=" in variant and b"last_resume_reason" in variant,
                "Incomplete wakeup statistics profile")
        print("VM H4 suspend statistics kernel verified")
    if pin in (traced, stats, hid):
        require(b"J72VM wake node=" in variant and b"exiting=%d result=" in variant,
                "Incomplete H4 wake or exit tracing")
        print("VM H4 wake tracing verified")
    require(variant[56:60] == b"ARMd" and b"420-dual" in variant
            and b"J72t dual timed trial enabled for 420 seconds" in variant
            and b"Linux version 7.3.0-rc1-j72t-android-dev16k " in variant
            and b"J72VM sched " in variant, "Wrong H4 scheduling kernel")
    Path("Image").write_bytes(variant)
    print("VM H4 scheduling kernel verified")
Path("guest.gz").write_bytes(initrd)
script = files["j72t-preinit"]
directory = (tablet_spec or c)["image_root"](script, hashes).name
stage_name = (tablet_spec or {}).get("stage_name", c["stage_name"])
require(directory == stage_name(hashes), "Expected staged images")
root = Path("fs") / directory
root.mkdir(mode=0o700)
for name in c["PARTS"]:
    source = pair / name
    require(source.is_file() and not source.is_symlink(), "Expected regular image")
    shutil.copyfile(source, root/name)
    (root/name).chmod(0o400)
    with (root/name).open("rb") as f:
        c["verify_image"](f, hashes[name], name)
if tap in ("packaged", "packaged-pcm"):
    print("VM bound Codec2 initrd verified", sha(initrd))
dual_driver = os.environ.get("J72T_VM_DUAL_DRIVER")
vk_setting = os.environ.get("J72T_VM_DIRECT_VK", "0")
require(vk_setting in ("0", "1") and (vk_setting == "0" or dual_driver),
        "Direct Vulkan requires the two-queue VM driver")
gl_setting = os.environ.get("J72T_VM_PRELOAD_GL", "0")
preload = gl_setting == "1"
require(gl_setting in ("0", "1") and (not preload or (
        vk_setting == "0" and (sys.argv[7] or (package_home and os.getenv("J72T_VM_PACKAGE_DOTS") == "1"
        and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1")) and os.environ.get("J72T_VM_PANEL_PROPS") == "1"
        and os.environ.get("J72T_VM_ADBE"))), "GL preload requires the VM H4 GL profile")
retain = os.environ.get("J72T_VM_RETAIN_SYSTEM", "0")
require(retain in ("0", "1") and (retain == "0" or ((sys.argv[7] or package_home) and os.environ.get("J72T_VM_H4_CHECK"))),
        "Expected automated H4 VM retention test")
trace_cpu = os.environ.get("J72T_VM_CPU_TRACE", "0")
require(trace_cpu in ("0", "1") and (trace_cpu == "0" or (
        sys.argv[7] and os.environ.get("J72T_VM_H4_CHECK") and os.environ.get("J72T_VM_ADBE"))),
        "CPU trace requires the disposable H4 VM")
cache = os.environ.get("J72T_VM_CACHE_LAYERS", "0")
require(cache in ("0", "1") and (cache == "0" or preload), "Layer caching requires H4 early GL")
compiled = os.environ.get("J72T_VM_SETTINGS_ART")
if compiled is not None:
    require(compiled and sys.argv[7] and os.environ.get("J72T_VM_SETTINGS") == "1"
            and os.environ.get("J72T_VM_H4_CHECK"), "Expected automated Settings VM")
if dual_driver:
    print("VM only: testing the CPU driver with two-queue support")
    if package_home:
        require(((preload and os.getenv("J72T_VM_FALLBACK_APK")) or paired or driver_probe)
                and retain == "1" and direct_init == "1", "Expected packaged H4 comparison profile")
    require((sys.argv[7] or package_home) and os.environ.get("J72T_VM_PANEL_PROPS") == "1"
            and os.environ.get("J72T_VM_ADBE"), "Expected a VM H4 panel")
no_anim = os.getenv("J72T_VM_NO_ANIM", "0")
require(no_anim in ("0", "1"), "Invalid VM animator option")
service_check = os.getenv("J72T_VM_SERVICE_CHECK", "0")
require(service_check in ("0", "1"), "Invalid VM service check option")
power_probe = os.getenv("J72T_VM_POWER")
lights = os.getenv("J72T_VM_LIGHTS", "0")
require(lights in ("0", "1") and (lights == "0" or power_probe), "VM lights require VM power")
cycle = os.getenv("J72T_VM_DISPLAY_CYCLE", "0")
require(cycle in ("0", "1") and (cycle == "0" or (lights == "1" and os.getenv("VM_PL061"))),
        "VM display cycle requires the combined fixture and GPIO button")
if power_probe:
    require(service_check == "1" and sys.argv[12] == "1", "VM power requires H4 service checks")
    power_path = Path(power_probe)
    require(power_path.is_absolute() and power_path.is_file() and not power_path.is_symlink()
            and power_path.stat().st_size < 1048576, "Invalid VM power module path")
    power_module = power_path.read_bytes()
    expected_power = ("25ceb5b5b238375dfbef584d73cd1575608f8b908db0da3e1b10bfc305e3b47a"
                      if lights == "1" else "12052411058446c7540e9f0a3527f89a041b5077b15e94ca9af31dd7eda9d661")
    if cycle == "1":
        expected_power = "4649c5f0617bcf98d9be2be8c9f05b74e53917da8fd8c00027bd256a54d044ae"
        print("VM display cycle required")
        if tablet_spec:
            print("VM wake buttons required")
        print("VM wake frame after restore required")
    require(sha(power_module) == expected_power,
            "Unexpected QEMU power module")
    print("VM synthetic power required")
    if lights == "1":
        import subprocess
        maximum = subprocess.check_output(["fdtget", "-t", "u", str(trial / "s8003-j72t.dtb"),
                                           "/soc/backlight@20e200080", "max-brightness"])
        require(maximum.strip() == b"1973", "Unexpected J72t backlight range")
        print("VM virtual backlight required")
if service_check == "1":
    require(no_anim == "1" and paired and os.getenv("J72T_VM_SHORTCUT_TEST") == "1"
            and os.getenv("J72T_VM_APP_CANVAS") and os.getenv("J72T_VM_CLASSIC_TOUCH"),
            "Service timing requires the reduced-motion Canvas and classic touch guest")
    if os.getenv("J72T_VM_NATIVE_SCAN") == "1":
        print("VM native log marker search required")
    print("VM startup services required")
    print("VM Launcher3 input focus required")
if no_anim == "1":
    require(((not package_home and sys.argv[7]) or (paired and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1"))
            and os.environ.get("J72T_VM_H4_CHECK"), "Expected automated H4 motion trial")
    print("VM animator setting check required")
check_motion = os.getenv("J72T_VM_CHECK_MOTION", "0")
require(check_motion in ("0","1") and (check_motion == "0" or
        (no_anim == "1" and os.getenv("J72T_VM_BOUND_TABLET") == "1")),
        "Expected a reduced-motion tablet VM")
if check_motion == "1":
    print("VM window and transition readback required")
package_overlay = os.environ.get("J72T_VM_FALLBACK_APK") if package_home else None
pacing = os.getenv("J72T_VM_PACING", "off")
app_art = os.getenv("J72T_VM_APP_ART")
sf_trace = os.getenv("J72T_VM_SF_TRACE")
server_art = os.getenv("J72T_VM_SERVER_ART")
shadow = os.getenv("J72T_VM_LAUNCHER_SHADOW")
style = os.getenv("J72T_VM_TABLET_STYLE")
diagnostic = (pacing == "trace" and package_home and os.getenv("J72T_VM_FILES_TEST") == "1"
              and not package_overlay)
static_progress = os.getenv("J72T_VM_STATIC_PROGRESS")
cpu_icons = os.getenv("J72T_VM_CPU_ICONS", "0")
canvas = os.getenv("J72T_VM_LAUNCHER_CANVAS", "0")
require(canvas in ("0", "1") and (canvas == "0" or cpu_icons == "1"),
        "Launcher Canvas requires CPU icon shadows")
require(cpu_icons in ("0", "1") and (cpu_icons == "0" or (
        style and paired and not dual_driver and (static_progress is None or canvas == "1"))),
        "CPU icon test requires the styled bound H4 control")
app_canvas = os.getenv("J72T_VM_APP_CANVAS")
pinch = os.getenv("J72T_VM_PINCH_TEST", "0")
camera = os.getenv("J72T_VM_CAMERA")
if camera is not None:
    require(cycle == "1" and app_canvas and pinch == "0" and Path(camera).is_absolute(),
            "Camera2 requires classic Canvas with the display cycle")
    print("VM Camera2 required")
if app_canvas is not None:
    require(canvas == "1" and paired and static_progress and Path(app_canvas).is_absolute(),
            "App Canvas needs the static Canvas H4 profile")
shortcuts = os.getenv("J72T_VM_SHORTCUT_TEST", "0")
require(shortcuts in ("0", "1") and (shortcuts == "0" or
        (canvas == "1" and os.getenv("J72T_VM_NAV_TEST", "0") == "0"
         and os.getenv("J72T_VM_SWIPE_TEST", "0") == "0")), "Shortcut test requires a Canvas app guest")
require(pinch in ("0", "1") and (pinch == "0" or (
    os.getenv("J72T_VM_CLASSIC_TOUCH") and canvas == "1" and shortcuts == "1"
    and static_progress and paired)), "Pinch needs the Z2 launcher shortcut test")
if static_progress is not None:
    require(style and paired and not dual_driver and Path(static_progress).is_absolute(),
            "Static progress requires the styled bound H4 control")
if style is not None:
    require(shadow is None and bound_launch == "1" and (paired or diagnostic),
            "Use tablet style only on a dedicated bound H4 app comparison")
    shadow = style
if shadow is not None:
    require((paired or diagnostic) and (not dual_driver or style is not None) and sf_trace is None
            and app_art is None and server_art is None
            and Path(shadow).is_absolute(), "Launcher comparison requires the bound H4 app profile")
server_trace = os.getenv("J72T_VM_SERVER_TRACE", "0")
require(server_trace in ("0", "1") and (server_trace == "0" or server_art),
        "System server tracing requires the ART comparison")
if server_art is not None:
    require(paired and not dual_driver and sf_trace is None and app_art is None and
            (server_art == "baseline" or Path(server_art).is_absolute()),
            "System server test requires the unmodified bound H4 app profile")
server_filter = ("speed-profile" if server_art == "baseline" else "speed") if server_art else None
if sf_trace is not None:
    require(paired and not dual_driver and app_art is None and sf_trace in ("enabled", "disabled"),
            "Compositor comparison requires the packaged H4 app and graphics profile")
if app_art is not None:
    require(paired and not dual_driver and
            (app_art == "baseline" or Path(app_art).is_absolute()),
            "Additional ART requires the unmodified H4 graphics and app comparison")
require(pacing == "off" or (pacing in ("trace", "check") and package_home and retain == "1"
        and os.getenv("J72T_VM_BOUND_LAUNCH") == "1" and os.getenv("J72T_VM_SETTINGS_TEST") == "1"
        and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1"), "Expected bound H4 Settings test")
if package_overlay is not None:
    require(package_overlay and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1"
            and os.getenv("J72T_VM_SETTINGS_TEST") == "1",
            "Packaged overlay requires the adapted Settings test")
if package_home and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1":
    prepare = runpy.run_path(str(src / "staged-software-display.py"))["prepare"]
    manifest = prepare(root / "vendor.img", Path(os.environ["VM_DISPLAY_DONOR"]).parent / "vm-vendor.img",
                       files["images.sha256"], display_donor=os.environ["VM_DISPLAY_DONOR"],
                       kms_allocator=True, home=True, tablet=True, motion=True,
                       adbe=os.environ["J72T_VM_ADBE"], panel_props=True, packaged=True, dual_driver=dual_driver,
                       retain_system=retain == "1", fallback=package_overlay,
                       settings_probe=bool(package_overlay) or pacing != "off", pacing=pacing,
                       app_art=app_art, sf_trace=sf_trace,
                       server_probe=server_filter if server_trace == "1" else None, tablet_style=style is not None,
                       static_progress=static_progress, reduced_motion=no_anim == "1", service_check=service_check == "1",
                       power_probe=bool(power_probe), lights_probe=lights == "1",
                       sf_phase=os.getenv("J72T_VM_SF_PHASE"),
                       tour_trace=os.getenv("J72T_VM_TOUR_TRACE"),
                       hwc_predict=os.getenv("J72T_VM_HWC_PREDICT"),
                       layer_cache=layer_cache, sf_overlap=sf_overlap == "1", check_motion=check_motion == "1",
                       sleep_audit=tablet_package == "1" and cycle == "1",
                       tap=tap, tap_dex=os.getenv("J72T_VM_TAP_DEX"),
                       bounded_pcm=bounded_pcm != "0", repeat_pcm=bounded_pcm in ("repeat", "pattern", "stream"),
                       pattern_pcm=bounded_pcm in ("pattern", "stream"), stream_pcm=bounded_pcm == "stream",
                       dma_pcm=None if dma_pcm == "0" else dma_pcm, clock_pcm=clock_pcm == "1",
                       submitted_pcm=submitted_pcm != "0", steady_pcm=submitted_pcm in ("steady", "active"),
                       active_pcm=submitted_pcm == "active",
                       reprime_pcm=os.getenv("J72T_VM_REPRIME") == "1",
                       six_burst=os.getenv("J72T_VM_SIX_BURST") == "1",
                       timing_pcm=timing_pcm == "1", resume_pcm=resume_pcm == "1",
                       pcm_probe=os.getenv("J72T_VM_PCM"), video_probe=os.getenv("J72T_VM_VIDEO_PROBE"),
                       layer_probe=os.getenv("J72T_VM_LAYERS") == "1",
                       ui_sample=os.getenv("J72T_VM_UI_SAMPLE") == "1", ui_driver=os.getenv("J72T_VM_UI_DRIVER"),
                       composer=os.getenv("J72T_VM_HWC_TEST"),
                       ui_control=os.getenv("J72T_VM_UI_CONTROL") == "1",
                       ui_timing=os.getenv("J72T_VM_UI_TIMING") == "1",
                       ui_geometry=os.getenv("J72T_VM_UI_GEOMETRY") == "1",
                       ui_spin=os.getenv("J72T_VM_UI_SPIN") == "1",
                       yv12=os.getenv("J72T_VM_YV12"), format_service=os.getenv("J72T_VM_FORMAT_SERVICE"),
                       wake_policy=wake_policy, input_policy=input_policy,
                       volume_groups=os.getenv("J72T_VM_VOLUME_GROUPS") == "1")
    if tablet_spec:
        require(style and app_canvas and canvas == "1" and pinch == "0" and not server_filter
                and c["manifest"](manifest)["system.img"] == tablet_spec["PAIR"]["system.img"],
                "Unexpected bound tablet system edits")
        with (root / "system.img").open("rb") as stream:
            c["verify_image"](stream, tablet_spec["PAIR"]["system.img"], "VM-only system.img")
        print("VM H4 bound tablet unchanged system verified")
        print("VM only: software Canvas apps Settings and DocumentsUI")
        print("VM DeskClock main activity software Canvas verified")
        print("VM software press feedback verified")
        print("VM only: Launcher3 tablet Canvas with matched ART")
    elif shadow is not None:
        experiment = runpy.run_path(str(src / ("h4-tablet-style.py" if style else "h4-launcher-shadow.py")))
        require(hashes["system.img"] == experiment["art"]["SYSTEM"], "Wrong launcher baseline")
        method = "stage_canvas" if canvas == "1" else "stage_cpu_icons" if cpu_icons == "1" else "stage"
        if pinch == "1":
            method = "stage_pinch"
            print("VM pinch header required")
        updated = experiment[method](root / "system.img", Path(shadow))
        if app_canvas:
            apps = runpy.run_path(str(src / "h4-app-canvas.py"))
            updated = apps["stage"](root / "system.img", Path(app_canvas), pinch=pinch == "1")
            print("VM only: software Canvas apps Settings and DocumentsUI")
            if camera:
                guard = runpy.run_path(str(src / "h4-camera.py"))
                updated = guard["stage"](root / "system.img", Path(camera))
                if os.getenv("J72T_VM_AUDIO_WAKE"):
                    require(os.getenv("J72T_VM_PCM"), "Wake test requires PCM")
                    wake = runpy.run_path(str(src / "h4-audio-wake.py"))
                    updated = wake["stage"](root / "system.img", Path(os.environ["J72T_VM_AUDIO_WAKE"]))
            if os.getenv("J72T_VM_CLOCK_CANVAS"):
                clock = runpy.run_path(str(src / "h4-clock-canvas.py"))
                updated = clock["stage"](root / "system.img", Path(os.environ["J72T_VM_CLOCK_CANVAS"]),
                                         bool(os.getenv("J72T_VM_AUDIO_WAKE")))
                if os.getenv("J72T_VM_VIDEO_CODECS"):
                    require(os.getenv("J72T_VM_AUDIO_WAKE") and not os.getenv("J72T_VM_MEDIA_PROFILE")
                            and not os.getenv("J72T_VM_CODEC_USAGE"), "Expected one combined codec mode")
                    video_codecs = runpy.run_path(str(src / "h4-video-codecs.py"))
                    updated = video_codecs["stage"](root / "system.img", Path(os.environ["J72T_VM_VIDEO_CODECS"]))
                elif os.getenv("J72T_VM_MEDIA_PROFILE"):
                    require(os.getenv("J72T_VM_AUDIO_WAKE"), "Media test requires combined guest")
                    media = runpy.run_path(str(src / "h4-media-profile.py"))
                    updated = media["stage"](root / "system.img", Path(os.environ["J72T_VM_MEDIA_PROFILE"]))
                    if os.getenv("J72T_VM_CODEC_USAGE"):
                        codec = runpy.run_path(str(src / "h4-codec-usage.py"))
                        updated = codec["stage"](root / "system.img", os.environ["J72T_VM_CODEC_USAGE"])
        if os.getenv("J72T_VM_DROPBOX"):
            require(input_policy and os.getenv("J72T_VM_VIDEO_CODECS") and os.getenv("J72T_VM_CLOCK_CANVAS")
                    and os.getenv("J72T_VM_AUDIO_WAKE") and camera, "Missing H4 readiness prerequisites")
            updated = wake["stage_ready"](root / "system.img", Path(os.environ["J72T_VM_DROPBOX"]))
        if os.getenv("J72T_VM_PRESS"):
            require(canvas == "1" and pinch != "1" and os.getenv("J72T_VM_DROPBOX")
                    and os.getenv("J72T_VM_VOLUME_GROUPS") == "1", "Unexpected press feedback profile")
            feedback = runpy.run_path(str(src / "h4-press.py"))
            immediate = os.getenv("J72T_VM_IMMEDIATE") == "1"
            if immediate:
                require(os.getenv("J72T_VM_HWC_TEST") and os.getenv("J72T_VM_DISPLAY_CYCLE") == "1",
                        "Immediate taskbar requires the display-cycle composer trial")
            updated = feedback["stage"](root / "system.img", Path(os.environ["J72T_VM_PRESS"]),
                                        immediate=immediate)
            if os.getenv("J72T_VM_EVENT_LOOKUP") == "1":
                require(immediate and os.getenv("J72T_VM_EVENT") and os.getenv("J72T_VM_INIT_LOG") == "1",
                        "Missing BootReceiver observer")
                updated = runpy.run_path(str(src / "h4-boot-event.py"))["stage"](root / "system.img")
        manifest = manifest.replace(hashes["system.img"].encode(), updated.encode())
        require(c["manifest"](manifest)["system.img"] == updated, "Missing launcher image pin")
        with (root / "system.img").open("rb") as stream:
            c["verify_image"](stream, updated, "VM-only system.img")
        print("VM only: Launcher3 tablet Canvas with matched ART" if canvas == "1" else
              "VM only: Launcher3 tablet software shadows with matched ART" if cpu_icons == "1" else
              "VM only: Launcher3 tablet style with matched ART" if style else
              "VM only: Launcher3 software white shadow with matched ART")
    if server_filter:
        if server_filter == "speed" or server_trace == "1":
            art_api = runpy.run_path(str(src / "h4-app-art.py"))
            require(hashes["system.img"] == art_api["SYSTEM"], "Wrong system server baseline")
            updated = art_api["SYSTEM"]
            if server_filter == "speed":
                updated = art_api["stage"](root / "system.img", Path(server_art), server=True)
            if server_trace == "1":
                updated = art_api["verbose_server"](root / "system.img", updated)
            manifest = manifest.replace(hashes["system.img"].encode(), updated.encode())
            require(c["manifest"](manifest)["system.img"] == updated, "Missing server ART image pin")
            with (root / "system.img").open("rb") as stream:
                c["verify_image"](stream, updated, "VM-only system.img")
        print("VM system server image " + server_filter)
        if server_trace == "1":
            print("VM diagnostic system server " + server_filter + " required")
    if sf_trace == "disabled":
        helpers = runpy.run_path(str(src / "responsive-images.py"))
        updated = helpers["vm_sf_trace_off"](root / "system.img")
        manifest = manifest.replace(hashes["system.img"].encode(), updated.encode())
        require(c["manifest"](manifest)["system.img"] == updated, "Missing SF experiment pin")
        with (root / "system.img").open("rb") as stream:
            c["verify_image"](stream, updated, "VM-only system.img")
        print("VM only: SurfaceFlinger transaction tracing disabled in system.img")
    if sf_trace:
        print("VM SF tracing " + sf_trace + " required")
    if app_art and app_art != "baseline":
        extra_art = runpy.run_path(str(src / "h4-app-art.py"))
        require(hashes["system.img"] == extra_art["SYSTEM"], "Wrong precompile baseline")
        updated = extra_art["stage"](root / "system.img", Path(app_art))
        manifest = manifest.replace(hashes["system.img"].encode(), updated.encode())
        require(c["manifest"](manifest)["system.img"] == updated, "Missing app ART image pin")
        with (root / "system.img").open("rb") as stream:
            c["verify_image"](stream, updated, "VM-only system.img")
        print("VM only: seven precompiled apps with unchanged VDEX")
    if os.getenv("J72T_VM_PACKAGE_DOTS") == "1":
        helpers = runpy.run_path(str(src / "responsive-images.py"))
        updated = runpy.run_path(str(src / "vm-boot-dots.py"))["install"](
            root / "system.img", helpers["digest"], 2, packaged=True)
        if preload:
            helpers["update"](root / "system.img", "/system/build.prop", "system_file",
                              "8222f749328efe1d9d4bcbc4968e72aded8d79293f798d5319925e6a95acb2e8",
                              helpers["early_gl"], mode="0600")
            updated = helpers["digest"](root / "system.img")
            print("VM only: packaged early GL preload requested")
        manifest = manifest.replace(hashes["system.img"].encode(), updated.encode())
        with (root / "system.img").open("rb") as stream:
            c["verify_image"](stream, c["manifest"](manifest)["system.img"], "VM-only system.img")
        print("VM only: packaged Android with boot dots", updated)
    Path("extra/images.sha256").write_bytes(manifest)
    with (root / "vendor.img").open("rb") as stream:
        c["verify_image"](stream, c["manifest"](manifest)["vendor.img"], "VM-only vendor.img")
if sys.argv[7]:
    require(dev and sys.argv[6], "Software graphics requires VKMS")
    prepare = runpy.run_path(str(src / "staged-software-display.py"))["prepare"]
    manifest = prepare(root / "vendor.img", Path(sys.argv[7]), files["images.sha256"],
                       display_donor=os.environ.get("VM_DISPLAY_DONOR"),
                       kms_allocator=os.environ.get("J72T_VM_KMS_ALLOCATOR") == "1",
                       home=os.environ.get("J72T_VM_HOME") == "1",
                       tablet=bool(os.environ.get("J72T_VM_TOUCH")),
                       interactive=os.environ.get("J72T_VM_INTERACTIVE") == "1",
                       motion=os.environ.get("J72T_VM_MOTION") == "1",
                       adbe=os.environ.get("J72T_VM_ADBE"),
                       panel_props=os.environ.get("J72T_VM_PANEL_PROPS") == "1",
                       dual_driver=dual_driver,
                       cpu_trace=trace_cpu == "1", retain_system=retain == "1",
                       fallback=os.environ.get("J72T_VM_FALLBACK_APK"),
                       settings_probe=bool(compiled and os.environ.get("J72T_VM_SETTINGS_TEST") == "1"),
                       reduced_motion=os.environ.get("J72T_VM_NO_ANIM") == "1")
    if os.environ.get("J72T_VM_MOTION") == "1":
        helpers = runpy.run_path(str(src / "responsive-images.py"))
        require(hashes["system.img"] == helpers["SYSTEM"], "Unexpected VM system")
        updated = helpers["regular_back"](root / "system.img")
        if os.environ.get("J72T_VM_SETTINGS") == "1":
            updated = helpers["vm_settings"](root / "system.img", Path(os.environ["VM_DISPLAY_DONOR"]) / "Settings.apk",
                                             compiled=Path(compiled) if compiled else None)
            if compiled:
                print("VM only: verified guarded Settings ARM64 odex and vdex")
            print("VM only: guard missing Bluetooth hearing aid controller")
        if os.environ.get("J72T_VM_BGRA"):
            updated = helpers["vm_bgra"](root / "system.img", Path(os.environ["J72T_VM_BGRA"]))
            print("VM only: J72t ARM64 BGRA SurfaceFlinger, virtual display and allocator")
        if os.environ.get("J72T_VM_DOTS"):
            require(os.environ.get("J72T_VM_ADBE"), "Expected ADBE trial")
            updated = runpy.run_path(str(src / "vm-boot-dots.py"))["install"](root / "system.img", helpers["digest"],
                int(os.environ["J72T_VM_DOTS"]), compiled=bool(compiled))
        if os.environ.get("J72T_VM_PANEL_PROPS") == "1":
            require(os.environ.get("J72T_VM_ADBE"), "Expected ADBE panel profile")
            direct_vk = vk_setting == "1"
            updated = helpers["panel_properties"](root / "system.img", direct_vk=direct_vk, preload=preload,
                                                  cache_layers=cache == "1")
            if cache == "1":
                print("VM only: requested SurfaceFlinger layer caching")
            if preload:
                print("VM only: requested early HWUI GL context preload")
            print("VM only: H4 compositor with", "Skia Vulkan HWUI" if direct_vk else "Skia GL HWUI")
        fix = (src / "trace-dev-detach.sh").read_bytes().replace(b"\r\n", b"\n")
        require(sha(fix) == "961ec6043638a2ae07f6057935e5acab1c643afeec3c9a6fe16e00c43c273b79",
                "Unknown devtmpfs cleanup")
        cleanup = b'"$bb" umount /proc\n"$bb" umount /sys\n"$bb" umount /dev\n'
        require(script.count(cleanup) == 1, "Unexpected VM mount sequence")
        if os.environ.get("J72T_VM_HOLD_DEV") == "1":
            fix = b"exec 7</dev/null\n" + fix + b"exec 7<&-\n"
            print("VM only: hold an open /dev descriptor across cleanup")
        script = script.replace(cleanup, fix + b'"$bb" umount /proc\n"$bb" umount /sys\n')
        manifest = manifest.replace(hashes["system.img"].encode(), updated.encode())
        require(c["manifest"](manifest)["system.img"] == updated, "Missing VM system pin")
        print("VM: regular Back navigation, system SHA-256", updated)
    Path("extra/images.sha256").write_bytes(manifest)
    with (root / "vendor.img").open("rb") as f:
        c["verify_image"](f, c["manifest"](manifest)["vendor.img"], "VM-only vendor.img")
if os.environ.get("VM_CHUNK_CHECK"):
    import hashlib, struct
    helper = Path(os.environ["VM_CHUNK_CHECK"]).read_bytes()
    require(sha(helper) == "f9003dae8e7ff016bf81255285a48b72ac8cb023cf525b224f558edadf71c78d",
            "Wrong VM image checker")
    check = b"/bin/verify-images /images.sha256"
    require(script.count(check) == 1, "Unexpected verifier")
    script = script.replace(check, b"/verify-vm-chunks")
    Path("extra/verify-vm-chunks").write_bytes(helper)
    Path("extra/verify-vm-chunks").chmod(0o755)
    with Path("extra/vm-chunks").open("xb") as output:
        for name in ("system.img", "vendor.img"):
            full = hashlib.sha256()
            with (root/name).open("rb") as image:
                output.write(struct.pack("<Q", os.fstat(image.fileno()).st_size))
                while data := image.read(32 << 20):
                    full.update(data)
                    output.write(hashlib.sha256(data).digest())
            require(full.hexdigest() == c["manifest"](manifest)[name], "Changed VM image")
    print("VM only: six SHA-256 workers verifying all image ranges")
u = uuid.uuid4()
Path("uuid").write_text(str(u))
Path("extra/omarchy.uuid.sha256").write_text(sha(u.bytes)+"\n")
require(pci.is_file() and not pci.is_symlink(), "Expected a local PCI host module")
shutil.copyfile(pci, "extra/pci-host-generic.ko")
hook = b'    "$bb" insmod /storage/nvme-core.ko'
require(script.count(hook) == 1, "Unknown preinit storage hook")
# Keep /dev free for the first-stage unmount. An exec redirect to
# /dev/kmsg here would pin devtmpfs and produce a spurious EBUSY.
script = script.replace(hook, b'    "$bb" insmod /pci-host-generic.ko\n'+hook)
if sys.argv[6]:
    vkms = Path(sys.argv[6])
    require(dev and vkms.is_file() and vkms.name == "vkms.ko", "Expected development VKMS module")
    data = vkms.read_bytes()
    if mode == "--vm-dual-service-failure" and packaged and sha(data) == (
            "ad08da87c17c9432e673c81bd472b041ed0f77a23221190abb1a4066ba08d1eb"):
        # The H4 preview module rejects probe without this reserved region,
        # even in a recovery guest which never reads the preview.
        Path("recovery-preview").touch()
    if sys.argv[12] == "1":
        interactive = os.environ.get("J72T_VM_INTERACTIVE") == "1"
        if interactive:
            require(sha(data) == "258f27fc7b07b2ec7c32192114259d3829df8a6c9317b5260a9786465ba13483",
                    "Expected the 768x1024 VKMS module")
            Path("preview-enabled").touch()
        elif os.environ.get("J72T_VM_ADBE"):
            profiles = {"f7bd3a068be5f93e105d9277d17547a10caa3dc64206a4e3d84e499bc265b7ea": "XR24",
                        "ad08da87c17c9432e673c81bd472b041ed0f77a23221190abb1a4066ba08d1eb": "XR24+AR24"}
            require(sha(data) in profiles, "Expected single-plane ADBE test VKMS")
            Path("preview-enabled").touch()
            Path("adbe-preview").touch()
            print("VM only: J72t ADBE userspace, simulated", profiles[sha(data)], "plane at 1536x2048")
        elif sha(data) == "27e41d83928cbdc7a405abb10d1306cdd147bc8ce1e31dd4ecd66b6cf42828f2":
            Path("preview-enabled").touch()
        else:
            require(sha(data) == "e14d94edb5c3fbad387c86946dc97b11cef42de9694b0b0a2b97ca3277eb3822",
                    "Expected reviewed portrait-only VKMS")
        require(((int.from_bytes(Path("Image").read_bytes()[24:32], "little") >> 1) & 3) == 2,
                "Expected 16 KiB pages")
        if package_home:
            import subprocess
            subprocess.run(["debugfs", "-R", "dump /build.prop build.prop", str(root/"vendor.img")],
                           check=True)
        expected = b"ro.sf.lcd_density=160" if interactive else b"ro.sf.lcd_density=320"
        require(expected in Path("build.prop").read_bytes().splitlines(), "Wrong guest density")
    require(b"vermagic=7.3.0-rc1-j72t-android-dev16k " in data and b"name=vkms\0" in data,
            "Wrong display module")
    Path("extra/vkms.ko").write_bytes(data)
    script = script.replace(hook, b'    "$bb" insmod /vkms.ko\n'+hook)
if sys.argv[8] in ("2", "6") or sys.argv[12] == "1":
    import os
    if os.environ.get("VM_PL061"):
        data = Path(os.environ["VM_PL061"]).read_bytes()
        require(sha(data) == "38f54b9f25fc8ba3085c7072488cf215a52c71816bbdda4232a343509e11f40c",
                "Unexpected virtual button driver")
        require(b"vermagic=7.3.0-rc1-j72t-android-dev16k " in data and b"name=gpio_pl061\0" in data,
                "Wrong QEMU GPIO module")
        Path("extra/gpio-pl061.ko").write_bytes(data)
        script = script.replace(hook, b'    "$bb" insmod /gpio-pl061.ko\n'+hook)
if sys.argv[8] in ("2", "6") and not packaged:
    require(dev and (sys.argv[7] or mode.startswith("--vm-dual-")), "Unexpected dual guest")
    cpu_guard = b'cat /sys/devices/system/cpu/possible)" = 0 ]'
    require(script.count(cpu_guard) == 1, "Unexpected CPU guard")
    script = script.replace(cpu_guard, cpu_guard.replace(b"= 0 ]", b"= 0-1 ]" if sys.argv[8] == "2" else b"= 0-5 ]"))
if sys.argv[12] == "1":
    if os.environ.get("J72T_VM_PCM"):
        import subprocess
        pcm = Path(os.environ["J72T_VM_PCM"])
        # The camera fixture replaces a system APK. Only the independently
        # verified tablet package can exercise PCM without that fixture.
        require(paired and cycle == "1" and (camera or tablet_spec) and service_check == "1" and
                pcm.is_absolute() and pcm.is_file() and not pcm.is_symlink() and pcm.stat().st_size < 1048576,
                "PCM requires a private combined H4 guest")
        pcm_pin = ("09d6ed358392e7608bcaf4655424effae74bdc1b7a210afe2c1230617d7ca7e8" if bounded_pcm != "0"
                   else "23429561d7346b9f75aad9a6c7e658850d435c3ccb53257d458150deee537972")
        if timing_pcm == "1":
            pcm_pin = runpy.run_path(str(src / "check-h4-pcm.py"))["TIMING_MODULE"]
        elif dma_pcm != "0":
            pcm_pin = "05824c482999cc2c861d1d20933274d19dc7daeb57895232e3c09b9b5bc62dfa"
        elif bounded_pcm == "stream":
            pcm_pin = "01e27953d2a11bc922e6499b6f8da972d7116950eb718b5f53e3c0b29b3a6324"
        elif bounded_pcm == "pattern":
            pcm_pin = "c40cc2c2362a6769db4f0c835e90654ae8c70f8fcffc60da352adb0387d40cb5"
        for name, pin in (
                ("snd-timer.ko", "259a49077d2f81a3bbd8840117fa472ce4bd31217e74d9d9ecde768474c60e98"),
                ("snd-pcm.ko", "c4316c2d00fd9ea40365e4045b4c553e6b673936a09e79399e233f070714b4fb"),
                ("j72t-vm-pcm.ko", pcm_pin)):
            data = pcm.read_bytes() if name == "j72t-vm-pcm.ko" else subprocess.check_output(
                ["debugfs", "-R", "cat /lib/modules/" + name, pair / "vendor.img"])
            require(sha(data) == pin and b"vermagic=7.3.0-rc1-j72t-android-dev16k " in data,
                    "Unexpected audio module " + name)
            (Path("extra") / name).write_bytes(data)
            script = script.replace(hook, b'    "$bb" insmod /' + name.encode() + b'\n' + hook)
        if tablet_spec:
            print("VM tablet PCM without camera replacement required")
        print("VM silent PCM required")
    if os.getenv("J72T_VM_FREQ"):
        module = Path(os.environ["J72T_VM_FREQ"])
        require(input_policy and paired and cycle == "1" and camera and os.getenv("J72T_VM_DROPBOX")
                and os.getenv("J72T_VM_SPLIT_CPUS") == "1" and service_check == "1"
                and module.is_absolute() and module.is_file() and not module.is_symlink()
                and module.stat().st_size < 1048576, "Expected a paired H4 KVM CPU test")
        data = module.read_bytes()
        require(sha(data) == "ee7d44a8b2e3a3f5d00abdbf8ad7e30a9b56ded7e7074eda7d3cfc94eba42508"
                and b"vermagic=7.3.0-rc1-j72t-android-dev16k " in data, "Unexpected VM frequency module")
        Path("extra/j72t-vm-freq.ko").write_bytes(data)
        script = script.replace(hook, b'    "$bb" insmod /j72t-vm-freq.ko\n' + hook)
        print("VM fixed policy module staged")
        if os.getenv("J72T_VM_EVENT"):
            module = Path(os.environ["J72T_VM_EVENT"])
            require(os.getenv("J72T_VM_IMMEDIATE") == "1" and os.getenv("J72T_VM_INIT_LOG") == "1"
                    and os.getenv("J72T_VM_EVENT_LOOKUP") in ("0", "1")
                    and module.is_absolute() and module.is_file() and not module.is_symlink()
                    and module.stat().st_size < 1048576, "Expected a paired H4 event test")
            data = module.read_bytes()
            require(sha(data) == "e1ea9fa57d270941435795413c72c02b03635a7b94b66246b33ac27923691c8f",
                    "Unexpected event module")
            Path("extra/j72t-vm-event.ko").write_bytes(data)
            script = script.replace(hook, b'    "$bb" insmod /j72t-vm-event.ko\n' + hook)
            print("VM BootReceiver observer staged")
    if power_probe:
        Path("extra/j72t-vm-power.ko").write_bytes(power_module)
        script = script.replace(hook, b'    "$bb" insmod /j72t-vm-power.ko\n'+hook)
    if os.environ.get("J72T_VM_TOUCH"):
        touch = Path(os.environ["J72T_VM_TOUCH"]).read_bytes()
        if "J72T_VM_CLASSIC_TOUCH" in os.environ:
            require(paired and canvas == "1" and static_progress and os.getenv("J72T_VM_H4_CHECK")
                    and os.getenv("J72T_VM_SETTINGS_TEST") == "1" and os.getenv("J72T_VM_PACKAGE_DEVICES") == "1",
                    "Classic Z2 input requires a complete H4 tablet app guest")
            expected_touch = ("1de4977d251e1fe20a10eaa0910a93000683f64b5e0abebbe97163f066cd85a9"
                              if pinch == "1" else "34e614274d39466d726b9185af044d256608a8690331cac8162323fc4378fc0f")
            if os.getenv("J72T_VM_TIMED_TOUCH") == "1":
                require(pinch == "0" and tablet_package == "1" and cycle == "1" and not camera
                        and os.getenv("J72T_VM_SIX_BURST") == "1" and not os.getenv("J72T_VM_RECORD_TOUR"),
                        "Expected timed Z2 tablet display cycle")
                expected_touch = "4dc26e2d2eace36b7fac32016ae7009b73ea57bf2524fd36b4f41edd3ac0da93"
                print("VM timed Z2 required")
            require(sha(touch) == expected_touch,
                    "Unexpected classic decoder module")
            print("VM classic Z2 touch required")
            print("VM only: Z2 Gen2 packet checks enabled")
        else:
            require(sha(touch) == "6060ad25887503b559b6ad0c44917186b75df73c26ef97f19df5d511c74d8c39",
                    "Unexpected QEMU touch module")
        Path("extra/j72t-vm-touch.ko").write_bytes(touch)
        script = script.replace(hook, b'    "$bb" insmod /j72t-vm-touch.ko\n'+hook)
    # Poll faster in the VM while preserving the 20 s namespace deadline.
    wait = b'    [ "$i" -lt 20 ]\n    "$bb" sleep 1'
    require(script.count(wait) == 1, "Unrecognized namespace polling")
    script = script.replace(wait, b'    [ "$i" -lt 400 ]\n    "$bb" usleep 50000')
if os.environ.get("J72T_VM_RESTORE"):
    data_tools = runpy.run_path(str(src / "stage-vm-data.py"))
    script = data_tools["stage"](files, c, Path(os.environ["J72T_VM_RESTORE"]), script)
    if os.environ.get("J72T_VM_OVERLAP") == "1":
        require(os.environ.get("J72T_VM_H4_CHECK") and not mode, "Expected H4 VM entry")
        script = data_tools["overlap_checks"](script)
        print("VM only: verify images while restoring blank data")
if os.environ.get("VM_SWITCH_INPUTS"):
    hook = b"    progress recovery-armed"
    require(script.count(hook) == 1, "Missing recovery hook")
    script = script.replace(hook, b"""    [ -e /proc/device-tree/chosen/linux,booted-from-kexec ]
    echo 'J72VM switched into Android' >/dev/kmsg
""" + hook)
if packaged:
    require(script.count(spec["CHECK"]) == 1, "Missing packaged CPU and timer checks")
    print("VM only: retained packaged H4 CPU, online and timer checks")
if mode.endswith("-failure"):
    marker = b"\nprogress attach-data\n"
    require(script.count(marker) == 1, "Unexpected recovery injection point")
    script = script.replace(marker, marker + b"false\n")
Path("extra/j72t-preinit").write_bytes(script)
Path("extra/j72t-preinit").chmod(0o755)
PY
(cd extra; find . | cpio --quiet -o -H newc --owner=0:0 | gzip -1 >>../guest.gz)
truncate -s 120G disk1
sgdisk -n 1:2048:4095 -n 2:4096:8191 -n 3:94799872:249999359 -c 3:omarchy-a \
    -t 3:8305 disk1 >/dev/null
if (( ${#extended[@]} || timed_entry )); then
    # Change only QEMU's ephemeral command line. Leave the pinned trial intact.
    guid=$(LC_ALL=C sgdisk -i 3 disk1 | awk '/Partition unique GUID:/ {print tolower($4)}')
    [[ $guid =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]]
    line=$(cat args)
    if [[ $cores == 6 ]]; then
        line=${line/nr_cpus=1/nr_cpus=6}
        echo "VM only: six virtual CPUs, no physical timing or recovery test"
    elif [[ $cores == 2 ]]; then
        line=${line/nr_cpus=1/nr_cpus=2}
        if [[ $recovery == --vm-dual-service-* || -n ${J72T_VM_SERVICE_KERNEL:-} ]]; then
            line=${line/j72t_return=300/j72t_return=420-dual}
        elif (( timed_entry )); then
            line=${line/j72t_return=300/j72t_return=300-dual}
        fi
        echo "VM only: both virtual CPUs enabled, no physical return test"
    fi
    if (( ipad_vm )); then
        # No physical UDC in QEMU. Keep the tablet command line intact.
        line=${line/ j72t.usbtrace=1/}
        if [[ -n ${J72T_VM_PACKAGE:-} ]]; then
            [[ $line == *"nr_cpus=2 j72t_return=420-dual console=null"* ]]
            if [[ ${J72T_VM_INIT_LOG:-0} == 1 ]]; then
                [[ ${J72T_VM_VOLUME_GROUPS:-0} == 1 && $line != *printk.devkmsg=* && $line != *log_buf_len=* ]]
                line+=" log_buf_len=512K printk.devkmsg=on"
                echo "VM init kernel logging requested"
            fi
            echo "VM H4 service timer required"
        elif [[ ${J72T_VM_PANEL_PROPS:-0} == 1 ]]; then
            [[ $line == *" console=tty0 fbcon=nodefer loglevel=7"* ]]
            line=${line/console=tty0 fbcon=nodefer loglevel=7/console=null}
        fi
        extended+=(--portrait)
        if [[ -n ${J72T_VM_SERVICE_KERNEL:-} ]]; then
            [[ $line == *" j72t_return=420-dual "* ]]
            echo "VM H4 service timer required"
        fi
        if [[ ${J72T_VM_INTERACTIVE:-0} == 1 ]]; then
            extended+=(--interactive)
            echo "VM only: interactive profile, 2 vCPUs, 2048 MiB, 16K guest pages, 768x1024 VKMS"
        elif [[ $cores == 1 ]]; then
            extended+=(--single-cpu)
            echo "VM only: J72t profile, 1 vCPU, 2048 MiB, 16K guest pages, requested portrait VKMS"
        else
            echo "VM only: J72t profile, 2 vCPUs, 2048 MiB, 16K guest pages, requested portrait VKMS"
        fi
    fi
    if (( ! timed_entry )); then line=${line/ j72t_return=300/}; fi
    printf 'root=PARTUUID=%s ro rootflags=noload %s\n' "$guid" "$line" >args
    echo "VM-only entry simulation with synthetic partition and ${limit}s host deadline"
fi
if [[ $prepared != create && -n ${J72T_VM_LAUNCH_START:-} ]]; then read -r stamp _ < /proc/uptime; echo "H4 host timing filesystem $stamp"; fi
mkfs.ext4 -q -F -b 4096 -d fs -U "$(cat uuid)" -E offset=$((94799872*512)) disk1 524288
# The filesystem image now owns an independent copy of both files.
rm -- "$tmp"/fs/j72t-android-stage-*/system.img "$tmp"/fs/j72t-android-stage-*/vendor.img
if [[ $prepared == create ]]; then
    exec 1>&3 3>&-
    cat preparation.log
    python3 -IB "$src/prepared-h4.py"
    exit 0
fi
fi
if [[ -n ${J72T_VM_LAUNCH_START:-} ]]; then read -r stamp _ < /proc/uptime; echo "H4 host timing disk $stamp"; fi
for n in {2..7}; do truncate -s 8M disk$n; done
vcpus=2
if [[ $ipad_vm == 1 && $cores == 1 ]]; then vcpus=1; fi
if [[ $cores == 6 ]]; then vcpus=6; fi
cpu=(-smp "$vcpus" -m 2048 -nodefaults -display none -nic none)
machine=virt,gic-version=3
if [[ $accel == kvm ]]; then
    # The Raspberry Pi 5 supports an in-kernel v2 interrupt controller.
    # Use the ARM host CPU. Never silently fall back to translation.
    machine=virt,gic-version=2,highmem=off
    cpu+=(-cpu host -accel kvm)
    echo "ARM64 KVM with GICv2, synthetic PCI and NVMe"
else
    cpu+=(-cpu neoverse-n1)
    if [[ $cores == 6 || $ipad_vm == 1 ]]; then
        cpu+=(-accel tcg,thread=multi,tb-size=512)
    fi
fi
qemu-system-aarch64 -machine "$machine",dumpdtb=virt.dtb "${cpu[@]}"
if (( ${#wake[@]} )); then
    # Retain KEY_POWER only for the dedicated screen off/on exercise.
    [[ $(fdtget -t i virt.dtb /gpio-keys/poweroff linux,code) == 116 ]]
    if [[ ${J72T_VM_DISPLAY_CYCLE:-0} == 1 ]]; then
        fdtput virt.dtb / j72t-vm-display-cycle
        fdtput -t s virt.dtb /gpio-keys/poweroff label "VM Display Cycle"
    else
        fdtput -t i virt.dtb /gpio-keys/poweroff linux,code 143
        fdtput -t s virt.dtb /gpio-keys/poweroff label "VM Wake"
    fi
    fdtput -t i virt.dtb /gpio-keys/poweroff debounce-interval 0
    fdtput virt.dtb /gpio-keys/poweroff wakeup-source
fi
fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 apple,arm-platform linux,dummy-virt
node=/reserved-memory/nvme-hmb@0
fdtput -p -t x virt.dtb "$node" reg 8 7ee00000 0 1200000
fdtput virt.dtb "$node" no-map
if [[ -f preview-enabled || -f recovery-preview ]]; then
    [[ $ipad_vm == 1 || ( $recovery == --vm-dual-service-failure && -f recovery-preview ) ]]
    fdtput -t i virt.dtb /reserved-memory '#address-cells' 2
    fdtput -t i virt.dtb /reserved-memory '#size-cells' 2
    fdtput virt.dtb /reserved-memory ranges
    node=/reserved-memory/j72t-preview@90000000
    fdtput -p -t x virt.dtb "$node" reg 0 90000000 0 100000
    fdtput virt.dtb "$node" no-map
    echo "VM primary plane preview enabled"
fi
disks=(-device nvme,id=ctrl,serial=trial)
for n in {1..7}; do
    disks+=(-drive file=disk$n,if=none,id=d$n,format=raw,snapshot=on -device nvme-ns,drive=d$n,bus=ctrl,nsid=$n)
done
if [[ ${J72T_VM_INPUT:-0} == 1 ]]; then
    disks+=(-device usb-ehci,id=j72usb -device usb-kbd,bus=j72usb.0,id=j72kbd
            -device usb-tablet,bus=j72usb.0,id=j72tablet)
    if [[ -n ${J72T_VM_TOUCH:-} ]]; then
        fdtput virt.dtb / j72t-vm-touch
        if [[ -n ${J72T_VM_POWER:-} ]]; then fdtput virt.dtb / j72t-vm-power; fi
        if [[ ${J72T_VM_LIGHTS:-0} == 1 ]]; then fdtput virt.dtb / j72t-vm-lights; fi
        if [[ -n ${J72T_VM_PCM:-} ]]; then fdtput virt.dtb / j72t-vm-pcm; fi
        touch touch-enabled
    fi
    touch input-enabled
fi
if [[ ${J72T_VM_DIAG:-0} == 1 ]]; then
    [[ $ipad_vm == 1 && ${J72T_VM_INPUT:-0} == 1 ]]
    # Leave a stopped guest available for read-only fault analysis.
    wake+=(-no-shutdown -qmp unix:state.sock,server=on,wait=off)
    echo "VM diagnostics enabled, inspect state.sock before stopping the test"
fi
if [[ -n ${J72T_VM_H4_CHECK:-} ]]; then
    [[ -f adbe-preview && -f touch-enabled && -f input-enabled &&
       ${J72T_VM_DIAG:-0} == 1 && ${J72T_VM_PANEL_PROPS:-0} == 1 &&
       $J72T_VM_H4_CHECK == /* && ! -e $J72T_VM_H4_CHECK && ! -L $J72T_VM_H4_CHECK &&
       -z ${VM_SWITCH_INPUTS:-} ]]
    touch h4-selftest
    echo "VM H4 app drawer and Home required"
    if [[ ${J72T_VM_SHORTCUT_TEST:-0} == 1 ]]; then echo "VM direct shortcuts required"; fi
    if [[ ${J72T_VM_FILES_TEST:-0} == 1 ]]; then
        [[ ${J72T_VM_SETTINGS_TEST:-0} == 1 && ${J72T_VM_PACING:-off} != off ]]
        echo "VM Files round trip required"
    fi
    if [[ -n ${J72T_VM_APP_ART:-} ]]; then
        if [[ $J72T_VM_APP_ART == baseline ]]; then
            echo "VM extra ART verify required"
        else
            echo "VM extra ART speed required"
        fi
    fi
    if [[ ${J72T_VM_PACING:-off} != off ]]; then
        echo "VM display pacing check required"
        if [[ $J72T_VM_PACING == trace ]]; then echo "VM diagnostic Looper trace required"; fi
    fi
    if [[ ${J72T_VM_RETAIN_SYSTEM:-0} == 1 ]]; then echo "VM system log retention required"; fi
    if [[ ${J72T_VM_CPU_TRACE:-0} == 1 ]]; then echo "VM diagnostic CPU trace requested"; fi
    if [[ ${J72T_VM_SETTINGS_TEST:-0} == 1 ]]; then
        echo "VM Settings round trip required"
        if [[ -n ${J72T_VM_FALLBACK_APK:-} || -n ${J72T_VM_STATIC_PROGRESS:-} ]]; then echo "VM fallback confirmation required"; fi
        if [[ ${J72T_VM_PACING:-off} != off || -n ${J72T_VM_SETTINGS_ART:-} || ( -n ${J72T_VM_PACKAGE:-} && -n ${J72T_VM_FALLBACK_APK:-} ) ]]; then
            echo "VM Settings ART confirmation required"
        fi
    fi
    if [[ ${J72T_VM_SWIPE_TEST:-0} == 1 ]]; then echo "VM drawer swipe test required"; fi
    if [[ ${J72T_VM_NAV_TEST:-0} == 1 ]]; then echo "VM repeated navigation required"; fi
fi
boot=(-initrd guest.gz -append "$(cat args)")
if [[ -n ${VM_SWITCH_INPUTS:-} ]]; then
    source "$src/prepare-android-switch-vm.sh"
    boot=(-initrd sender.gz -append j72t-vm-switch)
fi
observer_affinity=()
guest_affinity=()
case ${J72T_VM_SPLIT_CPUS:-0} in
    0) ;;
    1)
        [[ -f h4-selftest && ${J72T_VM_ACCEL:-} == kvm ]] || exit 2
        python3 -B - <<'CHECK_CPUS'
import os
if not set(range(4)).issubset(os.sched_getaffinity(0)):
    raise SystemExit("Split H4 test requires host CPUs 0 through 3")
CHECK_CPUS
        observer_affinity=(taskset -c 0)
        guest_affinity=(taskset -c 1-3)
        "${observer_affinity[@]}" true
        "${guest_affinity[@]}" true
        echo "VM host CPU 0 for observation, 1-3 for QEMU"
        ;;
    *) exit 2 ;;
esac
if [[ ${J72T_VM_PIN_WORKERS:-0} == 1 ]]; then
    [[ ${J72T_VM_SPLIT_CPUS:-0} == 1 && -f "$src/pin-h4-kvm.py" ]] || exit 2
    guest_affinity+=(python3 -B "$src/pin-h4-kvm.py")
fi
if [[ -n ${J72T_VM_FREQ:-} ]]; then
    [[ -f touch-enabled && -f h4-selftest && $vcpus == 2 && $ipad_vm == 1 ]]
    khz=$(python3 -IB "$src/h4-vm-frequency.py" start)
    fdtput -t i virt.dtb / j72t-vm-policy-khz "$khz"
    [[ $(fdtget -t i virt.dtb / j72t-vm-policy-khz) == "$khz" ]]
    echo "VM host policy sampled $khz kHz"
fi
# Parse the entire wait and cleanup path before starting the long guest.
# The Windows checkout may be replaced while WSL is waiting for QEMU.
{
touch ram
if [[ ${J72T_VM_HOME:-0} == 1 ]]; then
    echo "VM exit scan required"
    # Include interpreter launch in setup. Entry uses /proc/uptime (boottime
    # truncated to centiseconds). Round the end up after starting the guest
    # stopwatch so neither rounding nor the clock handoff hides setup time.
    read -r start_ns stamp < <(python3 -c '
import time
start = time.monotonic_ns()
end = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
seconds, fraction = divmod((end + 9999999) // 10000000, 100)
print(start, f"{seconds}.{fraction:02d}")')
    if [[ -n ${J72T_VM_LAUNCH_START:-} ]]; then echo "H4 host timing launch $stamp"; fi
    extended+=(--timed-home "--start-ns=$start_ns")
fi
"${observer_affinity[@]}" python3 -B "$src/observe-staged.py" "$((limit-3))" ${display:+--vkms} "${extended[@]}" "${observe_recovery[@]}" &
observer=$!
status=0
timeout -k 4 "$limit" "${guest_affinity[@]}" qemu-system-aarch64 -machine "$machine",memory-backend=ram \
    -object memory-backend-file,id=ram,size=2048M,mem-path=ram,share=on "${cpu[@]}" \
    -no-reboot "${wake[@]}" -kernel Image -dtb virt.dtb "${boot[@]}" "${disks[@]}" || status=$?
[[ $status == 124 || $status == 0 ]] || { kill "$observer" 2>/dev/null || true; exit "$status"; }
observed=0
wait "$observer" || observed=$?
if [[ ${J72T_VM_HOME:-0} == 1 ]]; then
    scan=--check-exit
    if (( observed )); then scan=--failed-boot; fi
    python3 -B "$src/read-vm-logd.py" "$scan" ram
fi
if [[ -n ${J72T_VM_FREQ:-} && $observed == 0 ]]; then
    python3 -IB "$src/h4-vm-frequency.py" end
fi
if (( observed )); then exit "$observed"; fi
if [[ $ipad_vm == 1 ]]; then
    echo "Observed VM boot completion and Launcher3 display. The physical iPad requires separate testing."
elif (( ${#extended[@]} )); then
    echo "Observed guest boot-complete action. Display and physical boot remain unverified."
else
    echo "Orchard kernel and init only. No installed Omarchy root in this isolated guest."
fi
exit 0
}
