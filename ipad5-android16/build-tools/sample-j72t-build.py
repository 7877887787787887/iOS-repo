import collections
import os
from pathlib import Path

output = Path(os.environ["J72T_WORK"]) / "aosp/out-j72t"
log = output / ".ninja_log"
if not log.is_file():
    raise SystemExit("The main Ninja timing log has not appeared.")
with log.open() as stream:
    recent = collections.deque(stream, maxlen=4000)
timing = collections.defaultdict(list)
for line in recent:
    fields = line.rstrip("\n").split("\t")
    if len(fields) < 5 or not fields[0].isdigit() or not fields[1].isdigit():
        continue
    start, finish, _, path = fields[:4]
    workspace_path = path.partition(".intermediates/")[2]
    group = "/".join(workspace_path.split("/")[:2]) if workspace_path else "Packaging and host outputs"
    timing[group].append(int(finish) - int(start))
for group, times in sorted(timing.items(), key=lambda item: sum(item[1]), reverse=True)[:6]:
    print(f"{group}: {len(times):,} entries, {sum(times) / 1000:,.1f} worker seconds, peak {max(times) / 1000:.1f} seconds")
