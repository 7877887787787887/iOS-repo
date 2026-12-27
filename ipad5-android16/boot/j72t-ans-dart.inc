// SPDX-License-Identifier: GPL-2.0-only
// Experimental Orchard ANS handoff interface for the e136b3f driver.
// The NVMe caller must drain I/O, stop the controller and retire all
// translations first. No caller or board opt-in is installed by this test.
static int j72t_dart_check(struct device *dev, bool stop)
{
	struct iommu_domain *domain;
	struct apple_dart_master_cfg *cfg;
	unsigned int i, count = 0;

	if (!kexec_in_progress)
		return -EBUSY;
	if (!dev)
		return -EINVAL;
	domain = iommu_get_domain_for_dev(dev);
	if (!domain || (domain->type != IOMMU_DOMAIN_DMA &&
			domain->type != IOMMU_DOMAIN_DMA_FQ))
		return -ENODEV;
	cfg = dev_iommu_priv_get(dev);
	if (!cfg)
		return -ENODEV;

	/* Reject holes, empty masks and mixed devices before any MMIO. */
	for (i = 0; i < MAX_DARTS_PER_DEVICE; i++) {
		struct apple_dart_stream_map *map = &cfg->stream_maps[i];
		struct apple_dart *dart = map->dart;

		if (!dart)
			continue;
		if (i != count || !dart->num_streams || !dart->hw || !dart->dev ||
		    dart->num_streams > DART_S5L8960X_MAX_STREAMS ||
		    bitmap_empty(map->sidmap, dart->num_streams))
			return -EINVAL;
		if (dart->hw->type != DART_S5L8960X ||
		    !of_property_read_bool(dart->dev->of_node, "apple,ans-dart-handoff"))
			return -EOPNOTSUPP;
		count++;
	}
	if (!count)
		return -ENODEV;
	if (!stop)
		return 0;
	for (i = 0; i < count; i++)
		apple_dart_hw_disable_dma(&cfg->stream_maps[i]);
	return 0;
}

int apple_ans_dart_can_stop(struct device *dev)
{
	return j72t_dart_check(dev, false);
}
EXPORT_SYMBOL_GPL(apple_ans_dart_can_stop);

int apple_ans_dart_stop(struct device *dev)
{
	return j72t_dart_check(dev, true);
}
EXPORT_SYMBOL_GPL(apple_ans_dart_stop);
