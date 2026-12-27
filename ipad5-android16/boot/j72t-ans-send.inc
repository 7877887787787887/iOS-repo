// SPDX-License-Identifier: GPL-2.0-only
// Only the final RAM-based PID 1 may request this experimental switch.
// These modular drivers do not report shutdown success to our gate.
static int j72t_ans_environment(void)
{
	struct path root;
	unsigned long magic;
	bool busy;

	if (current->pid != 1)
		return -EPERM;
	get_fs_root(current->fs, &root);
	magic = root.dentry->d_sb->s_magic;
	path_put(&root);
	if (magic != TMPFS_MAGIC && magic != RAMFS_MAGIC)
		return -EBUSY;
	rcu_read_lock();
	busy = find_module("powervr") || find_module("apple_vxd") ||
	       find_module("apple_aop");
	rcu_read_unlock();
	return busy ? -EBUSY : 0;
}

// Check every namespace on the storage port. A snapshot cannot prevent
// later opens. The trial must also run from a quiescent RAM environment.
int j72t_ans_preflight(void)
{
	struct device_node *np, *dart;
	struct class_dev_iter iter;
	struct device *dev, *controller = NULL;
	unsigned int namespaces = 0;
	int ret = -ENODEV;

	if (!of_machine_is_compatible("apple,j72t") ||
	    !of_machine_is_compatible("apple,s8003"))
		return -EOPNOTSUPP;
	np = of_find_node_by_path("/soc/pcie@610000000");
	dart = of_find_node_by_path("/soc/iommu@601008000");
	if (!j72t_ans_flag(np, "apple,ans-kexec-handoff") ||
	    !j72t_ans_flag(dart, "apple,ans-dart-handoff") ||
	    !of_device_is_available(np) || !of_device_is_available(dart) ||
	    !of_device_is_compatible(np, "apple,s8003-pcie") ||
	    !of_device_is_compatible(dart, "apple,s5l8960x-dart"))
		goto put;

	class_dev_iter_init(&iter, &block_class, NULL, &disk_type);
	while ((dev = class_dev_iter_next(&iter))) {
		struct gendisk *disk = dev_to_disk(dev);
		struct device *parent = dev->parent;
		struct device *endpoint = NULL;
		struct apple_h9p_pcie *pcie;

		while (parent && parent->of_node != np) {
			if (!endpoint && dev_is_pci(parent))
				endpoint = parent;
			parent = parent->parent;
		}
		if (!parent || !endpoint)
			continue;
		if (to_pci_dev(endpoint)->vendor != PCI_VENDOR_ID_APPLE ||
		    to_pci_dev(endpoint)->device != 0x2002 ||
		    to_pci_dev(endpoint)->class != 0x018002)
			continue;
		if (controller && controller != endpoint) {
			ret = -ENODEV;
			break;
		}
		if (!controller)
			controller = get_device(endpoint);
		pcie = apple_ans_endpoint_host(endpoint);
		if (!pcie || !READ_ONCE(pcie->nvmmu.ready) ||
		    READ_ONCE(pcie->nvmmu.ans_stopped) ||
		    READ_ONCE(pcie->pwrctrl_powered) ||
		    (READ_ONCE(pcie->pwrctrl_ports) & BIT(0))) {
			ret = -EBUSY;
			break;
		}
		mutex_lock(&disk->open_mutex);
		ret = !disk_live(disk) || disk_openers(disk) ? -EBUSY : 0;
		mutex_unlock(&disk->open_mutex);
		if (ret)
			break;
		namespaces++;
	}
	class_dev_iter_exit(&iter);
	put_device(controller);
	/* This J72t presents seven disks, regardless of enumeration order. */
	if (!ret && namespaces != 7)
		ret = -ENODEV;
	if (!ret)
		ret = j72t_ans_environment();
put:
	of_node_put(dart);
	of_node_put(np);
	return ret;
}

static int j72t_ans_isolate(struct apple_h9p_pcie *pcie);
static int j72t_ans_port_state(struct apple_h9p_pcie *pcie, bool isolated);

static int j72t_ans_send(struct apple_h9p_pcie *pcie)
{
	unsigned int port;
	int ret;

	apple_h9p_pcie_cancel_late_ports(pcie);
	if (pcie->pwrctrl_powered || (pcie->pwrctrl_ports & BIT(0)))
		return -EBUSY;
	ret = j72t_ans_isolate(pcie);
	if (ret)
		return ret;
	for (port = 1; port < pcie->num_ports; port++) {
		void __iomem *cfg = pcie->base_config + port * H9P_CFG_PORT_STRIDE;

		if (!(pcie->enabled_ports & BIT(port)))
			continue;
		if (apple_s8003_port_is_on(pcie, port)) {
			writew(0, cfg + PCI_COMMAND);
			h9p_rmw(cfg + PCI_PRIMARY_BUS, GENMASK(23, 8), 0);
		}
		apple_s8003_port_down(pcie, port);
		if (apple_s8003_port_is_on(pcie, port))
			return -EIO;
	}
	apple_h9p_pcie_pwrctrl_power_off(pcie);
	return j72t_ans_port_state(pcie, true);
}
