"""Observe the isolated Android guest through startup and the first idle period."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import time

PROGRESS = re.compile(
    r"SystemServerTiming: (?:OnBootPhase_|Start|Make|UpdatePackagesIfNeeded|ActivityManagerReady)"
    r"|Finished scanning system apps|Boot is finished|android.intent.action.BOOT_COMPLETED"
    r"|StartAppWidgetService|AppWidgetServiceImpl:|SystemUserUnlock took"
    r"|Start proc \d+:com\.android\.(?:systemui|launcher3)")
DISPLAYED = re.compile(r"ActivityTaskManager: Displayed com\.android\.launcher3/[\w.]*QuickstepLauncher\b")
REQUESTED = re.compile(r"ActivityTaskManager: START .*category\.HOME.*cmp=com\.android\.launcher3/")
KEYGUARD = re.compile(r"KeyguardTransitionRepository: FINISHED transition: .*to=(LOCKSCREEN|GONE)\b")
LAUNCH_DELAY = re.compile(
    r"LauncherProxyService: .*timed out|ActivityTaskManager: Activity .*timeout .*com\.android\.launcher3/")
FAULT = re.compile(
    r"WATCHDOG KILLING|FATAL EXCEPTION IN SYSTEM PROCESS|Exit zygote because|Fatal signal"
    r"|Failure starting|FATAL EXCEPTION: main Process: com\.android\.launcher3"
    r"|avc:\s+denied.*execmem.*system_server|vulkan\.pastel\.so.*\(BuildId:")
POWER = re.compile(r"Power(?:ManagerService|Group): (?:Going to sleep|Sleeping power group|Waking up)")
AUDIO_ROUTE = re.compile(
    r"J72s endpoint discovery failed|Default device AUDIO_DEVICE_OUT_SPEAKER.*unreachable"
    r"|Cannot open output stream for devices AUDIO_DEVICE_OUT_SPEAKER")
AUDIO_PORTS = re.compile(r"listAudioPorts.*(?:[Ff]ailed|error -\d+)")
RECORD = re.compile(r"^(\d{8}) (\d+)\.(\d{3}) (\d+) \d+ [VDIWEF] (.*)$")
SERVER_EXIT = re.compile(r"Zygote: Exit zygote because system server \(pid (\d+)\) has terminated")
HOME_EVENTS = (
    ("home-request", REQUESTED),
    ("keyguard-setup", re.compile(r"KeyguardViewMediator: updateActivityLockScreenState\("
                                  r"(true|false), (?:true|false), setupLocked - keyguard service enabled\)")),
    ("keyguard-token", re.compile(r"WindowManager: Create SleepToken: tag=keyguard, displayId=0\b")),
    ("top-state", re.compile(r"ActivityTaskManager: Top Process State changed to PROCESS_STATE_(TOP(?:_SLEEPING)?)\b")),
    ("keyguard-transition", KEYGUARD),
    ("taskbar-create", re.compile(r"TaskbarManager: recreateTaskbarForDisplay: creating taskbar displayId=0\b")),
    ("launcher-delay", LAUNCH_DELAY),
    ("launcher-displayed", DISPLAYED),
)
SERVER_EVENTS = (
    ("sleep-request", re.compile(r"PowerManagerService: Going to sleep")),
    ("wake-request", re.compile(r"PowerManagerService: Waking up")),
    ("snapshot-contention", re.compile(r"system_server: Long monitor contention .*AbsAppSnapshotController\.")),
    ("swiftshader", re.compile(r"ANGLE: .*Renderer .*SwiftShader Device")),
    ("execmem-denied", re.compile(r"RenderThread: .*avc:\s+denied.*execmem.*scontext=u:r:system_server:s0.*permissive=0")),
    ("server-crash", re.compile(r"libc: Fatal signal .*pid (\d+) \(system_server\)")),
)


def collect_events(lines, records, home):
    """Keep only event metadata. Samples can overlap or arrive out of order."""
    for line in lines:
        match = RECORD.match(line)
        if not match:
            continue
        seq, seconds, millis, pid, message = match.groups()
        stamp = int(seconds) * 1000 + int(millis)
        for event, pattern in HOME_EVENTS:
            found = pattern.match(message)
            if found:
                detail = "=" + found[1] if found.groups() else ""
                home.add((seq, stamp, pid, event + detail))
                break
        # The exit message is emitted by Zygote, which has a different PID.
        exit_message = SERVER_EXIT.match(message)
        if exit_message:
            records.add((seq, stamp, exit_message[1], "server-exit"))
            continue
        for event, pattern in SERVER_EVENTS:
            found = pattern.match(message)
            if found and (event != "server-crash" or found[1] == pid):
                records.add((seq, stamp, pid, event))
                break


def server_timeline(records):
    # ANGLE also runs in many unrelated applications. Require independent
    # system-server evidence before reporting graphics events from a PID.
    servers = {pid for _, _, pid, event in records if event != "swiftshader"}
    sleeps = {}
    for seq, stamp, pid, event in sorted(records):
        if pid not in servers:
            continue
        if event == "sleep-request":
            sleeps[pid] = stamp
        since = stamp - sleeps[pid] if pid in sleeps else None
        delta = f" +{since}ms since sleep request" if since is not None and since >= 0 else ""
        yield f"{seq} system_server pid={pid} {event}{delta}"
        if event in ("wake-request", "server-exit"):
            sleeps.pop(pid, None)


def home_timeline(events):
    # These messages span SystemUI, ActivityTaskManager and Launcher3.
    # Time proximity alone cannot establish which window held focus.
    start = None
    for seq, stamp, pid, event in sorted(events):
        if event == "home-request":
            start = stamp
        delta = f" +{stamp-start}ms since home request" if start is not None and stamp >= start else ""
        yield f"{seq} pid={pid} {event}{delta}"


def report_events(records, home):
    print("Home and keyguard event sequence", flush=True)
    for row in home_timeline(home):
        print(row, flush=True)
    if not any(event == "launcher-displayed" for _, _, _, event in home):
        print("No QuickstepLauncher display recorded.", flush=True)
    print("System server event sequence", flush=True)
    for row in server_timeline(records):
        print(row, flush=True)
    if not any(event == "sleep-request" for _, _, _, event in records):
        print("No sleep request observed. Sleep regression untested.", flush=True)


def milestones(lines, seen):
    latest = {}
    for line in sorted(set(lines)):
        if not re.match(r"^\d{8} ", line):
            continue
        for tag, pattern in (("fault", FAULT), ("launcher", DISPLAYED),
                             ("audio-route-error", AUDIO_ROUTE), ("audio-port-error", AUDIO_PORTS),
                             ("home-request", REQUESTED), ("keyguard", KEYGUARD),
                             ("launcher-delay", LAUNCH_DELAY),
                             ("power", POWER), ("progress", PROGRESS)):
            if pattern.search(line):
                if line not in seen:
                    seen.add(line)
                    # Report all distinct fault records immediately, even when
                    # the process died before the next sample was collected.
                    key = tag if tag != "fault" or tag not in latest else "fault-" + line[:8]
                    latest[key] = line
                break
    return latest


def observe(valid, sample, delay):
    seen = set()
    records = set()
    home = set()
    for n in range(1, 23):
        if not valid():
            break
        try:
            lines = list(sample(n))
            collect_events(lines, records, home)
            events = milestones(lines, seen)
            print(time.strftime("%H:%M:%S"), "sample", n, flush=True)
            for tag, line in events.items():
                print(tag, line[:256], flush=True)
        except (subprocess.TimeoutExpired, RuntimeError) as error:
            print("Transient read issue", type(error).__name__, flush=True)
        # A displayed window can still be followed by a native crash or sleep.
        if n < 22 and valid():
            delay(77)
    report_events(records, home)
    print("Observation ended", time.strftime("%H:%M:%S"), flush=True)


def read_sample(n):
    target = Path(f"logcat.preview{n}")
    if target.exists():
        raise FileExistsError(f"Use a fresh guest directory. Found {target}")
    tmp = Path(f".sampling-{n}")
    with tmp.open("xb") as out:
        try:
            result = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("readlogs.py"))],
                                    stdout=out, stderr=subprocess.PIPE, timeout=100)
            if result.returncode:
                raise RuntimeError("Guest sample unavailable")
        except BaseException:
            out.close()
            tmp.unlink()
            raise
    # Keep partial log samples out of the recorder's power-state checks.
    tmp.rename(target)
    return target.read_text(errors="replace").splitlines()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", nargs="+", type=Path, help="Read saved log samples from one VM run offline")
    args = parser.parse_args()
    if args.replay:
        records = set()
        home = set()
        for file in args.replay:
            with file.open(errors="replace") as stream:
                collect_events(stream, records, home)
        report_events(records, home)
        raise SystemExit(0)
    from guest import valid
    if not valid():
        raise SystemExit("Expected the isolated J72t guest")
    observe(valid, read_sample, time.sleep)
