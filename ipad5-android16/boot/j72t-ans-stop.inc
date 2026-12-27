// SPDX-License-Identifier: GPL-2.0-only
// Only reached after successful controller shutdown, CC and CSTS readback,
// bus mastering disabled, and queue teardown under shutdown_lock.
static int j72t_ans_retire(struct nvme_dev *dev)
{
	int ret;

	if (!kexec_in_progress || dev->dma_ops != &nvme_pci_apple_ans_ops ||
	    !dev->dma_ops->retire || !dev->dma_ops->drain)
		return -EINVAL;
	ret = dev->dma_ops->retire(dev);
	if (ret)
		return ret;
	ret = dev->dma_ops->drain(dev);
	if (ret)
		return ret;
	return apple_ans_dart_stop(dev->dev);
}
