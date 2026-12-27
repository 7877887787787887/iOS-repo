// SPDX-License-Identifier: GPL-2.0-only
// Candidate host shutdown step for storage only. Call after child shutdown
// with deferred port work stopped. A failure must prevent warm execution.
static int j72t_ans_isolate_port(struct apple_h9p_pcie *pcie)
{
	void __iomem *cfg = pcie->base_config;
	void __iomem *power = pcie->base_rc + S8003_RC_PORT_PWR(0);
	void __iomem *sart = pcie->nvmmu.base + H9P_NVMMU_SART_CTRL;
	u32 bus, pwr;
	int ret;

	if (!pcie->nvmmu.ready || READ_ONCE(pcie->nvmmu.ans_stopped) ||
	    !bitmap_empty(pcie->nvmmu.mapped, APPLE_ANS_NVMMU_MAX_REQS))
		return -EBUSY;
	/* Stop routing before asserting endpoint reset. Preserve unrelated bits. */
	bus = readl(cfg + PCI_PRIMARY_BUS);
	pwr = readl(power);
	if (bus == ~0U || pwr == ~0U || !(pwr & S8003_RC_PORT_PWR_ON))
		return -EIO;
	writew(0, cfg + PCI_COMMAND);
	if (readw(cfg + PCI_COMMAND))
		return -EIO;
	writel(bus & ~GENMASK(23, 8), cfg + PCI_PRIMARY_BUS);
	if (readl(cfg + PCI_PRIMARY_BUS) & GENMASK(23, 8))
		return -EIO;
	writel(pwr | S8003_RC_PORT_PWR_REFCLK_NOGATE, power);
	pwr = readl(power);
	if (pwr == ~0U || !(pwr & S8003_RC_PORT_PWR_REFCLK_NOGATE) ||
	    !(pwr & S8003_RC_PORT_PWR_ON))
		return -EIO;
	ret = gpiod_direction_output(pcie->perst[0], 1);
	if (ret)
		return ret;
	ret = apple_s8003_port_stop(pcie, 0);
	if (ret)
		return ret;
	fsleep(S8003_PERST_TO_REFCLK_US);
	writel(0, sart);
	if (readl(sart))
		return -EIO;
	WRITE_ONCE(pcie->nvmmu.ready, false);
	if (readl(pcie->base_port[0] + H9P_PORT_LTSSMCTL) & H9P_PORT_LTSSM_ENABLE)
		return -EIO;
	return j72t_ans_port_check(pcie, true);
}

static int __used j72t_ans_isolate(struct apple_h9p_pcie *pcie)
{
	int ret;

	if (!pcie || cmpxchg(&pcie->nvmmu.j72t_phase, J72T_DRAINED,
			      J72T_ISOLATING) != J72T_DRAINED)
		return -EBUSY;
	ret = j72t_ans_port_check(pcie, false);
	if (!ret)
		ret = j72t_ans_isolate_port(pcie);
	WRITE_ONCE(pcie->nvmmu.j72t_phase, ret ? J72T_FAILED : J72T_ISOLATED);
	return ret;
}
