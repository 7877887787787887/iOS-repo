"""Match SwiftShader compiler calls with this SystemUI thread's scheduler counters."""
from pathlib import Path
import json
import re
import runpy
import sys

gpu = runpy.run_path(str(Path(__file__).with_name("audit-h4-ui-driver.py")))
reader = gpu["reader"]
SAMPLE = re.compile(rb"(jit|opt) (\d{1,12}) (\d{1,12}) (-?\d{1,12}) (-?\d{1,12}) (\d{1,12}) (-?\d{1,2}) (-?\d{1,2})")


def analyze(identity, hwui, driver, snapshots):
    rows = set(driver)
    frames = set(hwui)
    swap = gpu["validate"](gpu["analyze"](identity, frames, rows))
    lo, hi = swap["start_us"], swap["end_us"]
    uid, = {u for u, pid, seq, _, _ in frames if pid == identity[2] and seq == swap["frame_seq"]}
    seqs = {r[2] for r in rows | frames}
    calls = {}
    for _, _, seq, _, msg in rows:
        match = gpu["SPAN"].fullmatch(msg)
        if not match or match[1] not in (b"jit", b"opt"):
            continue
        key = match[1], int(match[2]), int(match[3])
        if key in calls:
            raise ValueError("Ambiguous compiler timing")
        calls[key] = seq, int(match[4])
    samples = {}
    damaged = 0
    for owner, pid, seq, level, msg in set(snapshots):
        if (owner != uid or pid != identity[2] or level != 4 or
                not identity[1] < seq < 1 << 48 or seq in seqs):
            raise ValueError("Wrong scheduler record writer or sequence")
        seqs.add(seq)
        match = SAMPLE.fullmatch(msg)
        if not match:
            damaged += 1
            continue
        a, b, wait, slices, overhead, first, last = map(int, match.groups()[1:])
        key = match[1], a, b
        if (not 0 < a < b or not 8000 <= b-a <= 120_000_000 or key in samples
                or ((wait, slices) != (-1, -1) and min(wait, slices) < 0)
                or any(n != 99 and not -20 <= n <= 19 for n in (first, last))
                or (key in calls and seq >= calls[key][0])):
            raise ValueError("Invalid scheduler counter pair")
        samples[key] = wait, slices, overhead, first, last

    # Never prorate partial calls, infer that a missing counter is zero, or
    # add waits from overlapping threads. Retain only fully bracketed spans.
    omitted = dict(partial=0, missing=0, unavailable=0, imprecise=0)
    accepted = []
    for key in sorted(calls, key=lambda k: k[1:]):
        label, a, b = key
        if b <= lo or a >= hi:
            continue
        if a < lo or hi < b:
            omitted["partial"] += 1
            continue
        if key not in samples:
            omitted["missing"] += 1
            continue
        wait, slices, overhead, first, last = samples[key]
        cpu = calls[key][1]
        if wait < 0:
            omitted["unavailable"] += 1
            continue
        if overhead > 1000 or cpu + wait > b-a + overhead + 1000:
            omitted["imprecise"] += 1
            continue
        accepted.append(dict(label=label.decode(), start_us=a, end_us=b, cpu_us=cpu, wait_us=wait,
                             slices=slices, bracket_us=overhead, nice=[None if n == 99 else n for n in (first, last)]))
    if not accepted:
        raise ValueError("No matched compiler scheduler samples")
    disjoint = all(x["end_us"] <= y["start_us"] for x, y in zip(accepted, accepted[1:]))
    report = dict(frame_seq=swap["frame_seq"], swap_us=hi-lo, compiler_us=swap["compiler_us"],
                  damaged=damaged, omitted=omitted, calls=accepted, disjoint=disjoint)
    if disjoint:
        report["totals_us"] = dict(elapsed=sum(c["end_us"]-c["start_us"] for c in accepted),
                                    cpu=sum(c["cpu_us"] for c in accepted),
                                    runnable_wait=sum(c["wait_us"] for c in accepted),
                                    bracket=sum(c["bracket_us"] for c in accepted))
    return report


def audit(mem):
    return analyze(reader["service"](mem), reader["entries"](mem, b"HWUI"),
                   reader["entries"](mem, b"J72UiGpu"), reader["entries"](mem, b"J72UiSched"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected a private H4 timing guest directory")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), sort_keys=True))
