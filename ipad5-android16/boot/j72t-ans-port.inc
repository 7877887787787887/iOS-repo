// SPDX-License-Identifier: GPL-2.0-only
// Offline S8003 powered-port checks. Only port zero carries ANS.
// Reject failed MMIO reads rather than accepting all-ones as "ready".
static bool j72t_ans_port_valid(u32 ctl, u32 power, u32 clock, u32 ready,
				int reset, bool isolated)
{
	if (ctl == ~0U || power == ~0U || clock == ~0U || ready == ~0U)
		return false;
	return (ctl & S8003_RC_PORT_CTL_ENABLE) &&
	       !(ctl & S8003_RC_PORT_CTL_RESET) &&
	       (power & S8003_RC_PORT_PWR_ON) &&
	       (!isolated || (power & S8003_RC_PORT_PWR_REFCLK_NOGATE)) &&
	       (clock & S8003_RC_PORT_REFCLK_ON) &&
	       (ready & S8003_RC_PORT_READY_DONE) &&
	       reset == (isolated ? 1 : 0);
}

static int j72t_ans_port_state(struct apple_h9p_pcie *pcie, bool isolated)
{
	void __iomem *rc;

	if (!pcie || pcie->hw != &apple_h9p_hw_s8003 ||
	    !of_machine_is_compatible("apple,j72t") ||
	    !of_machine_is_compatible("apple,s8003") ||
	    !of_property_read_bool(pcie->dev->of_node, "apple,ans-kexec-handoff"))
		return -EOPNOTSUPP;
	if (!pcie->num_ports || !(pcie->enabled_ports & BIT(0)) ||
	    !pcie->base_rc || !pcie->base_port[0] || !pcie->base_config ||
	    !pcie->nvmmu.base || IS_ERR_OR_NULL(pcie->perst[0]))
		return -ENODEV;
	rc = pcie->base_rc;
	if (!j72t_ans_port_valid(readl(rc + S8003_RC_PORT_CTL(0)),
				 readl(rc + S8003_RC_PORT_PWR(0)),
				 readl(rc + S8003_RC_PORT_REFCLK(0)),
				 readl(rc + S8003_RC_PORT_READY(0)),
				 gpiod_get_value_cansleep(pcie->perst[0]), isolated))
		return -EIO;
	return 0;
}

static int j72t_ans_port_check(struct apple_h9p_pcie *pcie, bool isolated)
{
	if (!kexec_in_progress)
		return -EOPNOTSUPP;
	return j72t_ans_port_state(pcie, isolated);
}

/* Private to the outgoing kernel. Never reuse the sleep latch here. */
enum j72t_ans_phase {
	J72T_IDLE, J72T_STOPPING, J72T_CHECKING, J72T_DRAINED,
	J72T_ISOLATING, J72T_ISOLATED, J72T_FAILED
};

int j72t_ans_begin(struct device *dev)
{
	struct apple_h9p_pcie *pcie = apple_ans_endpoint_host(dev);
	int ret = j72t_ans_port_check(pcie, false);

	if (ret)
		return ret;
	if (!pcie->nvmmu.ready || !pcie->hw->nvmmu_inv_fifo ||
	    READ_ONCE(pcie->nvmmu.ans_stopped))
		return -EBUSY;
	ret = apple_ans_dart_can_stop(dev);
	if (ret)
		return ret;
	return cmpxchg(&pcie->nvmmu.j72t_phase, J72T_IDLE, J72T_STOPPING) ==
		J72T_IDLE ? 0 : -EBUSY;
}
EXPORT_SYMBOL_GPL(j72t_ans_begin);

int j72t_ans_confirm(struct device *dev, int result)
{
	struct apple_h9p_pcie *pcie = apple_ans_endpoint_host(dev);
	int ret;

	if (!pcie || cmpxchg(&pcie->nvmmu.j72t_phase, J72T_STOPPING,
			      J72T_CHECKING) != J72T_STOPPING)
		return -EBUSY;
	ret = result ? result : j72t_ans_port_check(pcie, false);
	if (!ret)
		ret = apple_ans_nvmmu_drain(dev);
	WRITE_ONCE(pcie->nvmmu.j72t_phase, ret ? J72T_FAILED : J72T_DRAINED);
	return ret;
}
EXPORT_SYMBOL_GPL(j72t_ans_confirm);
