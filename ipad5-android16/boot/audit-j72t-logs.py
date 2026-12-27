"""Index every captured line for ONE J72t boot, preserving overlapping snapshots privately."""
import argparse
import collections
import gzip
import hashlib
import json
import os
from pathlib import Path
import re

LOGCAT = re.compile(r"^\d\d-\d\d (\d\d:\d\d:\d\d\.\d+) +(\d+) +(\d+) +([VDIWEFA]) +([^:]+?) *: (.*)$")
KERN = re.compile(r"^\[\s*([0-9]+\.[0-9]+)\] (.*)$")
DENIED = re.compile(r"avc:\s*denied\s*\{\s*([^}]+)\}")
SERIAL = re.compile(r"\baudit\([^:]+:(\d+)\)")
CONTEXT = re.compile(r"scontext=\w+:\w+:([^:\s]+):\S+ tcontext=\w+:\w+:([^:\s]+):\S+ tclass=(\S+)")
BAD = re.compile(r"fail(?:ed|ure|ing|s)?\b|no such|not found|not supported|not available|cannot|can't |"
                 r"\berror\b| -E[A-Z]{2,}|could(?:n't| not)|unable to|missing|not declared|not in .*manifest|"
                 r"timeout|time[d ]*out|skipped|invalid|\bWARN(?:ING)?\b|discharg|not set|does not exist|not permitted|"
                 r"stopped sharing filesystem|deferred probe|unsupported|restarting|do not have|not allowed|"
                 r"traceback|segmentation|no soundcards|unavailable|unknown parameter|refused|disconnect|taint", re.I)
FATAL = re.compile(r"Abort message:|Fatal signal|FATAL EXCEPTION|Kernel panic|watchdog: BUG|BUG: |Oops:|"
                   r"Could not initialize Vulkan RenderEngine|ANR in |crash loop|soft lockup", re.I)
PERMS = re.compile(r"permission denied|access denied|access to .* denied|denied\b|not permitted|EACCES|EPERM", re.I)
CATEGORIES = (
    ("namespace", r"stopped sharing filesystem state|nullfs"),
    ("firmware", r"firmware|apple-z2|apple-sio|apple-aop|apple-vxd|brcmf|regulatory\.db"),
    ("graphics", r"renderengine|vulkan|surfaceflinger|powervr|drm|android\.hardware\.graphics|graphics\.composer|vendor.mesa"),
    ("crash-report", r"crash_dump|tombstoned|debug\s*:"),
    ("storage", r"apexd|loop\d|vold|nvme|misctrl|kcmdlinectrl|incfs|storaged|ext4"),
    ("audio", r"audio|ahal_|liberasersw|asound|soundcard"),
    ("network", r"netd|wifi|wlan|bluetooth|tether|wificond|ethernet"),
    ("security", r"keystore|keymint|selinux|audit\(|avc:|permission denied"),
    ("startup", r"init:|zygote|systemui|system_server|launcher3|bootanim|bootstat"),
    ("power", r"charg|battery|suspend|thermal"),
)
PATTERNS = [(k, re.compile(v, re.I)) for k, v in CATEGORIES]


def match_line(text):
    record = LOGCAT.match(text)
    device = KERN.match(text)
    tag, priority, message = ("kernel" if device else "other"), "", text
    if record:
        _, _, _, priority, tag, message = record.groups()
    elif device:
        message = device[2]
    if DENIED.search(text):
        level = "selinux"
    elif PERMS.search(text):
        level = "permission"
    elif FATAL.search(text):
        level = "fatal"
    elif priority in {"A", "E", "F"}:
        level = "diagnostic" if tag == "DEBUG" else "error"
    elif priority == "W" or BAD.search(text):
        level = "warning"
    else:
        level = "other"
    topic = next((k for k, pattern in PATTERNS if pattern.search(text)), "other")
    return level, topic, tag, message


def audit(paths, index):
    counts, levels, topics, denials, flags = [collections.Counter() for _ in range(5)]
    seen, audit_ids, crash_pids = {}, {}, set()
    files = {}
    signatures = {}
    for path in paths:
        content = path.read_bytes()
        rows = content.split(b"\n")
        if rows[-1:] == [b""]:
            rows.pop()
        files[path.name] = dict(sha256=hashlib.sha256(content).hexdigest(), lines=len(rows))
        for n, raw in enumerate(rows, 1):
            at = f"{path.name}#{n}"
            line = raw.decode("utf-8", "surrogateescape").removesuffix("\r")
            counts["lines"] += 1
            prev = seen.get(raw)
            if prev is not None:
                index.write(json.dumps([at, "copy", prev]) + "\n")
                continue
            seen[raw] = at
            level, topic, tag, msg = match_line(line)
            index.write(json.dumps([at, level, topic, line]) + "\n")
            levels[level] += 1
            topics[topic] += 1
            denied = DENIED.search(msg)
            if denied:
                serial, contexts = SERIAL.search(msg), CONTEXT.search(msg)
                name = "unparsed"
                if contexts:
                    source, target, kind = contexts.groups()
                    name = f"{source} -> {target}:{kind} " + " ".join(denied[1].split())
                key = (serial[1] if serial else at, name)
                if key not in audit_ids:
                    audit_ids[key] = at
                    denials[name] += 1
                if not serial or not contexts:
                    counts["partial_avc"] += 1
            fault = re.search(r"Fatal signal \d+ .*pid (\d+) \(surfaceflinger\)", msg)
            if fault:
                crash_pids.add(fault[1])
            if "Abort message:" in msg:
                flags["abort_lines"] += 1
                if "Could not initialize Vulkan RenderEngine" in msg:
                    flags["vulkan_aborts"] += 1
                elif "Failed to create a valid texture" in msg:
                    flags["texture_aborts"] += 1
                elif "EGL_NOT_INITIALIZED" in msg:
                    flags["egl_aborts"] += 1
            if re.search(r"access denied.*vendor\.mesa\.", msg, re.I):
                flags["mesa_access_denied"] += 1
            for marker, token in (("namespace_lost", "VFS: Pid 1 stopped sharing filesystem state"),
                                  ("gpu_firmware_failed", "cannot load apple/gfx-s8003.bin"),
                                  ("touch_firmware_failed", "Direct firmware load for apple/j72t-fwstart.z2fw failed"),
                                  ("usb_state_missing", "/sys/class/android_usb/android0/state: open failed: ENOENT"),
                                  ("minigbm_access_denied", 'Access denied finding property "vendor.minigbm.debug"'),
                                  ("swapchain_missing", "Extension not supported: VK_KHR_swapchain"),
                                  ("rescue_reboot_requested", "Rebooting, reason: RescueParty"),
                                  ("vulkan_initialized", "Success init Vulkan interface"),
                                  ("real_touch", '"iPad6,11 Touchscreen"'),
                                  ("java_fatal", "FATAL EXCEPTION:"), ("kernel_panic", "Kernel panic"),
                                  ("apex_ready_property", "[apex.all.ready]: [true]"),
                                  ("boot_completed_property", "[sys.boot_completed]: [1]")):
                if token in msg:
                    flags[marker] += 1
            if level not in ("other", "diagnostic"):
                # The normalized signature is an index into the private originals, not a root cause.
                normalized = re.sub(r"\b0x[0-9a-fA-F]+\b|[0-9]+|[a-f0-9]{10,}", "#", msg)
                key = (level, topic, tag, normalized)
                item = signatures.setdefault(key, [at, 0])
                item[1] += 1
    counts.update(unique_lines=len(seen), duplicate_lines=counts["lines"]-len(seen),
                  surfaceflinger_pids=len(crash_pids), avc_events=len(audit_ids), signatures=len(signatures))
    result = dict(counts=counts, levels=levels, topics=topics, flags=flags, denials=denials, files=files)
    return result, sorted(([n, at, *key] for key, (at, n) in signatures.items()), reverse=True)


def run(folder, output):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Use a directory of logs from a single boot")
    paths = sorted(folder.glob("*.log"))
    if not paths or any(p.is_symlink() or not p.is_file() for p in paths):
        raise ValueError("Expected regular files")
    output.mkdir(mode=0o700)
    with gzip.open(output / "index.jsonl.gz", "xt", encoding="utf-8") as index:
        result, groups = audit(paths, index)
    (output / "counts.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    with (output / "issues.jsonl").open("x") as stream:
        for entry in groups:
            print(json.dumps(entry), file=stream)
    print(json.dumps({k: result[k] for k in ("counts", "flags", "denials", "levels")}, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("private_output", type=Path)
    a = parser.parse_args()
    run(a.captures, a.private_output)
