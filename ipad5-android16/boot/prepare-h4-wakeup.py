"""Instrument wakeup-source paths and read callbacks in the private QEMU build."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = "6343ecb556cd69a6e211c8d6328eee1f38982208e40d381242577afb3e4072de"
TRACE = r"""#include <linux/of.h>
#include <linux/sched.h>

static bool j72vm_wake_guest(void)
{
	return of_machine_is_compatible("linux,dummy-virt") &&
	       of_machine_is_compatible("apple,j72t");
}
"""
ADDED = r"""
	if (ws->id < 16 && j72vm_wake_guest()) {
		char *path = kobject_get_path(&dev->kobj, GFP_KERNEL);

		if (path)
			pr_info("J72VM wake node=%d path=%s end\n", ws->id, path);
		kfree(path);
	}
"""
READ = r"""
	if (ws->id <= 4 && j72vm_wake_guest())
		pr_info_ratelimited("J72VM wake read=%d pid=%d end\n",
				    ws->id, task_tgid_nr(current));
"""


def adapt(data):
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Unexpected Orchard wakeup source")
    source = data.decode()
    for anchor, new in (('#include "power.h"', TRACE), ('\tws->dev = dev;', ADDED)):
        if source.count(anchor) != 1:
            raise ValueError("Unexpected wakeup code")
        source = source.replace(anchor, anchor + "\n" + new)
    start = source.index("static ssize_t name_show(")
    offset = source.index("\n\treturn sysfs_emit(", start)
    return source[:offset] + READ + source[offset:]


def suspend(data):
    if sha256(data).hexdigest() != "71c4a16ad3db8cac349b7d8b52cdfddae26a8918216f18ec54a68c1761077576":
        raise ValueError("Unexpected Orchard suspend source")
    source = data.decode()
    extra = Path(__file__).with_name("h4-vm-sleep.inc").read_text()
    source = source.replace('/**\n * enter_state -', extra + '\n/**\n * enter_state -')
    start = source.index("static int enter_state(")
    end = source.index("int pm_suspend(", start)
    body = source[start:end]
    for anchor, new in (
        ("int error;", "int error;\n\tu64 start_boot = 0, start_active = 0;"),
        ("\t\treturn -EBUSY;", """		return -EBUSY;
	if (h4_sleep_enabled) {
		start_boot = ktime_get_boottime_ns();
		start_active = ktime_get_ns();
	}"""),
        (" Unlock:", """ Unlock:
	if (h4_sleep_enabled)
		h4_sleep_finish(start_boot, start_active, error);"""),
    ):
        if body.count(anchor) != 1:
            raise ValueError("Unexpected transition path")
        body = body.replace(anchor, new)
    return source[:start] + body + source[end:]


if __name__ == "__main__":
    src, target, power, dest = map(Path, sys.argv[1:])
    with dest.open("x") as out:
        out.write(suspend(power.read_bytes()))
    code = adapt(src.read_bytes())
    with target.open("x") as out:
        out.write(code)
