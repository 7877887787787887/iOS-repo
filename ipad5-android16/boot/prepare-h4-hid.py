"""Trace only QEMU USB HID country registration and read callbacks in H4."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = "217a2ee1d59d93fd7c5772b9193d4d3c0e3b7d5d24c9bcd985cb59c172751577"
HELPER = r"""#include <linux/of.h>
#include <linux/sched.h>

static void h4_country_trace(struct hid_device *hdev, bool read)
{
	char *path;

	if (hdev->bus != BUS_USB || hdev->vendor != 0x0627 ||
	    !of_machine_is_compatible("linux,dummy-virt") ||
	    !of_machine_is_compatible("apple,j72t") ||
	    !of_property_read_bool(of_root, "j72t-vm-touch"))
		return;
	path = kobject_get_path(&hdev->dev.kobj, GFP_KERNEL);
	if (!path)
		return;
	pr_info_ratelimited("J72VM HID read=%u pid=%d country=%02x path=%s/country end\n",
			    read, task_tgid_nr(current), hdev->country & 0xff, path);
	kfree(path);
}

"""


def adapt(data):
    if sha256(data).hexdigest() != PIN:
        raise ValueError("Unexpected Orchard HID core")
    source = data.decode()
    for anchor, insert in (
        ("static ssize_t\ncountry_show(", HELPER),
        ('\treturn sprintf(buf, "%02x\\n", hdev->country & 0xff);',
         "\th4_country_trace(hdev, true);\n"),
        ('\thid_info(hdev, "%s: %s HID v%x.', "\telse\n\t\th4_country_trace(hdev, false);\n\n"),
    ):
        if source.count(anchor) != 1:
            raise ValueError("Unexpected HID country implementation")
        source = source.replace(anchor, insert + anchor)
    return source


if __name__ == "__main__":
    src, target = map(Path, sys.argv[1:])
    code = adapt(src.read_bytes())
    with target.open("x") as out:
        out.write(code)
