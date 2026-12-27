"""Insert the experimental receiver into the pinned private H9P build."""
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
source = Path(sys.argv[1]).read_text()


def change(before, after):
    global source
    if source.count(before) != 1:
        raise ValueError(f"Unexpected H9P anchor {before!r}")
    source = source.replace(before, after)


change("struct apple_h9p_nvmmu {", "struct apple_h9p_nvmmu {\n\tu32 j72t_phase;")
change("struct apple_h9p_pcie {", "struct apple_h9p_pcie {\n\tbool j72t_warm, j72t_pending;")
setup = "static int apple_s8003_setup_ports(struct apple_h9p_pcie *pcie)"
change(setup, (here / "j72t-ans-probe.inc").read_text() + "\n" + setup)
anchor = "ret = apple_h9p_pcie_map_resources(pdev, pcie);"
change(anchor, """ret = j72t_ans_select(pcie);
	if (ret)
		return ret;

	""" + anchor)
anchor = 'gpio = devm_fwnode_gpiod_get(dev, fwnode, "reset",'
change(anchor, """if (pcie->j72t_warm && !i)
			flags = GPIOD_ASIS;
		""" + anchor)
change("if (pcie->hw->setup_common) {", """if (pcie->j72t_warm) {
		ret = j72t_ans_claim(pcie);
		if (ret)
			return ret;
	} else if (pcie->hw->setup_common) {""")
anchor = "for_each_set_bit(port, &ports, pcie->num_ports) {\n\t\tret = apple_s8003_setup_storage_port(pcie, port);"
change(anchor, """if (pcie->j72t_warm) {
		if (storage != BIT(0))
			return -EINVAL;
		ret = j72t_ans_receive(pcie, &pcie->j72t_pending);
		if (ret)
			return ret;
		ports = 0;
	}
	""" + anchor)
anchor = "ret = apple_h9p_setup_nvmmu(pcie);"
change(anchor, """if (pcie->j72t_warm)
		return pcie->nvmmu.ready && !pcie->j72t_pending ? 0 : -EIO;
	""" + anchor)
anchor = "static void apple_h9p_pcie_shutdown(struct platform_device *pdev)"
change(anchor, "#include <linux/blkdev.h>\n#include <linux/fs_struct.h>\n#include <linux/magic.h>\n" +
       (here / "j72t-ans-send.inc").read_text() + "\n" + anchor)
anchor = "cancel_delayed_work_sync(&pcie->late_work);\n\tfor (port = 0; port < pcie->num_ports; port++) {"
change(anchor, """if (j72t_ans_sending()) {
		j72t_ans_host_done(j72t_ans_send(pcie));
		return;
	}
	""" + anchor)
for part in ("port", "isolate", "receive"):
    source += "\n" + (here / f"j72t-ans-{part}.inc").read_text()
Path(sys.argv[2]).write_text(source)
