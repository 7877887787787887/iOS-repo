"""Optional H4 VM BootReceiver tracefs lookup and activation evidence."""
from pathlib import Path
import re
import runpy

RC = "/system/etc/init/hw/init.rc"
SOURCE = "133923deca1bb776b83856eba406441849fb1903f8aa2f96940183ae976e205d"
SYSTEM = "93495d4d95d18b1d98845d45fe80cef889184fa489fb6fdc48a4363252e173d1"
RESULT = "615a82b2fdee9131a7517c4593f0f2fe26026b36d87a734b70205774410833fe"
ENABLE = b"/sys/kernel/tracing/instances/bootreceiver/events/error_report/error_report_end/enable"
WRITE = b"    write " + ENABLE + b" 1\n"
WAIT = b"    wait " + ENABLE + b" 0.05\n"
LOOKUP = b"\xff\xff?init: wait for '" + ENABLE + b"' "
ELAPSED = re.compile(rb"took [0-9]+ms")


def prepare(data):
    # init WriteFile uses O_CREAT. A lookup on an uncached eventfs dentry
    # can cause an unnecessary directory-create permission check first.
    if data.count(ENABLE) != 1 or data.count(b"\n" + WRITE) != 1:
        raise ValueError("Expected one BootReceiver enable command")
    return data.replace(WRITE, WAIT + WRITE)


def stage(image):
    art = runpy.run_path(str(Path(__file__).with_name("h4-app-art.py")))
    art["check_copy"](image, SYSTEM)
    art["images"]["update"](image, RC, "system_file", SOURCE, prepare)
    updated = art["digest"](image)
    if updated != RESULT:
        raise ValueError("Unexpected BootReceiver lookup image")
    print("VM BootReceiver bounded lookup staged")
    return updated


def observe(log, seen):
    prefix = b"\xff\xff?J72VM error_report_end "
    for end, key in ((b"initially inactive end", "off"), (b"active five samples end", "active"),
                     (b"timeout end", "timeout")):
        if prefix + end in log:
            seen.add(key)
    pos = log.find(LOOKUP)
    if pos >= 0 and ELAPSED.match(log, pos + len(LOOKUP)):
        seen.add("lookup")
    if LOOKUP + b"timed out" in log:
        seen.add("late")
    if b"avc:" in log and b' name="error_report_end"' in log:
        for record in log.split(b"\0"):
            if b"avc:" in record and b"denied" in record and b' name="error_report_end"' in record:
                seen.add("denied")
    if b"init: Command 'write " + ENABLE + b" 1'" in log:
        for line in log.split(b"\0"):
            if b"init: Command 'write " + ENABLE + b" 1'" in line and b"failed" in line:
                seen.add("failed")


def verify(seen, lookup):
    required = {"off", "active", "lookup"} if lookup else {"off", "active"}
    # A control can retain the original denial even if the write succeeds.
    if seen != required and (lookup or seen != required | {"denied"}):
        raise ValueError("Incomplete BootReceiver evidence: " + repr(sorted(seen)))
    if "denied" in seen:
        print("VM control observed original tracefs directory denial", flush=True)
    print("VM BootReceiver event activation verified", flush=True)
    if lookup:
        print("VM BootReceiver bounded lookup verified", flush=True)
