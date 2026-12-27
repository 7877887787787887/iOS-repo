"""Read one J72t profile run. Report observed wall time including preinit."""
import re
import sys
from pathlib import Path

PROFILE = "VM only: J72t profile, 2 vCPUs, 2048 MiB, 16K guest pages, requested portrait VKMS"
INTERACTIVE = "VM only: interactive profile, 2 vCPUs, 2048 MiB, 16K guest pages, 768x1024 VKMS"
REQUIRED = ("Android kernel", "two processors", "portrait modeset", "virtual display",
            "first stage", "SELinux enforcing", "second stage", "SurfaceFlinger",
            "boot completed", "Launcher3 activity displayed")
FAULTS = {"system_server fatal signal", "Bluetooth fatal signal", "native process fatal signal",
          "Zygote termination", "SurfaceFlinger termination", "repeated graphics failures"}


def evaluate(log):
    lines = log.splitlines()
    profile = INTERACTIVE if INTERACTIVE in lines else PROFILE
    required = tuple("interactive modeset" if profile == INTERACTIVE and name == "portrait modeset"
                     else name for name in REQUIRED)
    if lines.count(PROFILE) + lines.count(INTERACTIVE) != 1 or sum(line.startswith("Private guest: ") for line in lines) != 1:
        raise ValueError("Expected one J72t VM run")
    if any(line.startswith("VM only: J72t ADBE userspace,") for line in lines):
        required += ("AR24 launcher frame",)
    seen = {}
    last = 0.0
    for line in lines[lines.index(profile)+1:]:
        match = re.fullmatch(r"(\d+\.\d+)s observed (.+)", line)
        if not match:
            continue
        elapsed = float(match[1])
        if elapsed < last:
            raise ValueError("VM observer time went backwards")
        last = elapsed
        name = match[2].removesuffix(" via logd")
        seen.setdefault(name, elapsed)
    faults = sorted(FAULTS.intersection(seen))
    missing = [name for name in required if name not in seen]
    faults.extend(line.removeprefix("VM runtime failure: ") for line in lines
                  if line.startswith("VM runtime failure: "))
    if "animator setting failed" in seen:
        faults.append("animator setting failed")
    if faults:
        return "Service failure observed – " + ", ".join(faults), 1
    if any(line == "VM primary plane preview enabled" for line in lines) and (
            "VM native signal scan finished" not in lines):
        missing.append("native signal scan")
    if "VM exit scan required" in lines and "VM exit scan finished" not in lines:
        missing.append("VM exit scan")
    if "VM H4 app drawer and Home required" in lines and "VM H4 app drawer and Home verified" not in lines:
        missing.append("H4 touch round trip")
    if "VM animator setting check required" in lines and "animator duration scale verified zero" not in seen:
        missing.append("animator setting readback")
    if "VM repeated navigation required" in lines:
        gestures = [line.split()[2] for line in lines if line.startswith("VM touch ") and len(line.split()) > 2]
        if gestures != ["drawer", "return", "drawer2", "return2", "drawer3", "back3",
                        "drawer4", "return4", "drawer5", "back5"] or "VM H4 app drawer and Home verified" not in lines:
            missing.append("five navigation round trips")
    if missing:
        return "Awaiting evidence for " + ", ".join(missing), 2
    duration = max(seen[key] for key in required)
    label = "Interactive 768x1024 VM. " if profile == INTERACTIVE else ""
    return (label + f"Boot completion observed at {seen['boot completed']:.3f}s. "
            f"Launcher display reported at {seen['Launcher3 activity displayed']:.3f}s. "
            f"All milestones observed by {duration:.3f}s. "
            + ("Under 30s." if duration < 30 else "30s target missed.")), int(duration >= 30)


if __name__ == "__main__":
    report, code = evaluate(Path(sys.argv[1]).read_text())
    print(report)
    sys.exit(code)
