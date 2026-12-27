"""Generate private e136b3f NVMe sources for an offline object build."""
import hashlib
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PINS = {
    "pci.c": "9dd2ece85b8708d07c2bcb1392e540589129059eb662d9af090a391cd61d5bee",
    "pci-apple-ans.c": "d51836881cf427e75210a79c5def508a10354b7b09f74e51f4b29b87632c933f",
    "pci-internal.h": "ac2f762bd0a8099ec121c0c6695bc067dfd9f5dd8f55234237fff8cdab00e504",
}


def prepare(src, out):
    files = {}
    for name, pin in PINS.items():
        data = (src / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError(f"Unexpected input {name}")
        files[name] = data.decode()

    def change(name, before, after):
        if files[name].count(before) != 1:
            raise ValueError(f"Unexpected {name} anchor {before}")
        files[name] = files[name].replace(before, after)

    hook = "int (*stopped)(struct nvme_dev *dev);"
    change("pci-internal.h", hook, hook + "\n\tint (*retire)(struct nvme_dev *dev);")
    hook = ".stopped\t= nvme_pci_apple_ans_stopped,"
    change("pci-apple-ans.c", hook, hook + "\n\t.retire\t\t= nvme_pci_apple_ans_reset_dma,")
    hook = '#include "pci-internal.h"'
    change("pci.c", hook, hook + '\n#include <linux/kexec.h>\n#include <linux/of.h>\n#include <linux/apple-ans.h>')
    hook = "static int __nvme_dev_disable(struct nvme_dev *dev, bool shutdown, bool stop)"
    change("pci.c", hook, hook[:-1] + ",\n\t\t\t      bool handoff)")
    hook = "/*\n * @stop: stop the controller"
    change("pci.c", hook, (HERE / "j72t-ans-stop.inc").read_text() + "\n" + hook)
    hook = "mutex_lock(&dev->shutdown_lock);\n\tdead = nvme_pci_ctrl_is_dead(dev);"
    change("pci.c", hook, hook + """
	if (handoff && (!shutdown || !stop || !kexec_in_progress || dead ||
			!pci_is_enabled(pdev) || !dev->ctrl.queue_count ||
			nvme_ctrl_state(&dev->ctrl) != NVME_CTRL_RESETTING)) {
		mutex_unlock(&dev->shutdown_lock);
		return -EBUSY;
	}""")
    hook = "if (stop && !ret && dev->dma_ops && dev->dma_ops->stopped)"
    change("pci.c", hook, "if (handoff && !ret)\n\t\tret = j72t_ans_retire(dev);\n\telse " + hook)
    for args in ("dev, shutdown, false", "ndev, true, true"):
        change("pci.c", f"__nvme_dev_disable({args});", f"__nvme_dev_disable({args}, false);")
    hook = "static int nvme_disable_prepare_reset(struct nvme_dev *dev, bool shutdown)"
    change("pci.c", hook, (HERE / "j72t-ans-prepare.inc").read_text() + "\n" + hook)
    # Feed the actual generated routines to the mocked controller fixture.
    hook = "static void nvme_shutdown(struct pci_dev *pdev)"
    change("pci.c", hook, "static int j72t_ans_controller_handoff(struct nvme_dev *dev);\n\n" + hook)
    hook = "\tnvme_disable_prepare_reset(dev, true);\n}"
    change("pci.c", hook, """	if (j72t_ans_sending() && dev->dma_ops == &nvme_pci_apple_ans_ops) {
		j72t_ans_nvme_done(j72t_ans_controller_handoff(dev));
		return;
	}
""" + hook)
    files["pci.c"] = files["pci.c"].replace("!kexec_in_progress", "!kexec_reboot_in_progress()")
    text = files["pci.c"]
    with (out / "nvme-test-routines.h").open("x") as stream:
        for signature in ("static int nvme_dev_stop_after_shutdown(",
                          "static int j72t_ans_retire(", "static int __nvme_dev_disable(",
                          "static int __used j72t_ans_prepare("):
            start = text.index(signature)
            stream.write(text[start:text.index("\n}", start) + 2] + "\n")
    files["pci.c"] += """
static int __used j72t_ans_controller_handoff(struct nvme_dev *dev)
{
	return j72t_ans_prepare(dev, j72t_ans_begin, j72t_ans_confirm);
}
"""
    for name, text in files.items():
        with (out / name).open("x") as stream:
            stream.write(text)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
