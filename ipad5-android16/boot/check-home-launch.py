#!/usr/bin/env python3
"""Keep launcher evidence separate from Android's boot-completion flag."""
from pathlib import Path
import re
import sys


def result(records):
    package = "com.sec.android.app.launcher"
    crashes = sorted({line for line in records if " AndroidRuntime " in line
                      and "FATAL EXCEPTION" in line and f"Process: {package}," in line})
    if crashes:
        details = sorted({match.group(1) for line in crashes
                          if (match := re.search(r"resolution of: L([^;]+);", line))})
        return 1, f"FAIL One UI Home had {len(crashes)} fatal exception records. " + ", ".join(details)
    if any(f"ActivityTaskManager 'Displayed {package}/" in line for line in records):
        return 0, "Android logged a One UI Home display event. Check the frame and interaction separately."
    return 2, "INCONCLUSIVE No One UI Home display event in the partial log."


if __name__ == "__main__":
    code, report = result(Path(sys.argv[1]).read_text().splitlines())
    print(report)
    sys.exit(code)
