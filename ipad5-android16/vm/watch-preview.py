"""Observe the isolated Android guest through startup and the first idle period."""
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
                    latest[tag] = line
                break
    return latest


def observe(valid, sample, delay):
    seen = set()
    for n in range(1, 23):
        if not valid():
            break
        try:
            events = milestones(sample(n), seen)
            print(time.strftime("%H:%M:%S"), "sample", n, flush=True)
            for tag, line in events.items():
                print(tag, line[:256], flush=True)
        except (subprocess.TimeoutExpired, RuntimeError) as error:
            print("Transient read issue", type(error).__name__, flush=True)
        # A displayed window can still be followed by a native crash or sleep.
        if n < 22 and valid():
            delay(77)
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
    from guest import valid
    if not valid():
        raise SystemExit("Expected the isolated J72t guest")
    observe(valid, read_sample, time.sleep)
