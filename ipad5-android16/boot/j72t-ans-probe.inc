// SPDX-License-Identifier: GPL-2.0-only
// Built-in experimental driver only. A boot request is not evidence
// that shutdown succeeded. Validate the hardware separately at ECAM init.
static int j72t_ans_requested __ro_after_init;
static atomic_t j72t_ans_claimed = ATOMIC_INIT(0);

static int __init j72t_ans_arg(char *arg)
{
	if (j72t_ans_requested || !arg || strcmp(arg, "receive-v1"))
		j72t_ans_requested = -EINVAL;
	else
		j72t_ans_requested = 1;
	return 0;
}
early_param("j72t.ans", j72t_ans_arg);

static bool j72t_ans_flag(struct device_node *node, const char *key)
{
	int len;

	return node && of_find_property(node, key, &len) && !len;
}

static int j72t_ans_select(struct apple_h9p_pcie *pcie)
{
	struct device_node *host = pcie->dev->of_node;
	struct device_node *dart, *expected;
	bool valid;

	if (!j72t_ans_requested)
		return 0;
	if (j72t_ans_requested != 1 || kexec_in_progress ||
	    !of_machine_is_compatible("apple,j72t") ||
	    !of_machine_is_compatible("apple,s8003") ||
	    !of_device_is_compatible(host, "apple,s8003-pcie") ||
	    !j72t_ans_flag(of_chosen, "linux,booted-from-kexec") ||
	    !j72t_ans_flag(host, "apple,ans-kexec-handoff") ||
	    !(pcie->enabled_ports & BIT(0)) || pcie->preinit_phy_ports)
		return -EINVAL;
	expected = of_find_node_by_path("/soc/pcie@610000000");
	dart = of_find_node_by_path("/soc/iommu@601008000");
	valid = host == expected && j72t_ans_flag(dart, "apple,ans-dart-handoff") &&
		of_device_is_compatible(dart, "apple,s5l8960x-dart") &&
		of_device_is_available(dart);
	of_node_put(expected);
	of_node_put(dart);
	if (!valid)
		return -EINVAL;
	pcie->j72t_warm = true;
	return 0;
}

static int j72t_ans_claim(struct apple_h9p_pcie *pcie)
{
	u32 stat;

	if (atomic_cmpxchg(&j72t_ans_claimed, 0, 1))
		return -EBUSY;
	if (!pcie->base_rc || IS_ERR_OR_NULL(pcie->perst[0]) ||
	    gpiod_get_direction(pcie->perst[0]) != 0 ||
	    gpiod_get_value_cansleep(pcie->perst[0]) != 1)
		return -EIO;
	stat = readl(pcie->base_rc + S8003_RC_STAT);
	if (stat == ~0U || !(stat & S8003_RC_STAT_COMMON_READY))
		return -EIO;
	pcie->j72t_pending = true;
	return 0;
}

static int j72t_ans_receive(struct apple_h9p_pcie *pcie, bool *pending);
