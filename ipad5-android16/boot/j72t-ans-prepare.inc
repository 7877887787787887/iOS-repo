// SPDX-License-Identifier: GPL-2.0-only
// Offline integration point. No shutdown callback is registered here.
// The host owns the transfer and must abort it on every nonzero result.
static int __used j72t_ans_prepare(struct nvme_dev *dev,
				  int (*begin)(struct device *),
				  int (*confirm)(struct device *, int))
{
	int ret;

	if (!kexec_in_progress || !of_machine_is_compatible("apple,j72t") ||
	    !of_machine_is_compatible("apple,s8003"))
		return -EOPNOTSUPP;
	if (!dev || !dev->dev || !begin || !confirm ||
	    dev->dma_ops != &nvme_pci_apple_ans_ops ||
	    !dev->dma_ops->retire || !dev->dma_ops->drain)
		return -EINVAL;
	if (nvme_ctrl_state(&dev->ctrl) != NVME_CTRL_LIVE ||
	    nvme_pci_ctrl_is_dead(dev))
		return -EBUSY;
	ret = begin(dev->dev);
	if (ret)
		return ret;
	/* No waiting for a concurrent reset during the handoff. */
	if (!nvme_change_ctrl_state(&dev->ctrl, NVME_CTRL_RESETTING))
		return confirm(dev->dev, -EBUSY);
	ret = __nvme_dev_disable(dev, true, true, true);
	return confirm(dev->dev, ret);
}
