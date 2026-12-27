// SPDX-License-Identifier: GPL-2.0-only
// Initial probe only. The caller must supply a one-shot transition marker
// separate from the static DT opt-in and abort probe on any error.
static int __used j72t_ans_receive(struct apple_h9p_pcie *pcie, bool *pending)
{
	void __iomem *cfg;
	int ret, reset, stop;

	if (!pending || !*pending || kexec_in_progress)
		return -EOPNOTSUPP;
	*pending = false;
	ret = j72t_ans_port_state(pcie, true);
	if (ret)
		return ret;
	if (pcie->nvmmu.ready || pcie->nvmmu.ans_stopped ||
	    pcie->nvmmu.j72t_phase != J72T_IDLE ||
	    !bitmap_empty(pcie->nvmmu.mapped, APPLE_ANS_NVMMU_MAX_REQS))
		return -EBUSY;

	cfg = pcie->base_config;
	if (readl(pcie->nvmmu.base + H9P_NVMMU_SART_CTRL) ||
	    (readl(pcie->base_port[0] + H9P_PORT_LTSSMCTL) & H9P_PORT_LTSSM_ENABLE) ||
	    readw(cfg + PCI_COMMAND) ||
	    (readl(cfg + PCI_PRIMARY_BUS) & GENMASK(23, 8)))
		return -EIO;

	/* Replaces storage training AND NVMMU setup for this probe. */
	ret = apple_s8003_start_link(pcie, 0);
	if (!ret)
		ret = j72t_ans_port_state(pcie, false);
	if (!ret) {
		msleep(pcie->hw->link_settle_ms);
		ret = apple_h9p_setup_nvmmu(pcie);
		if (!ret && (!pcie->nvmmu.ready ||
			     readl(pcie->nvmmu.base + H9P_NVMMU_SART_CTRL) != 1))
			ret = -EIO;
	}
	if (!ret)
		return 0;
	reset = gpiod_direction_output(pcie->perst[0], 1);
	stop = apple_s8003_port_stop(pcie, 0);
	WRITE_ONCE(pcie->nvmmu.ready, false);
	writel(0, pcie->nvmmu.base + H9P_NVMMU_SART_CTRL);
	if (readl(pcie->nvmmu.base + H9P_NVMMU_SART_CTRL))
		ret = -EIO;
	WRITE_ONCE(pcie->nvmmu.j72t_phase, J72T_FAILED);
	return reset ?: stop ?: ret;
}
