import json
import re
import os
from pathlib import Path

root = Path(os.environ["J72T_WORK"])
lines = (root / 'aosp/out-j72t/.ninja_log').read_text().splitlines()
records = []
for line in lines:
    fields = line.split('\t')
    if len(fields) != 5:
        continue
    records.append((int(fields[0]), int(fields[1]), int(fields[2]), fields[4]))
# Output mtimes distinguish this invocation from retained earlier build entries.
# End times may arrive out of order, so a decrease does not imply a restart.
last = records[-1]
run_start_ns = last[2] - last[1] * 1000000
actions = {(start, end, digest) for start, end, mtime, digest in records
           if mtime >= run_start_ns - 10000000000 and end <= last[1] + 1000}
progress = re.findall(r'\[\s*\d+%\s+(\d+)/(\d+)\]', (root / 'j72t-build.log').read_text())
done, total = map(int, progress[-1])
remaining = total - done
latest = max(end for _, end, _ in actions)
windows = []
for minutes in (5, 10, 20):
    count = sum(end >= latest - minutes * 60000 for _, end, _ in actions)
    observed_minutes = min(minutes, latest / 60000)
    rate = count / observed_minutes if observed_minutes > 0 else 0
    windows.append({'window_minutes': minutes, 'completed_actions': count,
                    'observed_minutes': round(observed_minutes, 2),
                    'full_window_available': latest >= minutes * 60000,
                    'actions_per_minute': round(rate, 1),
                    'estimated_remaining_minutes_at_this_rate': round(remaining / rate, 1) if rate else None})
print(json.dumps({'completed_steps_estimate': 171284 - remaining,
                  'baseline_total': 171284, 'remaining_actions': remaining,
                  'current_run_completed': done,
                  'current_run_elapsed_minutes_from_ninja': round(latest / 60000, 1),
                  'recent_log_unique_actions': len(actions), 'windows': windows,
                  'limitation': 'Approximate log-based rate extrapolation; retained timestamps can undercount restated outputs, and steps have unequal durations.'}, indent=2))
