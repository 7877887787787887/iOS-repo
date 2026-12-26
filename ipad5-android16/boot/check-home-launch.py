#!/usr/bin/env python3
"""Keep launcher evidence separate from Android's boot-completion flag."""
from pathlib import Path
import re
import sys


def result(records, compat=False, performance=False, edge=False, roles=False):
    edge = edge or roles
    performance = performance or edge
    package = "com.sec.android.app.launcher"
    records = set(records)
    crashes = sorted({line for line in records if " AndroidRuntime " in line
                      and "FATAL EXCEPTION" in line and f"Process: {package}," in line})
    if crashes:
        details = set()
        for line in crashes:
            causes = re.findall(r"(?:Caused by: |\\n)([\w.$]+(?:Error|Exception): [^\\]+)", line)
            if causes:
                details.add(causes[-1][:240])
        return 1, f"FAIL One UI Home had {len(crashes)} fatal exception records. " + ", ".join(sorted(details))
    if compat or performance:
        started = {match[1] for line in records
                   if (match := re.search(r"Start proc (\d+):com\.sec\.android\.app\.launcher/", line))}
        loaded = {match[1] for line in records
                  if (match := re.search(r"^\d+ (\d+) J72tHome 'Loaded \d+ entries for SEC_FLOATING_FEATURE_", line))}
        if not (started & loaded):
            return 2, "INCONCLUSIVE Missing feature library evidence from the launcher process."
        if performance:
            ready = {match[1] for line in records
                     if (match := re.search(r"^\d+ (\d+) J72tHome 'Performance manager initialized,", line))}
            if not (started & loaded & ready):
                return 2, "INCONCLUSIVE Missing performance manager evidence from the same launcher process."
            if edge:
                queried = {match[1] for line in records
                           if (match := re.search(r"^\d+ (\d+) J72tHome 'Edge panel lookup,", line))}
                if not (started & loaded & ready & queried):
                    return 2, "INCONCLUSIVE Missing Edge lookup from the same launcher process."
                if roles:
                    lookup = {match[1] for line in records
                              if (match := re.search(r"^\d+ (\d+) J72tHome 'Default app lookup requested'", line))}
                    if not (started & loaded & ready & queried & lookup):
                        return 2, "INCONCLUSIVE No role lookup from the same launcher process."
    if any(f"ActivityTaskManager 'Displayed {package}/" in line for line in records):
        return 0, "Android logged a One UI Home display event. Check the frame and interaction separately."
    return 2, "INCONCLUSIVE No One UI Home display event in the partial log."


if __name__ == "__main__":
    code, report = result(Path(sys.argv[1]).read_text().splitlines(), "--compat" in sys.argv[2:],
                          "--performance" in sys.argv[2:], "--edge" in sys.argv[2:],
                          "--roles" in sys.argv[2:])
    print(report)
    sys.exit(code)
