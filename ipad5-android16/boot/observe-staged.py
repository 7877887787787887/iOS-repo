"""Report fixed milestones from the isolated guest's kernel and Android logs."""
import errno
import hashlib
import json
import mmap
import re
import os
from pathlib import Path
import runpy
import sys
import time

START = b"Booting Linux on physical CPU 0x0"
EVENTS = (
    ("kexec into Android", b"J72VM switched into Android"),
    ("classic Z2 attached", b"J72VM classic Z2 slots checked and tablet attached"),
    ("one processor", b"SMP: Total of 1 processors activated."),
    ("two processors", b"SMP: Total of 2 processors activated."),
    ("interactive modeset", b"J72VM active 768x1024 by "),
    ("portrait modeset", b"J72VM active 1536x2048 by "),
    ("virtual panel dimensions", b"J72VM panel EDID 148x197 mm normal 60 Hz"),
    ("virtual display", b"Initialized vkms"),
    ("virtual display", b"Initialized adbe 1.0.0 for vkms on minor "),
    ("Android kernel", b"rdinit=/j72t-preinit androidboot.hardware=j72t"),
    ("preinit", b"Run /j72t-preinit as init process"),
    ("dual service timer", b"J72t dual timed trial enabled for 420 seconds"),
    ("dual recovery timer", b"J72t dual timed trial enabled for 300 seconds"),
    ("armed recovery", b"J72t Android: recovery-armed"),
    ("failed storage drivers", b"J72t Android: failed-storage-drivers"),
    ("failed data attachment", b"J72t Android: failed-attach-data"),
    ("return announcement", b"J72t Android: return-orchard"),
    ("storage identity", b"J72t board, nonzero HMB and Omarchy partition identity matched"),
    ("checking images", b"J72t Android: image-check"),
    ("mounting images", b"J72t Android: image-mounts"),
    ("temporary storage", b"J72t Android: temporary-storage"),
    ("system digest", b"system.img: OK"),
    ("vendor digest", b"vendor.img: OK"),
    ("first stage", b"init first stage started!"),
    ("second stage", b"init second stage started!"),
    ("SELinux enforcing", b"enforcing=1 old_enforcing=0"),
    ("ADB daemon running", b"service 'adbd' requested start, but it is already running"),
    ("zygote", b"started service 'zygote' has pid"),
    ("SurfaceFlinger", b"started service 'surfaceflinger' has pid"),
    ("Zygote termination", b"Sending signal 9 to service 'zygote' (pid "),
    ("SurfaceFlinger termination", b"Sending signal 9 to service 'surfaceflinger' (pid "),
    ("repeated graphics failures", b"'vendor.graphics.allocator' exited 4 times before boot completed"),
    ("boot completed", b"processing action (sys.boot_completed=1)"),
    ("return requested", b"J72t trial deadline reached, requesting Orchard return"),
    ("Orchard kernel", b"Kernel command line: root=PARTUUID="),
    ("Orchard init", b"Run /init as init process"),
)


def boot_animation(log):
    # init/sigchld_handler.cpp records a oneshot elapsed time on successful
    # exit. Do not request the private init.svc.bootanim property in vendor.
    prefix = b"\xff\xff?init: Service 'bootanim' (pid "
    if b"denied" in log and re.search(rb"denied[^\n\0]*property=init\.svc\.bootanim ", log):
        raise ValueError("Denied bootanim property access")
    count = log.count(prefix)
    if not count:
        return None
    match = re.search(re.escape(prefix) + rb"([1-9]\d{0,6})\) exited with status 0 oneshot service took "
                      rb"(\d{1,4}\.\d{6}) seconds in background\n", log)
    if count != 1 or not match or int(match[1]) >= 4194304 or float(match[2]) <= 0:
        raise ValueError("Inconsistent bootanim process exit")
    return match[2].decode("ascii")


def property_events(log):
    # Restrict these markers to standalone kernel records. In particular,
    # never count an init diagnostic quoting a failed /dev/kmsg write.
    for label, marker in (("SurfaceFlinger", b"J72VM-surfaceflinger-running"),
                          ("SF phase ms 1", b"J72VM-sf-phase-1"),
                          ("SF phase ms 6", b"J72VM-sf-phase-6"),
                          ("SF transaction trace 0", b"J72VM-tour-trace-0"),
                          ("SF transaction trace 1", b"J72VM-tour-trace-1"),
                          ("HWC prediction 0", b"J72VM-hwc-predict-0"),
                          ("HWC prediction 1", b"J72VM-hwc-predict-1"),
                          ("SF layer cache true", b"J72VM-layer-cache-true"),
                          ("SF layer cache false", b"J72VM-layer-cache-false"),
                          ("SF GL backpressure disabled", b"J72VM-sf-no-gl-backpressure"),
                          ("boot completed", b"J72VM-boot-finished"),
                          ("tap decoded", b"J72VM-tap-decoded"),
                          ("tap failed", b"J72VM-tap-error"),
                          ("Zygote and SurfaceFlinger running", b"J72VM-runtime-running"),
                          ("animator window and transition verified zero", b"J72VM-scales-zero"),
                          ("animator duration scale verified zero", b"J72VM-animator-zero"),
                          ("fallback overlay enabled", b"J72VM-fallback-enabled"),
                          ("fallback overlay failed", b"J72VM-fallback-error"),
                          ("system log retention verified", b"J72VM-retention-4m"),
                          ("system log retention verified", b"J72VM-retention-both-16m"),
                          ("main and system 16 MiB verified", b"J72VM-retention-both-16m"),
                          ("system log retention failed", b"J72VM-retention-error"),
                          ("Settings ART verified", b"J72VM-settings-prebuilt"),
                          ("extra ART speed", b"J72VM-apps-speed"),
                          ("extra ART verify", b"J72VM-apps-verify"),
                          ("extra ART failed", b"J72VM-apps-error"),
                          ("system server ART speed", b"J72VM-server-speed"),
                          ("system server ART speed-profile", b"J72VM-server-speed-profile"),
                          ("system server ART failed", b"J72VM-server-error"),
                          ("SF tracing enabled", b"J72VM-sf-trace-enabled"),
                          ("SF tracing disabled", b"J72VM-sf-trace-disabled"),
                          ("SF tracing failed", b"J72VM-sf-trace-error"),
                          ("SF workers 1", b"J72VM-sf-workers-1"),
                          ("SF workers 2", b"J72VM-sf-workers-2"),
                          ("SF workers failed", b"J72VM-sf-workers-error"),
                          ("display pacing verified", b"J72VM-display-60hz"),
                          ("display pacing failed", b"J72VM-display-error"),
                          ("Looper threshold verified", b"J72VM-looper-150"),
                          ("Looper threshold failed", b"J72VM-looper-error"),
                          ("Settings ART failed", b"J72VM-settings-art-error"),
                          ("animator setting failed", b"J72VM-animator-error")):
        if b"\xff\xff?" + marker + b"\0" in log:
            yield label


def motion_evidence(log, seen, elapsed):
    # The activity scan can take longer than the asynchronous settings write.
    # Read the ring again before sampling Home without waiting for the marker.
    for event in property_events(log):
        if event.startswith("animator ") and event not in seen:
            print(f"{elapsed:.3f}s observed {event}", flush=True)
            seen.add(event)


def animation_evidence(log, seen, elapsed):
    animation = boot_animation(log)
    if animation and "boot animation finished" not in seen:
        print(f"Android bootanim exited normally after {animation} s", flush=True)
        print(f"{elapsed:.3f}s observed boot animation finished", flush=True)
        seen.add("boot animation finished")


def recheck_runtime(log, seen, elapsed):
    # Boot completion can be observed just before init handles the compound
    # runtime trigger. Read a fresh snapshot after the launcher frame scan.
    # The oneshot may also exit during the SystemUI or launcher scan.
    animation_evidence(log, seen, elapsed)
    runtime = "Zygote and SurfaceFlinger running"
    if runtime not in seen and runtime in property_events(log):
        print(f"{elapsed:.3f}s observed {runtime}", flush=True)
        seen.add(runtime)


def navigation_evidence(log, observed, elapsed, classic):
    # The fixed printk window can wrap before the optional post-wake or
    # recording checks finish. Keep first observations, including failures.
    if (classic and "classic Z2 swipe" not in observed
            and b"J72VM classic Z2 tracked upward swipe and release" in log):
        print("VM classic Z2 swipe verified", flush=True)
        observed.add("classic Z2 swipe")
    motion_evidence(log, observed, elapsed)
    for event in property_events(log):
        if event.startswith(("display pacing ", "Settings ART ", "fallback overlay ", "tap ")) and event not in observed:
            print(f"{elapsed:.3f}s observed {event}", flush=True)
            observed.add(event)


def scan_windows(ram, decoder, cache, durations=None):
    # A full RAM pass takes over two seconds on a Pi. AOSP places the next
    # display record near FallbackHome, sometimes in a neighboring region.
    # Recheck these regions between batches without excluding other pages.
    chunk = 16 << 20
    def regions():
        end = len(ram)
        for i, base in enumerate(range((end - 1) // chunk * chunk, -1, -chunk)):
            if i % 8 == 0 and cache:
                near = {last + step for last in cache for step in (0, chunk, -chunk)}
                yield from sorted(offset for offset in near if 0 <= offset < end)
            yield base

    fallback = False
    for offset in regions():
        end = min(len(ram), offset + chunk + 16)
        if durations is None:
            rows = ((name, None) for name in decoder["displayed_windows"](ram, offset, end))
        else:
            rows = decoder["window_timings"](ram, offset, end)
        for name, duration in rows:
            if durations is not None and name not in durations:
                durations[name] = duration
                label = "Launcher3" if name.startswith("com.android.launcher3/") else "FallbackHome"
                print(f"Android activity time {label} {duration} ms", flush=True)
            if len(cache) < 2:
                cache.add(offset)
            if name.startswith("com.android.launcher3/"):
                yield "Launcher3 activity displayed"
                return
            if name == "com.android.settings/.FallbackHome" and not fallback:
                fallback = True
                yield "temporary fallback screen"


def renderer_started(records):
    return any(tag == "SurfaceFlinger" and message == "'Enter boot animation'"
               for _, _, tag, message in records)


def ui_events(records):
    for _, _, tag, message in records:
        if (tag == "WindowManager" and message.startswith("'Timeout waiting for drawn: undrawn=")
                and " u0 NotificationShade}" in message):
            yield "notification shade draw timeout"
        elif tag == "PowerManagerService":
            if message.startswith("'Going to sleep due to timeout "):
                yield "screen sleep timeout"
            elif message.startswith("'Waking up from Asleep "):
                yield "screen wake requested"
        elif tag == "BootAnimation" and message.startswith("'BootAnimationStopTiming start time:"):
            yield "boot animation stopping"
        elif tag == "ActivityManager" and message.startswith("'Start proc ") and ":com.android.launcher3/" in message:
            yield "Launcher3 process"
        elif tag == "ActivityTaskManager":
            if (message.startswith("'START u0 ") and "android.intent.category.HOME" in message
                    and "cmp=com.android.launcher3/" in message):
                yield "Launcher3 home requested"
            elif message.startswith("'Activity pause timeout for ") and " com.android.launcher3/" in message:
                yield "Launcher3 pause timeout"
            elif message.startswith("'Activity stop timeout for ") and " com.android.launcher3/" in message:
                yield "Launcher3 stop timeout"
            elif message.startswith("'Displayed com.android.settings/.FallbackHome "):
                yield "temporary fallback screen"
            elif message.startswith("'Displayed com.android.launcher3/"):
                yield "Launcher3 activity displayed"


def milestones(entry, vkms, recovery=""):
    required = {"Android kernel", "preinit", "first stage", "second stage"}
    if entry:
        required.update(("SELinux enforcing", "SurfaceFlinger", "boot completed"))
    else:
        required.update(("Orchard kernel", "Orchard init"))
    if vkms:
        required.add("virtual display")
    if recovery:
        if entry or recovery not in ("--vm-failure", "--vm-dual-failure", "--vm-dual-timed", "--vm-dual-service-failure",
                                     "--vm-dual-service-timed"):
            raise ValueError("Unexpected recovery profile")
        required.add("armed recovery")
        if recovery.startswith("--vm-dual-service-"):
            required.update(("dual service timer", "two processors"))
            if recovery.endswith("-timed"):
                required.add("return requested")
        elif recovery.startswith("--vm-dual-"):
            required.add("dual recovery timer")
        if recovery.endswith("-failure"):
            required.difference_update(("first stage", "second stage"))
            required.update(("failed data attachment", "return announcement"))
    return required


def orchard_log(log):
    # The installed Android trial and the returning Orchard kernel both
    # have a root PARTUUID. Only the former runs the J72t preinit.
    return (b"Kernel command line: root=PARTUUID=" in log and
            b"rdinit=/j72t-preinit" not in log)


def service_expired(ram, anchor):
    # The H4 kernel's 128 KiB printk ring can overwrite the boot banner.
    # Retain the original ring location and exclude the compiled format string.
    if anchor < 0:
        return False
    # printk records have explicit lengths. Stale bytes can follow the last
    # character, so do not require a C-string terminator in the ring.
    marker = b"\xff\xff?reboot: J72t trial deadline reached, requesting Orchard return"
    return ram.find(marker, max(0, anchor - 131072), anchor + 131072) >= 0


def next_boot_banner(ram, start, fd):
    # Reading a tmpfs hole through mmap allocates its pages. Before the
    # kernel writes printk, avoid faulting in 2 GiB on the observer CPU.
    # START contains no NUL, so it cannot span a hole. Concurrent writes
    # behind the cursor will be picked up on the next observation pass.
    if fd is None or not hasattr(os, "SEEK_DATA"):
        return ram.find(START, start)
    while start < len(ram):
        try:
            begin = os.lseek(fd, start, os.SEEK_DATA)
            end = os.lseek(fd, begin, os.SEEK_HOLE)
        except OSError as exc:
            if exc.errno == errno.ENXIO:
                return -1
            if exc.errno in (errno.EINVAL, errno.ENOTSUP):
                return ram.find(START, start)
            raise
        if not start <= begin < end <= len(ram):
            return ram.find(START, start)
        hit = ram.find(START, begin, end)
        if hit >= 0:
            return hit
        start = end
    return -1


def find_boot_log(ram, orchard, expanded=False, fd=None):
    # kexec can leave the previous printk ring intact at a different address.
    # Bound each search at the next ring so two kernels never share evidence.
    pos = next_boot_banner(ram, 0, fd)
    while pos >= 0:
        end = ram.find(START, pos + 1, pos + 524288)
        log = ram[pos:end if end >= 0 else pos + 524288]
        matches = orchard_log(log) if orchard else b"rdinit=/j72t-preinit" in log
        # A resized ring leaves a stale copy of the early boot banner.
        if expanded and not orchard:
            matches = (matches and b"log_buf_len=512K printk.devkmsg=on" in log
                       and b"early log buf free:" in log)
        if matches:
            return pos
        pos = end if end >= 0 else next_boot_banner(ram, pos + 524288, fd)
    return -1


def observe(path, timeout, vkms=False, entry=False, follow_home=False, recovery="", switch=False, portrait=False, timed_home=False, launch_ns=None, interactive=False, single_cpu=False):
    seen = set()
    required = milestones(entry, vkms, recovery)
    if portrait:
        required.update(("interactive modeset" if interactive else "portrait modeset",
                         "one processor" if single_cpu else "two processors"))
    if switch:
        required.add("kexec into Android")
    home_deadline = None
    preview = None
    if (path.parent / "adbe-preview").is_file():
        preview = runpy.run_path(str(Path(__file__).with_name("read-vkms-preview.py")))
    if entry:
        decoder = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
        records = decoder["records"]
        if decoder.get("native_find") is not None:
            print("VM native log marker search enabled", flush=True)
    next_scan = 0
    start = launch_ns / 1e9 if launch_ns is not None else time.monotonic()
    cache = set()
    durations = {}
    offset = -1
    expanded = os.getenv("J72T_VM_INIT_LOG") == "1"
    service_anchor = -1
    boot_event = None
    if os.getenv("J72T_VM_EVENT"):
        boot_event = runpy.run_path(str(Path(__file__).with_name("h4-boot-event.py")))
        activation = set()
    frequency = None
    if os.getenv("J72T_VM_FREQ"):
        frequency = runpy.run_path(str(Path(__file__).with_name("h4-vm-frequency.py")))
        policy_khz = json.loads((path.parent / "frequency.json").read_text())[0]
    while time.monotonic() - start < timeout:
        if path.is_file() and path.stat().st_size == 2 << 30:
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("Missing 2 GiB guest memory file")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
        while path.exists() and time.monotonic() - start < timeout:
            if recovery == "--vm-dual-service-timed" and "return requested" not in seen:
                if service_anchor < 0 and offset >= 0 and "dual service timer" in seen:
                    service_anchor = offset
                if service_expired(ram, service_anchor):
                    print(f"{time.monotonic()-start:.3f}s observed return requested", flush=True)
                    seen.add("return requested")
                elif (service_anchor >= 0 and "second stage" in seen and
                      ram[service_anchor:service_anchor+len(START)] != START):
                    # Do not search the entire guest for an expired Android banner.
                    time.sleep(0.05)
                    continue
            returning = not entry and "Android kernel" in seen and (
                "return announcement" in seen or "return requested" in seen or
                (recovery != "--vm-dual-service-timed" and "second stage" in seen and offset >= 0 and
                 b"kexec_core: Starting new kernel" in ram[offset:offset+524288]))
            if returning or offset < 0 or (not entry and ram[offset:offset+len(START)] != START):
                cold_fd = f.fileno() if entry and timed_home and not returning else None
                offset = find_boot_log(ram, returning or (not entry and "second stage" in seen),
                                       expanded, cold_fd)
            if offset >= 0:
                end = ram.find(START, offset + 1, offset + 524288)
                log = ram[offset:end if end >= 0 else offset + 524288]
                orchard = not entry and orchard_log(log)
                if expanded and not orchard and "expanded log" not in seen:
                    print("VM expanded init log verified", flush=True)
                    seen.add("expanded log")
                if boot_event and not orchard:
                    boot_event["observe"](log, activation)
                if frequency and "policy registered" not in seen and frequency["registered"](log, policy_khz):
                    print(f"VM guest policy registered {policy_khz} kHz", flush=True)
                    seen.add("policy registered")
                if timed_home:
                    for name in property_events(log):
                        if name not in seen:
                            print(f"{time.monotonic()-start:.3f}s observed {name}", flush=True)
                            seen.add(name)
                for name, marker in EVENTS:
                    if name.startswith("Orchard") != orchard or name in seen:
                        continue
                    if marker in log:
                        print(f"{time.monotonic()-start:.3f}s observed {name}", flush=True)
                        seen.add(name)
                if timed_home and os.getenv("J72T_VM_SERVICE_CHECK") == "1":
                    animation_evidence(log, seen, time.monotonic() - start)
                if (timed_home and os.getenv("J72T_VM_SERVICE_CHECK") == "1" and
                        "boot completed" in seen and "SystemUI services ready" not in seen):
                    check = runpy.run_path(str(Path(__file__).with_name("check-h4-systemui.py")))
                    start_record = check["service_record"](ram)
                    duration = start_record[-1]
                    print(f"Android SystemUI StartServices {duration} ms", flush=True)
                    print(f"{time.monotonic()-start:.3f}s observed SystemUI services ready", flush=True)
                    seen.add("SystemUI services ready")
                # printk can rate-limit init service messages. A structured
                # renderer event proves activity independently of init's PID.
                if (timed_home and time.monotonic() - start < 40 and "boot completed" in seen and
                        "Launcher3 activity displayed" not in seen and time.monotonic() >= next_scan):
                    for event in scan_windows(ram, decoder, cache, durations):
                        if event not in seen:
                            print(f"{time.monotonic()-start:.3f}s observed {event} via logd", flush=True)
                            seen.add(event)
                    next_scan = time.monotonic() + 0.2
                elif (entry and "second stage" in seen and time.monotonic() >= next_scan
                      and (not timed_home or time.monotonic() - start >= 40)):
                    next_scan = time.monotonic() + 15
                    tags = (b"BootAnimation", b"ActivityManager", b"ActivityTaskManager",
                            b"PowerManagerService", b"WindowManager")
                    if "SurfaceFlinger" not in seen:
                        tags += (b"SurfaceFlinger",)
                    rows = list(records(ram, tags=tags))
                    events = set(ui_events(rows))
                    for component in decoder["displayed_windows"](ram):
                        if component.startswith("com.android.launcher3/"):
                            events.add("Launcher3 activity displayed")
                        elif component == "com.android.settings/.FallbackHome":
                            events.add("temporary fallback screen")
                    if renderer_started(rows):
                        events.add("SurfaceFlinger")
                    for event in sorted(events - seen):
                        print(f"{time.monotonic()-start:.3f}s observed {event} via logd", flush=True)
                        seen.add(event)
                if recovery.endswith("-failure") and seen.intersection(("first stage", "second stage")):
                    raise SystemExit("Injected failure did not stop Android startup")
                if required <= seen:
                    if frequency and "policy registered" not in seen:
                        raise ValueError("Missing virtual policy registration at boot")
                    if entry and follow_home and "Launcher3 activity displayed" not in seen:
                        if home_deadline is None:
                            home_deadline = min(start + timeout - 5, time.monotonic() + 600)
                        if time.monotonic() < home_deadline:
                            time.sleep(0.05 if timed_home or recovery == "--vm-dual-service-timed" else 1)
                            continue
                        if portrait:
                            raise SystemExit("Missing Launcher3 display after portrait boot")
                        print("Boot complete. Launcher3 display remains unconfirmed.", flush=True)
                    if preview:
                        deadline = min(start + timeout - 3, time.monotonic() + 10)
                        last_preview = 0
                        while time.monotonic() < deadline:
                            if last_preview and os.getenv("J72T_VM_BOUND_TABLET") == "1":
                                frame = preview["snapshot"](path.parent, after=last_preview, deadline=deadline)
                            else:
                                frame = preview["snapshot"](path.parent)
                            last_preview, _, fmt, _, rgb = frame
                            # Read after the RAM scan and before timestamping the frame.
                            # The service evidence must predate Home in the final report.
                            latest = ram[offset:end if end >= 0 else offset + 524288]
                            if timed_home and os.getenv("J72T_VM_SERVICE_CHECK") == "1":
                                recheck_runtime(latest, seen, time.monotonic() - start)
                            if os.getenv("J72T_VM_NO_ANIM") == "1":
                                motion_evidence(latest, seen, time.monotonic() - start)
                            if preview["launcher_sample"](fmt, rgb):
                                print(f"{time.monotonic()-start:.3f}s observed AR24 launcher frame", flush=True)
                                break
                            if os.getenv("J72T_VM_BOUND_TABLET") != "1":
                                time.sleep(0.05)
                        else:
                            print("VM runtime failure: missing AR24 launcher frame", flush=True)
                            raise SystemExit(1)
                    focus_delivered = False
                    if timed_home and os.getenv("J72T_VM_SERVICE_CHECK") == "1":
                        recheck_runtime(ram[offset:end if end >= 0 else offset + 524288],
                                        seen, time.monotonic() - start)
                        if boot_event:
                            boot_event["verify"](activation, os.environ["J72T_VM_EVENT_LOOKUP"] == "1")
                        # Confirm delivery before the first automated gesture.
                        if not check["launcher_focused"](ram, *start_record[:2]):
                            raise ValueError("Missing Quickstep input focus")
                        focus_delivered = True
                        print(f"{time.monotonic()-start:.3f}s observed Launcher3 input focus", flush=True)
                    if portrait:
                        scan_start = time.monotonic()
                        for event in sorted(set(decoder["native_faults"](ram))):
                            print(f"{time.monotonic()-start:.3f}s observed {event} via logd", flush=True)
                        print("VM native signal scan finished", flush=True)
                        print(f"VM native scan duration ms {(time.monotonic()-scan_start)*1000:.1f}", flush=True)
                        if (path.parent / "h4-selftest").is_file():
                            if os.environ.get("J72T_VM_CPU_TRACE") == "1":
                                samples = list(decoder["worker_samples"](ram))
                                print(f"VM diagnostic retained {len(samples)} CPU records", flush=True)
                                for seq, process, thread, cpu, nice in samples:
                                    print(f"VM CPU seq {seq} {process} {thread} {cpu}% nice {nice}", flush=True)
                            # Collect before navigation can displace the original logd entries.
                            trace = os.environ.get("J72T_VM_PACING") == "trace"
                            if trace:
                                timeline = runpy.run_path(str(Path(__file__).with_name("profile-h4-launch.py")))
                                marks = timeline["taskbar_events"](ram)
                                report = timeline["taskbar_report"](ram, marks)
                                if not report:
                                    print("VM Quickstep timestamps incomplete", flush=True)
                                for line in report:
                                    print(line, flush=True)
                                samples = timeline["scheduler_samples"](ram, marks[0][1]) if marks else []
                                rows = timeline["scheduler_report"](ram, marks, samples=samples)
                                for line in rows or ["VM Launcher CPU samples unavailable"]:
                                    print(line, flush=True)
                                loads = timeline["load_report"](ram, marks, samples)
                                for line in loads or ["VM process CPU unavailable"]:
                                    print(line, flush=True)
                                if os.environ.get("J72T_VM_DUAL_DRIVER"):
                                    calls = timeline["driver_report"](ram, marks, samples)
                                    for line in calls or ["VM GPU timings unavailable"]:
                                        print(line, flush=True)
                            runner = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
                            def ring():
                                if expanded:
                                    return ram[offset:end if end >= 0 else offset+524288]
                                return ram[max(0, offset-131072):offset+131072]
                            volume = early_volume = None
                            if os.getenv("J72T_VM_VOLUME_GROUPS") == "1":
                                volume = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
                            audio = None
                            audio_counts = set()
                            audio_marks = set()
                            tap_events = set()
                            speaker_events = set()
                            stream_marks = set()
                            dma_marks = set()
                            refills = set()
                            sync_rows = set()
                            timing_pcm = os.getenv("J72T_VM_TIMING_PCM") == "1"
                            dma_pcm = os.getenv("J72T_VM_DMA_PCM")
                            pcm_mode = os.getenv("J72T_VM_BOUNDED_PCM")
                            playing = False
                            if os.environ.get("J72T_VM_PCM"):
                                audio = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))
                                audio_pid = audio["route"](ring())
                                print("VM silent PCM speaker route verified", flush=True)
                            camera_early = None
                            power_blank = None
                            power_early = None
                            live_audit = None
                            sf_start = None
                            def checkpoint(*, camera=False, power=False, audit=False, blank=False):
                                nonlocal power_blank
                                nonlocal playing, camera_early, early_volume, power_early, live_audit, sf_start
                                if verify_graphics and sf_start is None and "virtual panel dimensions" in seen:
                                    sf_start = sf_probe.sample(ram, final=power or blank or audit)
                                    if sf_start is not None:
                                        print("VM SurfaceFlinger property tree before sleep", sf_start, flush=True)
                                if audit:
                                    if power_early is None or live_audit is not None:
                                        raise ValueError("Invalid live Android power checkpoint")
                                    probe = runpy.run_path(str(Path(__file__).with_name("check-h4-cycle.py")))
                                    live_audit = probe["wait_for_audit"](
                                        lambda: decoder["text_entries"](ram, b"J72VMPmAudit"), *start_record[:2],
                                        sf_pid=live_ids["surfaceflinger"] if verify_graphics else None)
                                    if os.getenv("J72T_VM_TIMED_TOUCH") == "1":
                                        pattern = rb"\xff\xff\?J72VM Z2 time (\d+) (\d+) (\d+) (\d+) (\d+) end"
                                        samples = sorted(tuple(map(int, row)) for row in re.findall(pattern, ring()))
                                        print("VM timed Z2 samples", json.dumps(samples), flush=True)
                                    print("VM live sleep audit observed", live_audit, flush=True)
                                    print("VM Android compositor audit running", live_audit, flush=True)
                                    return
                                if blank:
                                    if power_blank is not None or power_early is not None:
                                        raise ValueError("Unexpected blank checkpoint")
                                    cycle_probe = runpy.run_path(str(Path(__file__).with_name("check-h4-cycle.py")))
                                    power_blank = list(decoder["power_entries"](ram, start_record[0]))
                                    print("VM blank power events", cycle_probe["transitions"](
                                        power_blank, *start_record[:2]), flush=True)
                                    return
                                if power:
                                    if power_blank is None or power_early is not None:
                                        raise ValueError("Repeated power checkpoint")
                                    # The active probe decodes the tap only after the 32 s stream.
                                    if verify_graphics and audio:
                                        tap_events.update(decoder["text_entries"](ram, b"J72SFX"))
                                        print("VM speaker and tap records before power",
                                              len(speaker_events), len(tap_events), flush=True)
                                    cycle_probe = runpy.run_path(str(Path(__file__).with_name("check-h4-cycle.py")))
                                    # Keep the driver's measured geometry and marker counts even
                                    # when the later Android power checks abort the combined trial.
                                    if dma_pcm:
                                        pcm_ring = ring()
                                        stream_marks.update(audio["stream_evidence"](pcm_ring))
                                        dma_marks.update(audio["dma_evidence"](pcm_ring))
                                        if timing_pcm:
                                            refills.update(audio["refill_evidence"](pcm_ring))
                                            sync_rows.update(audio["sync_evidence"](pcm_ring))
                                        if timing_pcm:
                                            print("VM PCM refill before power", sorted(refills), flush=True)
                                        print("VM PCM before power check", sorted(stream_marks),
                                              sorted(dma_marks), flush=True)
                                    power_early = list(decoder["power_entries"](ram, start_record[0]))
                                    print("VM early power events", cycle_probe["transitions"](
                                        power_early, *start_record[:2]), flush=True)
                                    return
                                if camera:
                                    if camera_early is not None:
                                        raise ValueError("Repeated camera checkpoint")
                                    camera_early = check["camera_sample"](ram, *start_record[:2])
                                    print("VM early camera records", len(camera_early[0]),
                                          len(camera_early[1]), flush=True)
                                    return
                                # Snapshot after the first drawer round trip. Scanning guest
                                # RAM before the first input delays the measured swipe.
                                if volume and early_volume is None:
                                    early_volume = volume["snapshot"](ram)
                                    print("VM audio engine records after first return",
                                          len(early_volume[b"AHAL_Config"]), flush=True)
                                if audio:
                                    playing |= audio["started"](ring(), audio_pid)
                                    audio_counts.update(audio["counter_evidence"](ring()))
                                    if verify_graphics and playing and not speaker_events:
                                        speaker_events.update(decoder["text_entries"](ram, b"J72PCM"))
                                    if pcm_mode in ("pattern", "stream"):
                                        audio_marks.update(audio["marker_evidence"](ring()))
                                        if pcm_mode == "stream":
                                            pcm_ring = ring()
                                            stream_marks.update(audio["stream_evidence"](pcm_ring))
                                            if dma_pcm:
                                                dma_marks.update(audio["dma_evidence"](pcm_ring))
                                                if timing_pcm:
                                                    refills.update(audio["refill_evidence"](pcm_ring))
                                                    sync_rows.update(audio["sync_evidence"](pcm_ring))
                                if os.environ.get("J72T_VM_PACING", "off") != "off":
                                    current = ram[offset:end if end >= 0 else offset + 524288]
                                    navigation_evidence(current, seen, time.monotonic()-start,
                                                        bool(os.environ.get("J72T_VM_CLASSIC_TOUCH")))
                            pending_graphics = False
                            verify_graphics = expanded and bool(os.getenv("J72T_VM_PREPARED"))
                            if verify_graphics:
                                graphics = runpy.run_path(str(Path(__file__).with_name("audit-graphics-services.py")))
                                sf_probe = graphics["LiveProperty"]()
                                live_ids = graphics["live_domains"](ring())
                                print("VM graphics service domains", live_ids, flush=True)
                            timing = runner["run"](path.parent, Path(os.environ["J72T_VM_H4_CHECK"]),
                                                   origin=start, ring=ring, checkpoint=checkpoint,
                                                   focus_delivered=focus_delivered)
                            if os.getenv("J72T_VM_SERVICE_CHECK") == "1":
                                if check["service_record"](ram) != start_record:
                                    raise ValueError("SystemUI process evidence changed")
                                print("VM SystemUI startup record rechecked after navigation", flush=True)
                                if verify_graphics:
                                    panel = None
                                    if "virtual panel dimensions" in seen:
                                        panel = graphics["panel_pid"](ring())
                                        if sf_start is None:
                                            raise ValueError("Missing early SurfaceFlinger property checkpoint")
                                    try:
                                        graphics["check_retained"](ram, decoder, live_ids, panel, sf_start=sf_start)
                                    except graphics["MissingProperty"] as exc:
                                        print("VM graphics property pending", exc, flush=True)
                                        pending_graphics = True
                                if os.getenv("J72T_VM_UI_DRIVER"):
                                    jit_rows = decoder["text_entries"](ram, b"J72UiJit")
                                    if os.getenv("J72T_VM_UI_TIMING") == "1":
                                        if any(jit_rows):
                                            raise ValueError("Unexpected JIT change during driver timing")
                                        spans = runpy.run_path(str(Path(__file__).with_name("audit-h4-ui-driver.py")))
                                        result_gpu = spans["audit"](ram, start_record)
                                        print("VM SystemUI driver calls", json.dumps(result_gpu, sort_keys=True),
                                              flush=True)
                                        print("VM SystemUI spans verified", flush=True)
                                    elif os.getenv("J72T_VM_UI_GEOMETRY") == "1":
                                        if any(jit_rows):
                                            raise ValueError("Unexpected full SystemUI compiler override")
                                        check["geometry"](start_record, decoder["text_entries"](ram, b"J72UiGeom"))
                                        print("VM SystemUI geometry verified", flush=True)
                                    elif os.getenv("J72T_VM_UI_SPIN") == "1":
                                        if any(jit_rows):
                                            raise ValueError("Unexpected JIT marker with short worker polling")
                                        print("VM SystemUI shortspin verified", flush=True)
                                    elif os.getenv("J72T_VM_UI_CONTROL") == "1":
                                        if any(jit_rows):
                                            raise ValueError("Unexpected JIT marker on control driver")
                                        print("VM SystemUI control verified", flush=True)
                                    else:
                                        check["codegen"](start_record, jit_rows)
                                        print("VM SystemUI codegen verified", flush=True)
                            if os.environ.get("J72T_VM_POWER"):
                                power = runpy.run_path(str(Path(__file__).with_name("check-h4-power.py")))
                                power_samples = power["paired"](decoder["text_entries"](ram, b"J72VMPower"),
                                                                decoder["text_entries"](ram, b"J72VMPowerCopy"))
                                print("VM BatteryService samples", json.dumps(power_samples, sort_keys=True), flush=True)
                                print("VM synthetic power verified offline USB AC unplugged", flush=True)
                            if os.getenv("J72T_VM_LIGHTS") == "1":
                                lights = runpy.run_path(str(Path(__file__).with_name("check-h4-lights.py")))
                                readings, counts = power["paired_records"](
                                    decoder["text_entries"](ram, b"J72VMLight"),
                                    decoder["text_entries"](ram, b"J72VMDwiCopy"))
                                print("VM brightness sample counts", *counts, flush=True)
                                levels = lights["verify"](readings, ring())
                                print("VM virtual backlight writer verified", *levels, flush=True)
                            if os.getenv("J72T_VM_DISPLAY_CYCLE") == "1":
                                cycle = runpy.run_path(str(Path(__file__).with_name("check-h4-cycle.py")))
                                pm_entries = list(decoder["power_entries"](ram, start_record[0]))
                                if os.getenv("J72T_VM_BOUND_TABLET") == "1":
                                    if power_early is None:
                                        raise ValueError("Missing power checkpoint")
                                    print("VM late power events", cycle["transitions"](
                                        pm_entries, *start_record[:2]), flush=True)
                                    # Merge raw records before checking order and audit bounds.
                                    # transitions() deduplicates exact event copies across scans.
                                    pm_entries.extend(power_blank)
                                    pm_entries.extend(power_early)
                                    audit_seq = cycle["sleep_audit"](decoder["text_entries"](
                                        ram, b"J72VMPmAudit"), *start_record[:2],
                                        sf_pid=live_ids["surfaceflinger"] if verify_graphics else None)
                                    if audit_seq != live_audit:
                                        raise ValueError("Android sleep audit changed after exit")
                                    if any(seq >= audit_seq for seq, _ in cycle["transitions"](
                                            pm_entries, *start_record[:2])):
                                        raise ValueError("Power event after Android sleep audit")
                                    print("VM Android sleep audit verified", audit_seq, flush=True)
                                    print("VM Android compositor audit verified", audit_seq, flush=True)
                                cycle["framework"](pm_entries, *start_record[:2])
                                if os.getenv("J72T_VM_AUDIO_WAKE"):
                                    cycle["check_startup_power"](pm_entries, decoder["text_entries"](
                                        ram, b"SystemServerTiming"), start_record[0])
                                    print("VM AudioService startup wake check passed", flush=True)
                                print("VM display cycle verified", json.dumps(timing, sort_keys=True), flush=True)
                            if os.getenv("J72T_VM_CAMERA"):
                                if camera_early is None:
                                    raise ValueError("Missing camera checkpoint")
                                evidence = check["camera_guard"](ram, *start_record[:2], early=camera_early)
                                print("VM camera identity", json.dumps(evidence, sort_keys=True), flush=True)
                                print("VM Camera2 zero devices handled", flush=True)
                            if audio:
                                playing |= audio["started"](ring(), audio_pid)
                                speaker_events.update(decoder["text_entries"](ram, b"J72PCM"))
                                probe = list(speaker_events)
                                if pcm_mode == "stream":
                                    # Preserve the long probe even if an earlier short track fails.
                                    pcm_ring = ring()
                                    stream_marks.update(audio["stream_evidence"](pcm_ring))
                                    if dma_pcm:
                                        dma_marks.update(audio["dma_evidence"](pcm_ring))
                                        if timing_pcm:
                                            refills.update(audio["refill_evidence"](pcm_ring))
                                            sync_rows.update(audio["sync_evidence"](pcm_ring))
                                    if sync_rows:
                                        print("VM PCM post-stop samples", json.dumps(sorted(sync_rows)), flush=True)
                                    events = set(decoder["text_entries"](ram, b"J72Stream"))
                                    presentations = set(decoder["text_entries"](ram, b"J72Present"))
                                    if os.getenv("J72T_VM_SUBMITTED_PCM") == "active":
                                        backup = set(decoder["text_entries"](ram, b"J72Backup"))
                                        print("VM paired presentation counts", len(presentations), len(backup),
                                              flush=True)
                                        try:
                                            presentations = audio["paired_presentations"](presentations, backup)
                                        except ValueError:
                                            for label, rows in (("primary", presentations), ("backup", backup)):
                                                for uid, pid, seq, level, body in sorted(rows):
                                                    print("VM PCM mismatch", label, uid, pid, seq, level, len(body),
                                                          bool(audio["PRESENT"].fullmatch(body)),
                                                          hashlib.sha256(body).hexdigest(), flush=True)
                                            raise
                                    print("VM PCM presentation samples", sorted(presentations), flush=True)
                                    print("VM PCM stream samples", sorted(events), sorted(stream_marks), flush=True)
                                    if dma_pcm:
                                        print("VM PCM DMA samples", sorted(dma_marks), flush=True)
                                        if timing_pcm:
                                            print("VM PCM refill samples", sorted(refills), flush=True)
                                codec_clients = list(decoder["text_entries"](ram, b"Codec2Client"))
                                tap_events.update(decoder["text_entries"](ram, b"J72SFX"))
                                print("VM unique speaker and tap records", len(set(probe)), len(tap_events), flush=True)
                                audio["decoded"](probe, tap_events,
                                                 decoder["text_entries"](ram, b"AS.SfxHelper"),
                                                 decoder["text_entries"](ram, b"SoundPool::Sound"),
                                                 codec_clients)
                                print("VM SoundPool decoded Effect_Tick.ogg", flush=True)
                                alsa = list(decoder["text_entries"](ram, b"AHAL_StreamAlsa"))
                                if os.getenv("J72T_VM_TAP") == "packaged-pcm":
                                    warnings = {row for row in alsa if row[3] >= 5}
                                    name = "bounded" if pcm_mode in ("1", "repeat", "pattern", "stream") else "original"
                                    print("VM", name, "audio retained warnings", len(warnings), flush=True)
                                    for _, _, seq, level, message in sorted(warnings)[:5]:
                                        print("VM", name, "audio diagnostic", seq, level, repr(message[:110]), flush=True)
                                audio["verify"](playing, probe,
                                                decoder["text_entries"](ram, b"AudioSystem"),
                                                alsa,
                                                audio_pid, *start_record[:2])
                                if pcm_mode in ("1", "repeat", "pattern", "stream"):
                                    audio_counts.update(audio["counter_evidence"](ring()))
                                    clocks = set(decoder["text_entries"](ram, b"J72TrackClock"))
                                    print("VM PCM clock records", sorted(clocks), flush=True)
                                    print("VM PCM driver records", sorted(audio_counts), flush=True)
                                    evidence = audio["measured"](audio_counts, audio_pid, probe, clocks)
                                    print("VM PCM counters verified", json.dumps(evidence, sort_keys=True), flush=True)
                                    if pcm_mode in ("repeat", "pattern", "stream"):
                                        replay = set(decoder["text_entries"](ram, b"J72Repeat"))
                                        print("VM PCM repeat records", sorted(replay), flush=True)
                                        if pcm_mode in ("pattern", "stream"):
                                            audio_marks.update(audio["marker_evidence"](ring()))
                                            print("VM PCM stereo records", sorted(audio_marks), flush=True)
                                        extra = audio["repeated"](audio_counts, audio_pid, probe, replay,
                                                                  tap_events, evidence)
                                        print("VM PCM repeat verified", json.dumps(extra, sort_keys=True), flush=True)
                                        if pcm_mode in ("pattern", "stream"):
                                            if any(row[0] != audio_pid for row in audio_marks):
                                                raise ValueError("Unrelated stereo stream")
                                            marks = [list(row[1:]) for row in sorted(audio_marks)]
                                            audio["stereo"](evidence, extra, marks)
                                            print("VM PCM stereo verified", json.dumps(marks), flush=True)
                                        if pcm_mode == "stream":
                                            records = audio["presentation_records"](presentations, clocks, replay)
                                            audio["presentation"](evidence, extra, marks, records)
                                            print("VM PCM presentation verified", json.dumps(records, sort_keys=True),
                                                  flush=True)
                                            stream = audio["streamed"](audio_counts, audio_pid, replay, events,
                                                                       tap_events, stream_marks, extra[-1])
                                            print("VM PCM stream verified", json.dumps(stream, sort_keys=True), flush=True)
                                            if dma_pcm:
                                                geometry = audio["dma_interval"](
                                                    dma_marks, audio_pid, stream, fine=dma_pcm in ("fine", "reserve"),
                                                    reserve=dma_pcm == "reserve",
                                                    six_burst=os.getenv("J72T_VM_SIX_BURST") == "1")
                                                print("VM PCM DMA verified", json.dumps(geometry, sort_keys=True), flush=True)
                                                if timing_pcm:
                                                    if sync_rows:
                                                        audio["sync_record"](sync_rows, stream, audio_pid)
                                                    times = audio["refill_interval"](refills, audio_pid, stream, geometry)
                                                    print("VM PCM refill verified", json.dumps(times, sort_keys=True), flush=True)
                                print("VM silent PCM playback verified", flush=True)
                                if volume:
                                    if early_volume is None:
                                        raise ValueError("Missing early volume checkpoint")
                                    result = volume["audit"](ram, groups=True, early=early_volume)
                                    print("VM explicit volume policy verified",
                                          json.dumps(result, sort_keys=True), flush=True)
                                pair = os.getenv("J72T_VM_VIDEO_CODECS")
                                if pair or os.getenv("J72T_VM_MEDIA_PROFILE"):
                                    video = audio["picture_profile"](
                                        probe, decoder["text_entries"](ram, b"J72SFX"),
                                        decoder["text_entries"](ram, b"CCodec"),
                                        decoder["text_entries"](ram, b"MediaCodec"))
                                    print("VM MediaCodec HEVC missing picture service", video, flush=True)
                                    print("VM MediaCodec Vorbis profile check passed", flush=True)
                                    if pair or os.getenv("J72T_VM_CODEC_USAGE") not in (None, "trace"):
                                        rows = list(decoder["text_entries"](ram, b"J72Codec"))
                                        if pair:
                                            clients = list(decoder["text_entries"](ram, b"CCodec"))
                                            if os.getenv("J72T_VM_VIDEO_PROBE"):
                                                key = audio["hevc_pixels"](
                                                    decoder["text_entries"](ram, b"J72Video"), rows, clients, codec_clients)
                                                rows = [r for r in rows if r[:2] != key]
                                                print("VM HEVC pixels and looper exit verified", flush=True)
                                                if os.getenv("J72T_VM_LAYERS") == "1":
                                                    audio["layer_windows"](decoder["text_entries"](ram, b"J72Layers"), key)
                                                    print("VM H4 window pixels and queues verified", flush=True)
                                            count = audio["video_check"](
                                                rows, clients,
                                                audio["resource_failures"](ram, decoder["HEADER"]), video)
                                            print("VM HEVC ByteBuffer verified descriptors=" + str(count), flush=True)
                                            rows = [r for r in rows if not r[4].startswith(b"[c2.android.hevc.decoder#")]
                                        caps = audio["capability_check"](
                                            probe, decoder["text_entries"](ram, b"J72SFX"),
                                            rows,
                                            decoder["text_entries"](ram, b"Codec2-ComponentInterface"),
                                            decoder["text_entries"](ram, b"mediaserver"))
                                        print("VM Codec2 Vorbis decisions", json.dumps(caps, sort_keys=True),
                                              flush=True)
                            if pending_graphics:
                                # Keep independent wake and audio evidence. Retry the
                                # complete check once, never merge partial observations.
                                graphics["check_retained"](ram, decoder, live_ids, panel, sf_start=sf_start)
                            if trace:
                                events = timeline["wake_report"](ram, marks, samples)
                                for line in events or ["VM Launcher trace unavailable or incomplete"]:
                                    print(line, flush=True)
                                for seq, app, kind, ms, handler, code in decoder["slow_dispatch"](ram):
                                    print(f"VM Looper {seq} {app} {kind} {ms} ms {handler} {code}", flush=True)
                                print("VM Looper scan finished", flush=True)
                            if (os.environ.get("J72T_VM_SETTINGS_ART") or os.environ.get("J72T_VM_FALLBACK_APK")
                                    or os.environ.get("J72T_VM_PACING", "off") != "off"):
                                final = ram[offset:end if end >= 0 else offset + 524288]
                                navigation_evidence(final, seen, time.monotonic()-start,
                                                    bool(os.environ.get("J72T_VM_CLASSIC_TOUCH")))
                                for event in set(property_events(final)) - seen:
                                    if event.startswith(("Settings ART ", "extra ART ", "SF tracing ", "SF workers ",
                                                         "fallback overlay ", "system server ART ",
                                                         "display pacing ", "Looper threshold ")):
                                        print(f"{time.monotonic()-start:.3f}s observed {event}", flush=True)
                    if "boot completed" not in seen:
                        print("Android boot completion was not observed. Only the return path passed.", flush=True)
                    return
            time.sleep(0.05 if timed_home or recovery == "--vm-dual-service-timed" else 1)
    if required <= seen:
        if portrait and "Launcher3 activity displayed" not in seen:
            raise SystemExit("Missing Launcher3 display after portrait boot")
        print("Boot complete. Launcher3 display remains unconfirmed.", flush=True)
        return
    raise SystemExit("Missing milestones: " + ", ".join(sorted(required - seen)))


if __name__ == "__main__":
    observe(Path("ram"), int(sys.argv[1]), "--vkms" in sys.argv[2:], "--vm-entry" in sys.argv[2:],
            single_cpu="--single-cpu" in sys.argv[2:],
            interactive="--interactive" in sys.argv[2:],
            timed_home="--timed-home" in sys.argv[2:],
            launch_ns=next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--start-ns=")), None),
            portrait="--portrait" in sys.argv[2:], switch="--switch" in sys.argv[2:],
            follow_home=True, recovery=next((a for a in sys.argv[2:] if a.startswith("--vm-") and a != "--vm-entry"), ""))
