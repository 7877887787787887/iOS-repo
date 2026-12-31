// SPDX-License-Identifier: GPL-2.0-only
// Single operating point for the H4 KVM fixture. The host verifies policy
// residency before and after the test. No guest request controls host clocks.
#include <linux/cpufreq.h>
#include <linux/module.h>
#include <linux/of.h>

static struct cpufreq_frequency_table states[] = {
	{ .frequency = CPUFREQ_ENTRY_INVALID },
	{ .frequency = CPUFREQ_TABLE_END },
};

static int h4_init(struct cpufreq_policy *policy)
{
	cpufreq_generic_init(policy, states, 0);
	return 0;
}

static unsigned int h4_get(unsigned int cpu)
{
	return states[0].frequency;
}

static int h4_set(struct cpufreq_policy *policy, unsigned int index)
{
	return index ? -EINVAL : 0;
}

static struct cpufreq_driver h4_driver = {
	.name = "j72vm-fixed",
	.init = h4_init,
	.get = h4_get,
	.verify = cpufreq_generic_frequency_table_verify,
	.target_index = h4_set,
};

static int __init h4_register(void)
{
	u32 khz;
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    !of_machine_is_compatible("apple,j72t") ||
	    !of_property_read_bool(of_root, "j72t-vm-touch") ||
	    num_present_cpus() != 2 ||
	    of_property_read_u32(of_root, "j72t-vm-policy-khz", &khz) ||
	    khz < 100000 || khz > 4000000)
		return -ENODEV;

	states[0].frequency = khz;
	ret = cpufreq_register_driver(&h4_driver);
	if (!ret)
		pr_info("J72VM fixed KVM policy %u kHz for two virtual CPUs\n", khz);
	return ret;
}
module_init(h4_register);

MODULE_DESCRIPTION("J72t disposable KVM fixed host policy accounting");
MODULE_LICENSE("GPL");
