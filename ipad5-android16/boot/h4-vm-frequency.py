"""Read-only KVM host policy checks and Android CPU monitor evidence."""
import json
from pathlib import Path
import runpy
import sys
import time


def snapshot(root=Path("/sys/devices/system/cpu/cpufreq")):
    policy = root / "policy0"
    if list(root.glob("policy*")) != [policy]:
        raise ValueError("Expected one host policy")

    def field(name):
        return (policy / name).read_text().strip()

    before = int(field("stats/total_trans"))
    rate = int(field("scaling_cur_freq"))
    ticks = {}
    for line in field("stats/time_in_state").splitlines():
        key, value = map(int, line.split())
        if key in ticks or value < 0:
            raise ValueError("Invalid policy counters")
        ticks[key] = value
    if (field("affected_cpus").split() != ["0", "1", "2", "3"]
            or field("scaling_governor") != "performance"
            or field("scaling_driver") != "cpufreq-dt"
            or not 100000 <= rate == max(ticks) == int(field("scaling_max_freq")) <= 4000000
            or int(field("stats/total_trans")) != before):
        raise ValueError("Expected stable four-core KVM host performance policy")
    return [rate, before, ticks[rate], sum(ticks.values()) - ticks[rate], time.monotonic()]


def verify(previous, current):
    seconds = current[4] - previous[4]
    # time_in_state is in USER_HZ (100 on the supported ARM64 Pi).
    if (previous[:2] != current[:2] or previous[3] != current[3] or seconds <= 1
            or abs((current[2] - previous[2]) / 100 - seconds) > 0.5):
        raise ValueError("Host policy changed or residency does not cover guest execution")
    return round(seconds, 2)


def monitor(server, cpu, registry):
    ready = set()
    for uid, pid, seq, level, msg in cpu:
        if uid != 1000 or pid != server:
            continue
        if level >= 6:
            raise ValueError("Android CPU monitor error")
        if level == 4 and msg == b"Stopping periodic cpuset reading on boot complete":
            ready.add(seq)
    if len(ready) != 1:
        raise ValueError("No unique Android CPU monitor boot completion")
    for uid, pid, _, level, msg in registry:
        if uid == 1000 and pid == server and level >= 5 and b"dropbox" in msg.lower():
            raise ValueError("DropBox reporting failure")
    return ready.pop()


def registered(log, khz):
    # The guest kernel ring wraps long before the end of the navigation test.
    marker = b"\xff\xff?J72VM fixed KVM policy "
    if marker not in log:
        return False
    expected = marker + f"{khz} kHz for two virtual CPUs".encode()
    if log.count(marker) != 1 or expected not in log:
        raise ValueError("Unexpected virtual policy registration")
    return True


def observe_registration(mem, decoder, khz, origin):
    """Check the live kernel marker before the kernel ring can wrap."""
    marker = b"\xff\xff?J72VM fixed KVM policy "
    while time.monotonic() - origin < 10:
        offsets = list(decoder["literal_offsets"](mem, marker, 0))
        if offsets:
            if len(offsets) != 1:
                raise ValueError("Ambiguous KVM policy marker")
            pos = offsets[0]
            data = mem[pos:pos+80]
            if registered(data, khz) and mem[pos:pos+80] == data:
                return time.monotonic() - origin
        time.sleep(.1)
    raise ValueError("Missing kernel policy registration during startup")


def audit(ram, reader):
    server = reader["service"](ram)[0]
    return monitor(server, reader["entries"](ram, b"CpuMonitorService"),
                   reader["entries"](ram, b"SystemServiceRegistry"))


if __name__ == "__main__":
    path = Path("frequency.json")
    if sys.argv[1:] == ["start"]:
        state = snapshot()
        with path.open("x") as file:
            json.dump(state, file)
        print(state[0])
    elif sys.argv[1:] == ["end"]:
        initial = json.loads(path.read_text())
        duration = verify(initial, snapshot())
        reader = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
        seq = reader["inspect"](Path.cwd(), lambda ram: audit(ram, reader))
        print(f"VM fixed policy verified {initial[0]} kHz for {duration}s Android CPU monitor seq={seq}")
    else:
        sys.exit("Expected start or end in private H4 guest directory")
