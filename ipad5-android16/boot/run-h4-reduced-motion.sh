#!/usr/bin/env bash
# Fresh ARM64 KVM guest from extracted private H4 and Canvas add-ons.
set -euo pipefail
umask 077
read -r launch_start _ < /proc/uptime
prepared=
expanded_boot=0
panel_boot=0
case ${1:-} in
    --prepare-boot) prepared=create; shift ;;
    --prepare-sync)
        [[ ${2:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
        prepared=sync-$2; expanded_boot=1; shift 2 ;;
    --prepare-panel)
        [[ ${2:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
        prepared=panel-$2; expanded_boot=1; shift 2 ;;
    --boot-panel)
        [[ ${2:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
        prepared=$2; expanded_boot=1; panel_boot=1; shift 2 ;;
    --prepare-init-log|--boot-init-log)
        [[ ${2:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
        if [[ $1 == --prepare-init-log ]]; then prepared=init-$2
        else prepared=$2; expanded_boot=1; fi
        shift 2 ;;
    --boot-prepared) [[ ${2:-} =~ ^[0-9a-f]{64}$ ]] || exit 2; prepared=$2; shift 2 ;;
esac
native_scan=0
if [[ ${1:-} == --native-scan ]]; then
    native_scan=1
    shift
fi
sf_phase=default
if [[ ${1:-} == --sf-phase-ms ]]; then
    [[ ${2:-} == 1 || ${2:-} == 6 ]] || exit 2
    sf_phase=$2
    shift 2
    [[ ${1:-} == --panel-timing || ${1:-} == --panel-prefetch ]] || exit 2
fi
panel_prefetch=0
if [[ ${1:-} == --panel-prefetch ]]; then
    shift
    [[ ${1:-} == --panel-timing ]] || exit 2
    panel_prefetch=1
fi
panel_timing=0
if [[ ${1:-} == --panel-timing ]]; then
    shift
    [[ -n $prepared && ${1:-} == --bound-tablet && ${2:-} == --six-burst-pcm && ${3:-} == --record ]] || exit 2
    panel_timing=1
fi
tour_trace=default
if [[ ${1:-} == --sf-transaction-trace ]]; then
    [[ ${2:-} == 0 || ${2:-} == 1 ]] || exit 2
    tour_trace=$2
    shift 2
    [[ ${1:-} == --bound-tablet && ${2:-} == --six-burst-pcm && ${3:-} == --record ]] || exit 2
fi
hwc_predict=default
if [[ ${1:-} == --hwc-predict ]]; then
    [[ ${2:-} == 0 || ${2:-} == 1 ]] || exit 2
    hwc_predict=$2
    shift 2
    [[ ${1:-} == --timed-touch ]] || exit 2
fi
timed_touch=0
if [[ ${1:-} == --timed-touch ]]; then
    [[ ${2:-} == --bound-tablet && ${3:-} == --six-burst-pcm && ${4:-} != --record ]] || exit 2
    timed_touch=1
    shift
fi
bound_tablet=0
sf_overlap=0
tap_mode=
packaged_pcm=0
bounded_pcm=0
dma=0
clock_pcm=0
timing_pcm=0
resume_pcm=0
reserve=0
submitted=0
six_burst=0
reprime=0
record=0
check_motion=0
layer_cache=default
if [[ ${1:-} == --bound-tablet ]]; then
    shift
    if [[ ${1:-} == --layer-cache ]]; then
        [[ ${2:-} == on || ${2:-} == off ]] || exit 2
        layer_cache=$2
        shift 2
        [[ ${1:-} == --reprime-pcm ]] || exit 2
    fi
    if [[ ${1:-} == --check-motion ]]; then
        check_motion=1
        shift
    fi
    if [[ ${1:-} == --six-burst-pcm ]]; then
        six_burst=1
        shift
        set -- --reprime-pcm "$@"
    fi
    if [[ ${1:-} == --reprime-pcm ]]; then
        reprime=1
        shift
        set -- --active-pcm "$@"
    fi
    if [[ ${1:-} == --submitted-pcm || ${1:-} == --steady-pcm || ${1:-} == --active-pcm ]]; then
        submitted=1
        if [[ $1 == --steady-pcm ]]; then submitted=steady; fi
        if [[ $1 == --active-pcm ]]; then submitted=active; fi
        shift
        if [[ ${1:-} == --record ]]; then record=1; shift; fi
        set -- --reserve-pcm "$@"
    fi
    if [[ ${1:-} == --reserve-pcm ]]; then
        reserve=1
        shift
        set -- --resume-pcm "$@"
    fi
    if [[ ${1:-} == --resume-pcm ]]; then
        resume_pcm=1
        shift
        set -- --timing-pcm "$@"
    fi
    if [[ ${1:-} == --timing-pcm ]]; then
        timing_pcm=1
        shift
        set -- --clock-pcm "$@"
    fi
    if [[ ${1:-} == --clock-pcm ]]; then
        clock_pcm=1
        shift
        set -- --dma-fine-pcm "$@"
    fi
    if [[ ${1:-} == --dma-pcm || ${1:-} == --dma-fine-pcm ]]; then
        if [[ $reserve == 1 ]]; then dma=reserve
        elif [[ $1 == --dma-fine-pcm ]]; then dma=fine
        else dma=1
        fi
        shift
        set -- --stream-pcm "$@"
    fi
    if [[ ${1:-} == --packaged-pcm || ${1:-} == --bounded-pcm || ${1:-} == --repeat-pcm || ${1:-} == --pattern-pcm || ${1:-} == --stream-pcm ]]; then
        [[ $# == 10 && ${10} == --display-cycle ]] || exit 2
        if [[ $1 == --bounded-pcm ]]; then bounded_pcm=1; fi
        if [[ $1 == --repeat-pcm ]]; then bounded_pcm=repeat; fi
        if [[ $1 == --pattern-pcm ]]; then bounded_pcm=pattern; fi
        if [[ $1 == --stream-pcm ]]; then bounded_pcm=stream; fi
        packaged_pcm=1
        set -- --pcm "${@:2}"
    fi
    if [[ ${1:-} == --tap ]]; then
        [[ $# == 11 && ( $2 == stock || $2 == aidl || $2 == packaged ) && -f $3 && ! -L $3 ]] || exit 2
        tap_mode=$2
        tap_dex=$(realpath -e "$3")
        shift 3
    fi
    if [[ ${1:-} == --sf-overlap ]]; then
        [[ ${2:-} == --pcm ]] || exit 2
        sf_overlap=1
        shift
    fi
    # Power and silent audio fixtures use only the virtual boot environment
    # and vendor copy. Keep all system APKs and ART unchanged.
    bound_args=("$@")
    if [[ ${1:-} == --pcm ]]; then
        [[ $# == 10 ]] || exit 2
        bound_args=("${@:3}")
    elif [[ ${1:-} == --record ]]; then
        bound_args=("${@:2}")
    fi
    [[ ( ${#bound_args[@]} == 6 || ( ${#bound_args[@]} == 8 &&
       ${bound_args[7]} == --display-cycle ) ) && ${bound_args[5]} == classic &&
       ${bound_args[0]} != -* ]] || exit 2
    bound_tablet=1
fi
composer=
if [[ ${1:-} == --composer ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 ]] || exit 2
    composer=$(realpath -e "$2")
    shift 2
fi
ui_sample=0
if [[ ${1:-} == --ui-sample ]]; then
    ui_sample=1
    shift
fi
ui_driver=
ui_control=0
ui_timing=0
ui_geometry=0
ui_spin=0
if [[ ${1:-} == --ui-driver || ${1:-} == --ui-control || ${1:-} == --ui-timing || ${1:-} == --ui-geometry || ${1:-} == --short-spin ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 ]] || exit 2
    if [[ $1 == --short-spin ]]; then ui_spin=1; fi
    if [[ $1 == --ui-geometry ]]; then ui_geometry=1; fi
    if [[ $1 == --ui-timing ]]; then ui_timing=1; fi
    if [[ $1 == --ui-control ]]; then ui_control=1; fi
    ui_driver=$(realpath -e "$2")
    shift 2
fi
usage=
video=
event=
lookup=0
if [[ ${1:-} == --boot-event || ${1:-} == --event-control ]]; then
    [[ $# -ge 4 && -f $2 && ! -L $2 && $3 == --init-log && $4 == --immediate-taskbar ]] || exit 2
    if [[ $1 == --boot-event ]]; then lookup=1; fi
    event=$(realpath -e "$2")
    shift 2
fi
init_log=$expanded_boot
if [[ ${1:-} == --init-log ]]; then
    [[ ${2:-} == --press || ${2:-} == --immediate-taskbar || ${2:-} == --volume-groups ]] || exit 2
    init_log=1
    shift
fi
feedback=
immediate=0
if [[ ${1:-} == --press || ${1:-} == --immediate-taskbar ]]; then
    if [[ $1 == --immediate-taskbar ]]; then immediate=1; fi
    [[ -d ${2:-} && ! -L $2 && ${3:-} == --volume-groups ]] || exit 2
    feedback=$(realpath -e "$2")
    shift 2
fi
groups=0
if [[ ${1:-} == --volume-groups ]]; then
    [[ ${2:-} == --frequency ]] || exit 2
    groups=1
    shift
fi
frequency=
if [[ ${1:-} == --frequency ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && $3 == --dropbox ]] || exit 2
    frequency=$(realpath -e "$2")
    shift 2
fi
dropbox=
if [[ ${1:-} == --dropbox ]]; then
    [[ $# -ge 3 && -d $2 && ! -L $2 && $3 == --wake-policy ]] || exit 2
    dropbox=$(realpath -e "$2")
    shift 2
fi
wake_policy=
if [[ ${1:-} == --wake-policy ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && $3 == --scheduler ]] || exit 2
    wake_policy=$(realpath -e "$2")
    shift 2
fi
scheduler=
if [[ ${1:-} == --scheduler ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && $3 == --format-service ]] || exit 2
    scheduler=$(realpath -e "$2")
    shift 2
fi
format_service=
if [[ ${1:-} == --format-service ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && $3 == --yv12 ]] || exit 2
    format_service=$(realpath -e "$2")
    shift 2
fi
yv12=
if [[ ${1:-} == --yv12 ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && ( $3 == --decode-hevc || $3 == --decode-layers ) ]] || exit 2
    yv12=$(realpath -e "$2")
    shift 2
fi
decode=
layers=0
if [[ ${1:-} == --decode-hevc || ${1:-} == --decode-layers ]]; then
    if [[ $1 == --decode-layers ]]; then
        [[ -n $yv12 && -n $format_service ]] || exit 2
        layers=1
    fi
    [[ $# -ge 3 && -f $2 && ! -L $2 && $3 == --video-codecs ]] || exit 2
    decode=$(realpath -e "$2")
    shift 2
fi
if [[ ${1:-} == --video-codecs ]]; then
    [[ $# -ge 5 && -d $2 && ! -L $2 && $3 == --clock-canvas &&
       ( $5 == --audio-wake || ( $5 == --record && ${6:-} == --audio-wake ) ) ]] || exit 2
    video=$(realpath -e "$2")
    shift 2
elif [[ ${1:-} == --codec-trace ]]; then
    [[ ${2:-} == --media-profile ]] || exit 2
    usage=trace
    shift
elif [[ ${1:-} == --codec-guard ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && $3 == --media-profile ]] || exit 2
    usage=$(realpath -e "$2")
    shift 2
fi
media=
if [[ ${1:-} == --media-profile ]]; then
    [[ $# -ge 5 && -f $2 && ! -L $2 && $3 == --clock-canvas &&
       ( $5 == --audio-wake || ( $5 == --record && ${6:-} == --audio-wake ) ) ]] || exit 2
    media=$(realpath -e "$2")
    shift 2
fi
clock=
if [[ ${1:-} == --clock-canvas ]]; then
    [[ $# -ge 3 && -f $2 && ! -L $2 && ( $3 == --record || $3 == --audio-wake ) ]] || exit 2
    clock=$(realpath -e "$2")
    shift 2
fi
if [[ -n $clock && ${1:-} == --record && ${2:-} == --audio-wake ]]; then
    record=1
    shift
fi
wake=
if [[ ${1:-} == --audio-wake ]]; then
    [[ $# == 13 && $3 == --pcm && -d $2 && ! -L $2 ]] || exit 2
    wake=$(realpath -e "$2")
    shift 2
fi
pcm=
if [[ ${1:-} == --pcm ]]; then
    [[ ( $# == 11 || ( $bound_tablet == 1 && $# == 10 ) ) && -f $2 && ! -L $2 ]] || exit 2
    pcm=$(realpath -e "$2")
    shift 2
fi
if [[ ${1:-} == --record ]]; then
    shift
    [[ ( $# == 6 || ( $bound_tablet == 1 && $# == 8 ) ) && $6 == classic ]] || exit 2
    record=1
fi
if [[ $# -lt 6 || $# -gt 9 || ( $6 != classic && $6 != pinch ) ||
      ( $# -ge 8 && $8 != --lights && $8 != --display-cycle ) ||
      ( $# == 9 && ( $6 != classic || $8 != --display-cycle ) ) ]]; then
    echo "Optionally prepend --native-scan after building the VM host marker scanner." >&2
    echo "Usage: $0 --bound-tablet [--record] TABLET_PACKAGE RESPONSIVE_VM H4_FILES CANVAS_APPS_DIR TOUCH_DIR classic [POWER_MODULE --display-cycle]" >&2
    echo "Usage: $0 --bound-tablet --tap stock|aidl|packaged DEX TABLET_PACKAGE RESPONSIVE_VM H4_FILES CANVAS_APPS_DIR TOUCH_DIR classic POWER_MODULE --display-cycle" >&2
    echo "Usage: $0 --bound-tablet --packaged-pcm|--bounded-pcm|--repeat-pcm|--pattern-pcm|--stream-pcm|--dma-pcm|--dma-fine-pcm|--clock-pcm|--timing-pcm|--resume-pcm|--reserve-pcm|--submitted-pcm|--steady-pcm|--active-pcm|--reprime-pcm|--six-burst-pcm [--record] PCM_MODULE TABLET321 RESPONSIVE_VM H4_FILES CANVAS_APPS_DIR TOUCH_DIR classic POWER_MODULE --display-cycle" >&2
    echo "Usage: $0 --bound-tablet [--sf-overlap] --pcm PCM_MODULE TABLET_PACKAGE RESPONSIVE_VM H4_FILES CANVAS_APPS_DIR TOUCH_DIR classic POWER_MODULE --display-cycle" >&2
    echo "Usage: $0 [--composer EXE] [--ui-sample] [--ui-driver SO | --ui-control SO | --ui-timing SO | --ui-geometry SO | --short-spin SO] [--format-service EXE] [--yv12 SO] [--decode-hevc DEX | --decode-layers DEX] [--video-codecs DIR | --codec-trace | --codec-guard LIB] [--media-profile LIB] [--clock-canvas APK] [--record | [--audio-wake DIR] --pcm PCM_MODULE] PACKAGE RESPONSIVE_VM H4_FILES CANVAS_APPS_DIR TOUCH_DIR classic|pinch [POWER_MODULE [--lights|--display-cycle [CAMERA_DIR]]]" >&2
    echo "Combined H4 options in order include [--boot-event MODULE | --event-control MODULE] [--init-log] [--press DIR | --immediate-taskbar DIR] --volume-groups --frequency MODULE --dropbox DIR --wake-policy FILE --scheduler KERNEL" >&2
    echo "For a combined recording use --clock-canvas APK --record --audio-wake DIR --pcm PCM_MODULE" >&2
    exit 2
fi
[[ $(uname -m) == aarch64 && -r /dev/kvm && -w /dev/kvm ]] || exit 2
boot=$(dirname "$(realpath -e "$0")")
package=$(realpath -e "$1")
vm=$(realpath -e "$2")
files=$(realpath -e "$3")
apps=$(realpath -e "$4")
touch=$(realpath -e "$5")
# Never inherit another experiment's options.
for key in "${!J72T_VM_@}"; do unset "$key"; done
if [[ -n $prepared ]]; then
    [[ $submitted == active && $bound_tablet == 1 && $native_scan == 1 ]] || exit 2
    # Recording is part of the prepared digest. Require the same six-burst profile at every stage.
    [[ $record == 0 || $six_burst == 1 ]] || exit 2
    export J72T_VM_PREPARED="$prepared"
    if [[ $sf_phase != default ]]; then export J72T_VM_SF_PHASE="$sf_phase"; fi
    if [[ $panel_prefetch == 1 ]]; then export J72T_VM_PREFETCH=1; fi
    if [[ $panel_timing == 1 ]]; then export J72T_VM_PANEL_TIMING=1; fi
fi
if [[ $native_scan == 1 ]]; then
    export J72T_VM_NATIVE_SCAN=1
    # Prepared launches test the scanner alongside tablet verification.
    if [[ ! $prepared =~ ^[0-9a-f]{64}$ ]] && ! scan_check=$(python3 -IB "$boot/test-h4-scan.py" 2>&1); then
        echo "$scan_check" >&2
        exit 1
    fi
fi
if [[ $bound_tablet == 1 ]]; then
    export J72T_VM_BOUND_TABLET=1 J72T_VM_CLOCK_CANVAS=bound
    if [[ -n $tap_mode ]]; then export J72T_VM_TAP="$tap_mode" J72T_VM_TAP_DEX="$tap_dex"; fi
    if [[ $packaged_pcm == 1 ]]; then export J72T_VM_TAP=packaged-pcm; fi
    if [[ $bounded_pcm != 0 ]]; then export J72T_VM_BOUNDED_PCM="$bounded_pcm"; fi
    if [[ $tour_trace != default ]]; then export J72T_VM_TOUR_TRACE="$tour_trace"; fi
    if [[ $hwc_predict != default ]]; then export J72T_VM_HWC_PREDICT="$hwc_predict"; fi
    if [[ $timed_touch == 1 ]]; then export J72T_VM_TIMED_TOUCH=1; fi
    if [[ $six_burst == 1 ]]; then export J72T_VM_SIX_BURST=1; fi
    if [[ $reprime == 1 ]]; then export J72T_VM_REPRIME=1; fi
    if [[ $submitted != 0 ]]; then export J72T_VM_SUBMITTED_PCM="$submitted"; fi
    if [[ $resume_pcm == 1 ]]; then export J72T_VM_RESUME_PCM=1; fi
    if [[ $timing_pcm == 1 ]]; then export J72T_VM_TIMING_PCM=1; fi
    if [[ $clock_pcm == 1 ]]; then export J72T_VM_CLOCK_PCM=1; fi
    if [[ $dma != 0 ]]; then export J72T_VM_DMA_PCM="$dma"; fi
    if [[ $layer_cache != default ]]; then export J72T_VM_LAYER_CACHE="$layer_cache"; fi
    if [[ $check_motion == 1 ]]; then export J72T_VM_CHECK_MOTION=1; fi
    if [[ $sf_overlap == 1 ]]; then export J72T_VM_SF_OVERLAP=1; fi
fi
if [[ -n $media ]]; then export J72T_VM_MEDIA_PROFILE="$media"; fi
if [[ -n $event ]]; then
    [[ -n $frequency ]] || exit 2
    export J72T_VM_EVENT="$event" J72T_VM_EVENT_LOOKUP="$lookup"
fi
if [[ $init_log == 1 ]]; then export J72T_VM_INIT_LOG=1; fi
if [[ -n $feedback ]]; then export J72T_VM_PRESS="$feedback"; fi
if [[ $immediate == 1 ]]; then
    [[ ${8:-} == --display-cycle && -n $composer ]] || exit 2
    export J72T_VM_IMMEDIATE=1
fi
if [[ $groups == 1 ]]; then export J72T_VM_VOLUME_GROUPS=1; fi
if [[ -n $frequency ]]; then export J72T_VM_FREQ="$frequency"; fi
if [[ -n $dropbox ]]; then export J72T_VM_DROPBOX="$dropbox"; fi
if [[ -n $wake_policy ]]; then export J72T_VM_WAKE_POLICY="$wake_policy"; fi
if [[ -n $scheduler ]]; then export J72T_VM_SCHEDULER="$scheduler"; fi
if [[ -n $format_service ]]; then export J72T_VM_FORMAT_SERVICE="$format_service"; fi
if [[ -n $yv12 ]]; then export J72T_VM_YV12="$yv12"; fi
if [[ -n $decode ]]; then export J72T_VM_VIDEO_PROBE="$decode"; fi
if [[ $layers == 1 ]]; then export J72T_VM_LAYERS=1; fi
if [[ -n $composer ]]; then
    [[ $layers == 1 && $groups == 1 && -z $ui_driver && $ui_sample == 0 ]] || exit 2
    export J72T_VM_HWC_TEST="$composer"
fi
if [[ -n $ui_driver ]]; then
    [[ $layers == 1 && $groups == 1 ]] || exit 2
    if [[ $ui_timing == 1 ]]; then
        [[ $ui_sample == 0 ]] || exit 2
        export J72T_VM_UI_TIMING=1
    fi
    if [[ $ui_spin == 1 ]]; then
        [[ $ui_sample == 0 ]] || exit 2
        export J72T_VM_UI_SPIN=1
    fi
    if [[ $ui_geometry == 1 ]]; then
        [[ $ui_sample == 0 ]] || exit 2
        export J72T_VM_UI_GEOMETRY=1
    fi
    export J72T_VM_UI_DRIVER="$ui_driver" J72T_VM_UI_CONTROL="$ui_control"
fi
if [[ $ui_sample == 1 ]]; then
    [[ $layers == 1 && $groups == 1 ]] || exit 2
    export J72T_VM_UI_SAMPLE=1
fi
if [[ -n $video ]]; then export J72T_VM_VIDEO_CODECS="$video"; fi
if [[ -n $usage ]]; then export J72T_VM_CODEC_USAGE="$usage"; fi
if [[ -n $clock ]]; then export J72T_VM_CLOCK_CANVAS="$clock"; fi
if [[ -n $wake ]]; then export J72T_VM_AUDIO_WAKE="$wake"; fi
if [[ -n $pcm ]]; then export J72T_VM_PCM="$pcm"; fi
if [[ $record == 1 ]]; then export J72T_VM_RECORD_TOUR=1; fi
if [[ $# == 9 ]]; then
    [[ -d $9 && ! -L $9 ]] || exit 2
    J72T_VM_CAMERA=$(realpath -e "$9")
    export J72T_VM_CAMERA
fi
if [[ $# -ge 8 ]]; then
    export J72T_VM_LIGHTS=1
    if [[ $8 == --display-cycle ]]; then export J72T_VM_DISPLAY_CYCLE=1; fi
fi
if [[ $# -ge 7 ]]; then
    [[ -f $7 && ! -L $7 ]] || exit 2
    J72T_VM_POWER=$(realpath -e "$7")
    export J72T_VM_POWER
fi
profile=tablet-canvas-apps-z2-gen2
bundle=$apps/bundle
if [[ $6 == pinch ]]; then
    export J72T_VM_PINCH_TEST=1
    profile+=-pinch
    bundle=$touch/bundle
fi
export J72T_VM_PACKAGE="$package" J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1
export J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_BOUND_LAUNCH=1
export J72T_VM_DIRECT_INIT=1 J72T_VM_PACING=check J72T_VM_FILES_TEST=1
export J72T_VM_TABLET_STYLE="$bundle" J72T_VM_CPU_ICONS=1 J72T_VM_LAUNCHER_CANVAS=1
export J72T_VM_STATIC_PROGRESS="$apps/progress/J72tVmfallback.apk"
export J72T_VM_APP_CANVAS="$apps/apps" J72T_VM_NO_ANIM=1 J72T_VM_SERVICE_CHECK=1
export J72T_VM_CLASSIC_TOUCH="$touch/j72t-vm-touch.ko" J72T_VM_SHORTCUT_TEST=1
result=$(mktemp -d "$vm/h4-reduced-XXXXXXXX")
echo "Guest log $result/guest.log"
status=0
export J72T_VM_LAUNCH_START="$launch_start"
bash "$boot/test-h4-kvm.sh" "$vm" "$files" > "$result/guest.log" 2>&1 || status=$?
if (( status != 0 )); then
    # Preserve the primary failure instead of reporting an incomplete summary.
    tail -30 "$result/guest.log" >&2
    exit "$status"
fi
tail -5 "$result/guest.log"
if [[ $prepared == create || $prepared == init-* || $prepared == panel-* || $prepared == sync-* ]]; then
    [[ $status == 0 ]]
    grep -Eq '^Prepared H4 digest [0-9a-f]{64}$' "$result/guest.log"
    exit 0
elif [[ -n $prepared ]]; then
    grep -Fxq "Verified H4 digest $prepared" "$result/guest.log"
fi
if [[ $bound_tablet == 1 ]]; then
    grep -Fxq 'VM H4 bound tablet unchanged system verified' "$result/guest.log"
    grep -Fxq 'VM software press feedback verified' "$result/guest.log"
    grep -Fxq 'VM DeskClock main activity software Canvas verified' "$result/guest.log"
    if [[ -n $tap_mode ]]; then
        grep -Fxq "VM tap $tap_mode original audio APEX verified" "$result/guest.log"
        grep -Eq '^[0-9]+\.[0-9]+s observed tap decoded$' "$result/guest.log"
        if grep -Fq 'observed tap failed' "$result/guest.log"; then exit 1; fi
    fi
fi
if [[ -n $event ]]; then
    grep -Fxq 'VM BootReceiver event activation verified' "$result/guest.log"
    if [[ $lookup == 1 ]]; then grep -Fxq 'VM BootReceiver bounded lookup verified' "$result/guest.log"; fi
fi
if [[ $init_log == 1 ]]; then
    grep -Fxq 'VM init kernel logging requested' "$result/guest.log"
    grep -Fxq 'VM expanded init log verified' "$result/guest.log"
    if [[ $panel_boot == 1 ]]; then
        grep -Eq '^VM panel AR24 composer verified [1-9][0-9]*$' "$result/guest.log"
        grep -Eq '^VM SurfaceFlinger property tree before sleep [1-9][0-9]*$' "$result/guest.log"
    fi
    if [[ $expanded_boot == 1 ]]; then
        grep -Fxq 'VM graphics domains matched init properties and logd' "$result/guest.log"
    fi
fi
if [[ -n $feedback ]]; then
    grep -Fxq 'VM software press feedback verified' "$result/guest.log"
    if [[ $immediate == 1 ]]; then grep -Fxq 'VM taskbar show delay removed' "$result/guest.log"; fi
fi
if [[ $groups == 1 ]]; then
    grep -Fxq 'VM explicit engine volume groups staged' "$result/guest.log"
    grep -Fq 'VM explicit volume policy verified ' "$result/guest.log"
fi
if [[ -n $frequency ]]; then
    grep -Fxq 'VM fixed policy module staged' "$result/guest.log"
    grep -Fq 'VM guest policy registered ' "$result/guest.log"
    grep -Fq 'VM fixed policy verified ' "$result/guest.log"
fi
if [[ -n $dropbox ]]; then
    grep -Fxq 'VM early error reporting readiness guard verified' "$result/guest.log"
    grep -Fxq 'VM H4 USB HID tracing verified' "$result/guest.log"
fi
if [[ -n $wake_policy ]]; then
    grep -Fxq 'VM H4 wake tracing verified' "$result/guest.log"
    grep -Fxq 'VM H4 four wakeup labels verified' "$result/guest.log"
fi
if [[ -n $scheduler ]]; then
    grep -Fxq 'VM H4 scheduling kernel verified' "$result/guest.log"
fi
if [[ -n $media ]]; then
    grep -Fxq 'VM MediaCodec audio profile library verified' "$result/guest.log"
    grep -Fxq 'VM MediaCodec Vorbis profile check passed' "$result/guest.log"
fi
if [[ -n $composer ]]; then
    grep -Fxq 'VM H4 composer replacement verified' "$result/guest.log"
fi
if [[ -n $ui_driver ]]; then
    if [[ $ui_timing == 1 ]]; then
        grep -Fxq 'VM SystemUI spans verified' "$result/guest.log"
    elif [[ $ui_geometry == 1 ]]; then
        grep -Fxq 'VM SystemUI geometry verified' "$result/guest.log"
    elif [[ $ui_spin == 1 ]]; then
        grep -Fxq 'VM SystemUI shortspin verified' "$result/guest.log"
    elif [[ $ui_control == 1 ]]; then
        grep -Fxq 'VM SystemUI control verified' "$result/guest.log"
    else
        grep -Fxq 'VM SystemUI codegen verified' "$result/guest.log"
    fi
fi
if [[ -n $format_service ]]; then
    grep -Fxq "VM H4 format service verified" "$result/guest.log"
fi
if [[ -n $yv12 ]]; then
    grep -Fxq "VM H4 YV12 allocator verified" "$result/guest.log"
fi
if [[ ${J72T_VM_LAYERS:-} == 1 ]]; then
    grep -Fxq "VM H4 RGB10_A2 windows required" "$result/guest.log"
    grep -Fxq "VM H4 window pixels and queues verified" "$result/guest.log"
fi
if [[ -n $decode ]]; then
    grep -Fxq "VM HEVC release probe staged" "$result/guest.log"
    grep -Fxq "VM HEVC pixels and looper exit verified" "$result/guest.log"
fi
if [[ -n $video ]]; then
    grep -Fxq "VM HEVC resource and surface policy verified" "$result/guest.log"
    grep -Fq "VM HEVC ByteBuffer verified descriptors=" "$result/guest.log"
    grep -Fq "VM Codec2 Vorbis decisions " "$result/guest.log"
fi
if [[ $usage == trace ]]; then
    grep -Fxq "VM Codec2 output usage diagnostic enabled" "$result/guest.log"
elif [[ -n $usage ]]; then
    grep -Fxq "VM Codec2 Vorbis capability library verified" "$result/guest.log"
    grep -Fq "VM Codec2 Vorbis decisions " "$result/guest.log"
fi
if [[ -n $clock ]]; then
    grep -Fxq "VM DeskClock main activity software Canvas verified" "$result/guest.log"
fi
if [[ -n $wake ]]; then
    grep -Fxq 'VM AudioService partial wake lock and ARM64 services verified' "$result/guest.log"
    grep -Fxq 'VM AudioService startup wake check passed' "$result/guest.log"
fi
if [[ $record == 1 ]]; then
    grep -Fxq "VM gesture tour captured" "$result/guest.log"
    tour=$(sed -n 's/^Private results //p' "$result/guest.log")/touch/recording
    echo "Recording $tour"
    if [[ -n $clock || $bound_tablet == 1 ]]; then
        python3 -IB "$boot/audit-h4-tour.py" --clock-canvas --require-clear "$tour" > "$result/tour-report.json"
    fi
fi
python3 -IB "$boot/report-h4-apps.py" --classic-shortcuts "$result/guest.log" | tee "$result/report.json"
grep -Fq "\"profile\": \"${profile}-animator-zero-regions-shortcuts\"" "$result/report.json"
grep -Eq '"input_focus_s": [0-9]' "$result/report.json"
grep -Fq '"verified_startup_under_30_seconds": true' "$result/report.json"
if [[ -n $prepared ]]; then
    grep -Fq '"runner_to_ready_under_30_seconds": true' "$result/report.json"
fi
if [[ $native_scan == 1 ]]; then grep -Fq '"native_marker_search": true' "$result/report.json"; fi
if [[ $sf_overlap == 1 ]]; then grep -Fq '"sf_gl_backpressure": false' "$result/report.json"; fi
if [[ -n $tap_mode ]]; then grep -Fq '"original_audio_apex": {' "$result/report.json"; fi
if [[ -n $clock ]]; then grep -Fq '"clock_activity": {' "$result/report.json"; fi
if [[ $# -ge 7 ]]; then grep -Fq '"synthetic_power": [' "$result/report.json"; fi
if [[ -n $pcm ]]; then
    grep -Fq '"silent_pcm": {' "$result/report.json"
    if [[ $bounded_pcm != 0 ]]; then
        if [[ $bounded_pcm == repeat || $bounded_pcm == pattern || $bounded_pcm == stream ]]; then
            grep -Fq '"repeat_counters": [' "$result/report.json"
        fi
        if [[ $dma != 0 ]]; then
            grep -Fq '"dma": {' "$result/report.json"
            case $dma in
                reserve) count=$((20 + 4 * six_burst)) ;;
                fine) count=16 ;;
                *) count=6 ;;
            esac
            grep -Fxq "VM silent PCM period count verified $count" "$result/guest.log"
        fi
        if [[ $bounded_pcm == stream ]]; then grep -Fq '"streaming": {' "$result/report.json"; fi
        if [[ $bounded_pcm == pattern || $bounded_pcm == stream ]]; then grep -Fq '"stereo_markers": [' "$result/report.json"; fi
        if [[ $submitted != 0 ]]; then grep -Fq '"submitted_frames": true' "$result/report.json"; fi
        if [[ $submitted == active ]]; then grep -Fq '"active_before_request_ms":' "$result/report.json"; fi
        if [[ $submitted == steady || $submitted == active ]]; then
            grep -Fq '"priming_frames": 1024' "$result/report.json"
            if [[ $reprime == 1 ]]; then
                grep -Fq '"resume_credit_limit_frames": 1024' "$result/report.json"
            else
                grep -Fq '"resume_credit_frames": 0' "$result/report.json"
            fi
        elif [[ $resume_pcm == 1 ]]; then grep -Fq '"resume_credit_frames": 4096' "$result/report.json"; fi
        if [[ $timing_pcm == 1 ]]; then grep -Fq '"refill_timing": {' "$result/report.json"; fi
        if [[ $clock_pcm == 1 ]]; then grep -Fq '"clocked_writer": true' "$result/report.json"; fi
        grep -Fq '"audio_apex": "bounded"' "$result/report.json"
    elif [[ $packaged_pcm == 1 ]]; then
        grep -Fq '"audio_apex": "original"' "$result/report.json"
    fi
    grep -Fq '"decoded_effect": "Effect_Tick.ogg"' "$result/report.json"
fi
if [[ $# == 9 ]]; then grep -Fq '"camera_guard": "' "$result/report.json"; fi
if [[ $# -ge 8 ]]; then grep -Fq '"virtual_backlight": {' "$result/report.json"; fi
if [[ ${J72T_VM_DISPLAY_CYCLE:-0} == 1 ]]; then
    grep -Fq '"display_cycle": {' "$result/report.json"
    if [[ $sf_phase != default ]]; then grep -Fq "\"sf_phase_ms\": $sf_phase" "$result/report.json"; fi
    if [[ $tour_trace != default ]]; then grep -Fq "\"tour_trace\": $tour_trace" "$result/report.json"; fi
    if [[ $hwc_predict != default ]]; then grep -Fq "\"hwc_predict\": $hwc_predict" "$result/report.json"; fi
    if [[ $timed_touch == 1 ]]; then grep -Fq '"z2_timing": {' "$result/report.json"; fi
    if [[ $bound_tablet == 1 ]]; then
        grep -Fq '"compositor_running": true' "$result/report.json"
    fi
fi
exit "$status"
