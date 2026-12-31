"""Match slow EGL swaps to CPU intervals inside the disposable SystemUI guest."""
import json
from pathlib import Path
import re
import runpy
import sys

reader = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
GROUPS = ("main", "render", "workers", "art", "binder", "other")
PATTERN = re.compile(rb"cpu (\d+) (\d+) (\d+\.\d\d) (\d+\.\d\d)" +
                     rb" (\d+) (\d+\.\d{3}) (\d+\.\d{3})" * len(GROUPS))
SPAN = re.compile(rb"span (\d+) (main|render) ([a-z]+) (\d+\.\d{6}) (\d+\.\d{6})")


def messages(rows):
    writer = None
    previous = 0
    for uid, pid, seq, level, msg in sorted(set(rows), key=lambda r: r[2]):
        if uid != 2000 or level != 4 or pid <= 0 or (writer and writer != pid) or seq <= previous:
            raise ValueError("Conflicting diagnostic records")
        writer, previous = pid, seq
        if msg.rstrip(b"\n"):
            yield msg.removesuffix(b"\n")


def analyze(ui, cpu, trace):
    return intervals(ui, messages(cpu), messages(trace))


def intervals(ui, cpu, trace):
    """Compute timings from payloads. Only analyze() checks the log writers."""
    spans, samples = [], {}
    end = None
    for line in trace:
        if end is not None:
            raise ValueError("Record after trace end")
        if line.startswith(b"end "):
            end = line
            continue
        match = SPAN.fullmatch(line)
        if not match or int(match[1]) != ui or float(match[4]) >= float(match[5]):
            raise ValueError("Incomplete UI trace")
        spans.append((match[2], match[3], float(match[4]), float(match[5])))
    if end != f"end {ui} 1 {len(spans)}".encode():
        raise ValueError("Missing or contradictory trace count")
    swaps = [(a, b) for lane, name, a, b in spans if lane == b"render" and name == b"swap"]
    if not swaps:
        raise ValueError("No complete slow swap")
    start, finish = max(swaps, key=lambda pair: pair[1] - pair[0])
    damaged = 0
    last = 0
    for line in cpu:
        match = PATTERN.fullmatch(line)
        if not match:
            # A page split can damage a retained logd record. Never bridge a gap.
            damaged += 1
            continue
        index = int(match[2])
        a, b = float(match[3]), float(match[4])
        if int(match[1]) != ui or not last < index <= 62 or not 0 < a <= b or (
                last and samples[last][1] >= a):
            raise ValueError("Invalid CPU sampling order or process")
        samples[index] = a, b, list(map(float, match.groups()[4:]))
        last = index
    # Both scans must lie inside the swap. Uptime has 10 ms resolution.
    included = [i for i in samples if i-1 in samples and start <= samples[i-1][0]
                and samples[i][1] + .01 <= finish]
    if not included:
        raise ValueError("No complete CPU interval inside the swap")
    totals = {}
    for j, name in enumerate(GROUPS):
        rows = [samples[i][2][3*j:3*j+3] for i in included]
        totals[name] = dict(thread_counts=sorted({int(r[0]) for r in rows}),
                            cpu_ms=round(sum(r[1] for r in rows), 3),
                            runnable_wait_ms=round(sum(r[2] for r in rows), 3))
    if totals["main"]["thread_counts"] != [1] or 0 in totals["render"]["thread_counts"]:
        raise ValueError("No main or render thread evidence")
    return dict(ui=ui, swap_start_s=start, swap_end_s=finish,
                swap_ms=round((finish-start)*1000, 3), spans=len(spans),
                complete_records=len(samples), malformed=damaged, intervals=included,
                sample_elapsed_ms=round(sum(samples[i][0]-samples[i-1][0] for i in included)*1000, 3),
                groups=totals)


def audit(mem):
    identity = reader["service"](mem)
    return analyze(identity[2], reader["entries"](mem, b"J72UiCpu"), reader["entries"](mem, b"J72UiSpan"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: audit-h4-ui.py PRIVATE_H4_GUEST_DIR")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), indent=2))
